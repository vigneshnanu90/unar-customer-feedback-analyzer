"""Scheduled weekly email reports: settings, recipient verification, queueing and delivery.

Safety model
- Off by default, twice: each workspace's schedule starts disabled, and automatic sends also need the operator switch
  UNAR_SCHEDULED_EMAIL_ENABLED plus a configured email provider (UNAR_EMAIL_PROVIDER, `disabled` by default).
- No relay: mail goes only to the workspace's one recipient, and only after that address proved it wants it by
  returning a code sent to it. Messages contain fixed text and the workspace's own report; nothing a user types is
  sent. Verification codes, manual sends and messages per address are rate-limited.
- Demo data is never emailed automatically: a scheduled send whose week contains only demo data is skipped.
- Exactly-once intent: a scheduled send is keyed `scheduled:<week>` (unique per schedule), so ticks from several
  workers queue it once. Delivery is claimed with a fenced lease. If a worker dies after handing the message to the
  server but before recording it, the outcome is unknown: the delivery is marked `unknown` and not resent
  automatically (a duplicate report is worse than a missing one, which the person can send again by hand).
- Failures are stored as short error codes; credentials and server responses are never stored or returned.
"""

import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.auth import Principal
from app.config import Settings, get_settings
from app.email import (
    EmailDisabled,
    EmailSendError,
    Outgoing,
    configuration_problems,
    get_email_provider,
    normalize_address,
    valid_address,
)
from app.email.templates import report_email, verification_email
from app.errors import ApiError
from app.models import ReportDelivery, ReportSchedule, as_utc, utcnow
from app.services.digest import build_digest, report_filename
from app.services.metrics import week_start_for
from app.services.pdf_report import render_pdf

log = logging.getLogger("unar.email")
CODE_MINUTES = 15
MAX_CODE_FAILURES = 5
MAX_ATTEMPTS = 4
BACKOFF_MINUTES = (1, 5, 25)  # after attempts 1, 2, 3
LEASE_SECONDS = 300
DEFAULT_SECTIONS = {"comparison": True, "insights": True, "urgent": True}


# ---- settings -------------------------------------------------------------------------------------------------

def get_schedule(db: Session, workspace_id: str, *, create: bool = True) -> ReportSchedule | None:
    sched = db.scalar(select(ReportSchedule).where(ReportSchedule.workspace_id == workspace_id))
    if sched is None and create:
        sched = ReportSchedule(workspace_id=workspace_id, enabled=False, sections=dict(DEFAULT_SECTIONS))
        db.add(sched)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            sched = db.scalar(select(ReportSchedule).where(ReportSchedule.workspace_id == workspace_id))
    return sched


def next_run(sched: ReportSchedule, now: datetime) -> datetime:
    tz = ZoneInfo(sched.timezone)
    hour, minute = (int(x) for x in sched.send_time.split(":"))
    local = now.astimezone(tz)
    days = (sched.weekday - local.weekday()) % 7
    candidate = datetime.combine(local.date() + timedelta(days=days), time(hour, minute), tz)
    if candidate <= local:
        candidate += timedelta(days=7)
    return candidate.astimezone(ZoneInfo("UTC"))


def report_week_for(sched: ReportSchedule, now: datetime) -> date:
    """The previous completed Monday–Sunday week in the schedule's time zone."""
    return week_start_for(now.astimezone(ZoneInfo(sched.timezone)).date()) - timedelta(days=7)


def blocking_reasons(sched: ReportSchedule, settings: Settings) -> list[str]:
    reasons = []
    if configuration_problems(settings):
        reasons.append("email_not_configured")
    if not settings.scheduled_email_enabled:
        reasons.append("scheduled_delivery_off")
    if not sched.recipient or sched.recipient_verified_at is None:
        reasons.append("recipient_not_verified")
    if not sched.enabled:
        reasons.append("schedule_disabled")
    return reasons


def _mask(address: str | None) -> str | None:
    if not address:
        return None
    local, _, domain = address.partition("@")
    return f"{local[:1]}{'•' * max(len(local) - 1, 1)}@{domain}"


def schedule_out(db: Session, sched: ReportSchedule, settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    history = db.scalars(select(ReportDelivery).where(ReportDelivery.schedule_id == sched.id,
                                                      ReportDelivery.workspace_id == sched.workspace_id)
                         .order_by(ReportDelivery.created_at.desc()).limit(20)).all()
    reasons = blocking_reasons(sched, settings)
    return {
        "enabled": sched.enabled, "active": not reasons, "blocking_reasons": reasons,
        "recipient": sched.recipient, "recipient_masked": _mask(sched.recipient),
        "recipient_verified": sched.recipient_verified_at is not None,
        "verification_pending": sched.verification_code_hash is not None,
        "weekday": sched.weekday, "send_time": sched.send_time, "timezone": sched.timezone,
        "include_pdf": sched.include_pdf, "next_run_at": as_utc(sched.next_run_at) if sched.enabled else None,
        "email_provider": settings.email_provider if not configuration_problems(settings) else "disabled",
        "scheduled_delivery_allowed": settings.scheduled_email_enabled,
        "history": [{"id": d.id, "kind": d.kind, "week_start": d.week_start, "status": d.status,
                     "recipient_masked": _mask(d.recipient), "attempts": d.attempts, "last_error": d.last_error,
                     "created_at": as_utc(d.created_at), "delivered_at": as_utc(d.delivered_at)}
                    for d in history],
    }


def update_schedule(db: Session, principal: Principal, *, enabled: bool | None, weekday: int | None,
                    send_time: str | None, include_pdf: bool | None) -> dict[str, Any]:
    sched = get_schedule(db, principal.workspace_id)
    assert sched is not None
    if weekday is not None:
        sched.weekday = weekday
    if send_time is not None:
        sched.send_time = send_time
    if include_pdf is not None:
        sched.include_pdf = include_pdf
    if enabled is not None:
        if enabled and sched.recipient_verified_at is None:
            raise ApiError(409, "recipient_not_verified", "Verify the recipient address before turning this on.")
        sched.enabled = enabled
    sched.next_run_at = next_run(sched, utcnow()) if sched.enabled else None
    sched.updated_at = utcnow()
    db.commit()
    return schedule_out(db, sched)


# ---- recipient verification -------------------------------------------------------------------------------------

def _code_hash(sched: ReportSchedule, code: str) -> str:
    return hashlib.sha256(f"{sched.id}:{code}".encode()).hexdigest()


def _sent_to_recipient_today(db: Session, address: str) -> int:
    since = utcnow() - timedelta(days=1)
    return db.scalar(select(func.count()).select_from(ReportDelivery).where(
        func.lower(ReportDelivery.recipient) == address.lower(), ReportDelivery.created_at >= since)) or 0


def request_verification(db: Session, principal: Principal, address: str,
                         settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    address = address.strip()
    if not valid_address(address):
        raise ApiError(422, "validation_error", "Enter a single, plain email address.",
                       [{"row": None, "field": "email", "code": "invalid", "message": "not a plain address"}])
    address = normalize_address(address)
    provider = get_email_provider(settings)
    if provider.name == "disabled":
        raise ApiError(503, "email_disabled", "Email is not configured on this server.")
    sched = get_schedule(db, principal.workspace_id)
    assert sched is not None
    now = utcnow()
    window = as_utc(sched.verification_window_start)
    if window is None or now - window >= timedelta(hours=1):
        sched.verification_window_start, sched.verification_sends = now, 0
    if sched.verification_sends >= settings.email_verification_per_hour:
        raise ApiError(429, "rate_limited", "Too many verification codes. Try again in an hour.")
    if _sent_to_recipient_today(db, address) >= settings.email_recipient_per_day:
        raise ApiError(429, "rate_limited", "This address has received too many messages today.")

    code = f"{secrets.randbelow(1_000_000):06d}"
    sched.recipient, sched.recipient_verified_at, sched.enabled, sched.next_run_at = address, None, False, None
    sched.verification_code_hash = _code_hash(sched, code)
    sched.verification_expires_at = now + timedelta(minutes=CODE_MINUTES)
    sched.verification_failures = 0
    sched.verification_sends += 1
    delivery = ReportDelivery(schedule_id=sched.id, workspace_id=sched.workspace_id, week_start=week_start_for(
        now.date()), kind="verification", dedupe_key=f"verification:{uuid.uuid4()}", status="processing",
        recipient=address, provider=provider.name, attempts=1, attempted_at=now)
    db.add(delivery)
    db.commit()
    subject, text, html = verification_email(code, CODE_MINUTES)
    try:
        delivery.message_id = provider.send(Outgoing(to=address, subject=subject, text=text, html=html))[:255]
        delivery.status, delivery.delivered_at = "delivered", utcnow()
    except EmailSendError as exc:
        delivery.status, delivery.last_error = "failed", exc.code
    except EmailDisabled:
        delivery.status, delivery.last_error = "failed", "email_disabled"
    db.commit()
    if delivery.status != "delivered":
        raise ApiError(503, "email_failed", "The verification email could not be sent. Try again later.")
    return schedule_out(db, sched, settings)


def verify_recipient(db: Session, principal: Principal, code: str) -> dict[str, Any]:
    sched = get_schedule(db, principal.workspace_id)
    assert sched is not None
    expires = as_utc(sched.verification_expires_at)
    if sched.verification_code_hash is None or expires is None or expires < utcnow():
        raise ApiError(409, "code_expired", "The code has expired. Ask for a new one.")
    if sched.verification_failures >= MAX_CODE_FAILURES:
        raise ApiError(409, "code_locked", "Too many wrong codes. Ask for a new one.")
    if not hmac.compare_digest(sched.verification_code_hash, _code_hash(sched, code.strip())):
        sched.verification_failures += 1
        db.commit()
        raise ApiError(422, "validation_error", "That code is not right.",
                       [{"row": None, "field": "code", "code": "mismatch", "message": "wrong code"}])
    sched.recipient_verified_at = utcnow()
    sched.verification_code_hash = sched.verification_expires_at = None
    sched.verification_failures = 0
    db.commit()
    return schedule_out(db, sched)


def remove_recipient(db: Session, principal: Principal) -> dict[str, Any]:
    sched = get_schedule(db, principal.workspace_id)
    assert sched is not None
    sched.recipient = sched.recipient_verified_at = sched.verification_code_hash = None
    sched.verification_expires_at = sched.next_run_at = None
    sched.enabled = False
    db.commit()
    return schedule_out(db, sched)


# ---- manual send and preview ------------------------------------------------------------------------------------

def preview(db: Session, principal: Principal, week_start: date | None, settings: Settings | None = None
            ) -> dict[str, Any]:
    settings = settings or get_settings()
    sched = get_schedule(db, principal.workspace_id)
    assert sched is not None
    week = week_start_for(week_start) if week_start else report_week_for(sched, utcnow())
    digest = build_digest(db, principal.workspace_id, week)
    subject, text, html = report_email(digest, settings.public_app_url or settings.frontend_origin)
    return {"week_start": week, "subject": subject, "text": text, "html": html,
            "statistics_only": digest["statistics_only"], "is_demo": digest["is_demo"],
            "has_data": digest["comparison"]["current"]["uploaded"] > 0}


def send_now(db: Session, principal: Principal, week_start: date | None, key: str | None,
             settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    sched = get_schedule(db, principal.workspace_id)
    assert sched is not None
    if configuration_problems(settings):
        raise ApiError(503, "email_disabled", "Email is not configured on this server.")
    if not sched.recipient or sched.recipient_verified_at is None:
        raise ApiError(409, "recipient_not_verified", "Verify the recipient address first.")
    dedupe = f"manual:{(key or str(uuid.uuid4()))[:60]}"
    existing = db.scalar(select(ReportDelivery).where(ReportDelivery.schedule_id == sched.id,
                                                      ReportDelivery.dedupe_key == dedupe))
    if existing is None:
        since = utcnow() - timedelta(days=1)
        manual_today = db.scalar(select(func.count()).select_from(ReportDelivery).where(
            ReportDelivery.schedule_id == sched.id, ReportDelivery.kind == "manual",
            ReportDelivery.created_at >= since)) or 0
        if manual_today >= settings.email_manual_per_day:
            raise ApiError(429, "rate_limited", "Daily limit for manual sends reached.")
        if _sent_to_recipient_today(db, sched.recipient) >= settings.email_recipient_per_day:
            raise ApiError(429, "rate_limited", "This address has received too many messages today.")
        week = week_start_for(week_start) if week_start else report_week_for(sched, utcnow())
        db.add(ReportDelivery(schedule_id=sched.id, workspace_id=sched.workspace_id, week_start=week, kind="manual",
                              dedupe_key=dedupe, status="pending", recipient=sched.recipient,
                              next_attempt_at=utcnow()))
        try:
            db.commit()
        except IntegrityError:  # the same Idempotency-Key raced in: one delivery
            db.rollback()
    return schedule_out(db, sched, settings)


# ---- worker: queue scheduled sends and deliver ------------------------------------------------------------------

def queue_due(db: Session, now: datetime, settings: Settings) -> int:
    """Queue one delivery per due schedule. Safe with several workers: the schedule's next_run_at is advanced with a
    compare-and-set, and the delivery's dedupe key is unique."""
    if not settings.scheduled_email_enabled or configuration_problems(settings):
        return 0
    due = db.scalars(select(ReportSchedule).where(
        ReportSchedule.enabled.is_(True), ReportSchedule.recipient_verified_at.is_not(None),
        ReportSchedule.recipient.is_not(None), ReportSchedule.next_run_at <= now)).all()
    queued = 0
    for sched in due:
        previous = sched.next_run_at
        claimed = db.execute(update(ReportSchedule).where(ReportSchedule.id == sched.id,
                                                          ReportSchedule.next_run_at == previous)
                             .values(next_run_at=next_run(sched, now)).execution_options(synchronize_session=False))
        if claimed.rowcount != 1:  # type: ignore[attr-defined]
            db.rollback()
            continue
        week = report_week_for(sched, now)
        db.add(ReportDelivery(schedule_id=sched.id, workspace_id=sched.workspace_id, week_start=week,
                              kind="scheduled", dedupe_key=f"scheduled:{week.isoformat()}", status="pending",
                              recipient=sched.recipient or "", next_attempt_at=now))
        try:
            db.commit()
            queued += 1
        except IntegrityError:  # already queued for this week
            db.rollback()
            db.execute(update(ReportSchedule).where(ReportSchedule.id == sched.id)
                       .values(next_run_at=next_run(sched, now)).execution_options(synchronize_session=False))
            db.commit()
    return queued


def _finish(db: Session, delivery_id: str, token: str, **values: Any) -> bool:
    result = db.execute(update(ReportDelivery).where(ReportDelivery.id == delivery_id,
                                                     ReportDelivery.claim_token == token,
                                                     ReportDelivery.status == "processing")
                        .values(claim_token=None, lease_expires_at=None, **values)
                        .execution_options(synchronize_session=False))
    db.commit()
    return result.rowcount == 1  # type: ignore[attr-defined]


def deliver_once(db: Session, now: datetime, settings: Settings) -> bool:
    """Send at most one due delivery. Returns True if one was handled."""
    # A delivery whose lease expired mid-send has an unknown outcome: never resend it automatically.
    db.execute(update(ReportDelivery).where(ReportDelivery.status == "processing",
                                            ReportDelivery.kind != "verification",
                                            ReportDelivery.lease_expires_at < now)
               .values(status="unknown", claim_token=None, lease_expires_at=None, last_error="outcome_unknown")
               .execution_options(synchronize_session=False))
    db.commit()
    candidate = db.scalar(select(ReportDelivery).where(
        ReportDelivery.status == "pending", or_(ReportDelivery.next_attempt_at.is_(None),
                                                ReportDelivery.next_attempt_at <= now))
        .order_by(ReportDelivery.next_attempt_at, ReportDelivery.created_at).limit(1))
    if candidate is None:
        return False
    token = str(uuid.uuid4())
    claimed = db.execute(update(ReportDelivery).where(ReportDelivery.id == candidate.id,
                                                      ReportDelivery.status == "pending")
                         .values(status="processing", claim_token=token, attempts=ReportDelivery.attempts + 1,
                                 attempted_at=now, lease_expires_at=now + timedelta(seconds=LEASE_SECONDS))
                         .execution_options(synchronize_session=False))
    db.commit()
    if claimed.rowcount != 1:  # type: ignore[attr-defined]
        return True  # another worker took it
    delivery = db.scalars(select(ReportDelivery).where(ReportDelivery.id == candidate.id)
                          .execution_options(populate_existing=True)).one()
    sched = db.scalar(select(ReportSchedule).where(ReportSchedule.id == delivery.schedule_id,
                                                   ReportSchedule.workspace_id == delivery.workspace_id))
    if (sched is None or sched.recipient != delivery.recipient or sched.recipient_verified_at is None
            or (delivery.kind == "scheduled" and not sched.enabled)):
        _finish(db, delivery.id, token, status="cancelled", last_error="recipient_or_schedule_changed")
        return True
    digest = build_digest(db, delivery.workspace_id, delivery.week_start)
    if digest["comparison"]["current"]["uploaded"] == 0:
        _finish(db, delivery.id, token, status="no_data", last_error=None)
        return True
    if delivery.kind == "scheduled" and digest["is_demo"]:
        _finish(db, delivery.id, token, status="skipped", last_error="demo_data")
        return True
    provider = get_email_provider(settings)
    subject, text, html = report_email(digest, settings.public_app_url or settings.frontend_origin)
    attachments = ([(report_filename(delivery.week_start), "application/pdf", render_pdf(digest))]
                   if sched.include_pdf else [])
    try:
        message_id = provider.send(Outgoing(to=delivery.recipient, subject=subject, text=text, html=html,
                                            attachments=attachments))
    except EmailDisabled:
        _finish(db, delivery.id, token, status="failed", last_error="email_disabled", provider=provider.name)
        return True
    except EmailSendError as exc:
        log.warning("email delivery %s failed: %s", delivery.id, exc.code)  # code only, never server text
        if exc.transient and delivery.attempts < MAX_ATTEMPTS:
            wait = BACKOFF_MINUTES[min(delivery.attempts, len(BACKOFF_MINUTES)) - 1]
            _finish(db, delivery.id, token, status="pending", last_error=exc.code, provider=provider.name,
                    next_attempt_at=now + timedelta(minutes=wait))
        else:
            _finish(db, delivery.id, token, status="failed", last_error=exc.code, provider=provider.name)
        return True
    _finish(db, delivery.id, token, status="delivered", last_error=None, provider=provider.name,
            message_id=message_id[:255], delivered_at=utcnow())
    return True


def process_email_once(factory: sessionmaker, settings: Settings | None = None, now: datetime | None = None) -> bool:
    settings = settings or get_settings()
    now = now or utcnow()
    with factory() as db:
        queue_due(db, now, settings)
        return deliver_once(db, now, settings)
