"""Scheduled email: off by default, verified recipients only, rate limits, duplicate-proof queueing, retries,
sanitised errors, demo data never sent automatically. No test sends real email: the capture provider writes files
and SMTP is replaced by a stub."""

import email
import smtplib
from datetime import UTC, date, datetime, timedelta
from email import policy
from typing import ClassVar

import pytest
from pydantic import SecretStr

from app import db as dbmod
from app.config import Settings, get_settings
from app.email import (
    EmailSendError,
    Outgoing,
    SmtpProvider,
    build_message,
    configuration_problems,
    get_email_provider,
    valid_address,
)
from app.models import ReportDelivery, ReportSchedule
from app.services import schedules as svc
from tests.helpers import run_all, start, upload

MONDAY_9_IST = datetime(2026, 12, 21, 3, 30, tzinfo=UTC)  # Mon 21 Dec 2026 09:00 India time


@pytest.fixture()
def capture(tmp_path, monkeypatch):
    mail = tmp_path / "mail"
    monkeypatch.setenv("UNAR_EMAIL_PROVIDER", "capture")
    monkeypatch.setenv("UNAR_EMAIL_FROM", "reports@unar.test")
    monkeypatch.setenv("UNAR_EMAIL_CAPTURE_DIR", str(mail))
    get_settings.cache_clear()
    yield mail
    get_settings.cache_clear()


def settings(**overrides) -> Settings:
    return get_settings().model_copy(update=overrides)


def captured(mail) -> list[email.message.EmailMessage]:
    return [email.message_from_bytes(p.read_bytes(), policy=policy.default) for p in sorted(mail.glob("*.eml"))]


def code_from(msg) -> str:
    body = msg.get_body(("plain",)).get_content()
    return body.split("verification code is ", 1)[1][:6]


def verify(client, mail, address="manager@restaurant.test"):
    r = client.post("/api/v1/schedule/recipient", json={"email": address})
    assert r.status_code == 200, r.text
    code = code_from(captured(mail)[-1])
    r = client.post("/api/v1/schedule/recipient/verify", json={"code": code})
    assert r.status_code == 200, r.text
    return r.json()


def live_data(client):
    """Reviews for 14–20 Dec 2026 recorded as a live analysis. Scheduled sends skip demo-mode data, and in tests
    every analysis is classified by the fixture (demo mode), so the mode is set as a live run would set it."""
    from app.models import Analysis

    rows = "".join(f"L{i},2026-12-{14 + i % 7:02d},Google,{1 + i % 5},The food was {'cold' if i % 2 else 'tasty'}.\n"
                   for i in range(14))
    up = upload(client, data=("review_id,date,platform,rating,review_text\n" + rows).encode(), filename="w.csv")
    analysis_id = start(client, up.json()["id"]).json()["id"]
    run_all()
    with dbmod.session_factory()() as session:
        session.get(Analysis, analysis_id).mode = "live"
        session.commit()


def test_defaults_are_off_and_nothing_can_send(client_a):
    assert get_settings().email_provider == "disabled"
    body = client_a.get("/api/v1/schedule").json()
    assert body["enabled"] is False and body["active"] is False
    assert body["email_provider"] == "disabled" and body["scheduled_delivery_allowed"] is False
    assert set(body["blocking_reasons"]) == {"email_not_configured", "scheduled_delivery_off",
                                             "recipient_not_verified", "schedule_disabled"}
    assert (body["weekday"], body["send_time"], body["timezone"]) == (0, "09:00", "Asia/Kolkata")
    r = client_a.post("/api/v1/schedule/recipient", json={"email": "a@b.test"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "email_disabled"
    assert client_a.put("/api/v1/schedule", json={"enabled": True}).status_code == 409
    assert client_a.post("/api/v1/schedule/send", json={}).status_code == 503


def test_verification_flow_and_wrong_codes(client_a, capture):
    r = client_a.post("/api/v1/schedule/recipient", json={"email": "Manager@Restaurant.TEST"})
    assert r.status_code == 200
    body = r.json()
    assert body["recipient"] == "Manager@restaurant.test" and body["verification_pending"]
    assert not body["recipient_verified"] and body["recipient_masked"].startswith("M")
    [msg] = captured(capture)
    assert msg["To"] == "Manager@restaurant.test" and msg["Auto-Submitted"] == "auto-generated"
    code = code_from(msg)
    wrong = "000000" if code != "000000" else "111111"
    assert client_a.post("/api/v1/schedule/recipient/verify", json={"code": wrong}).status_code == 422
    assert client_a.post("/api/v1/schedule/recipient/verify", json={"code": "12ab56"}).status_code == 422
    ok = client_a.post("/api/v1/schedule/recipient/verify", json={"code": code}).json()
    assert ok["recipient_verified"] and not ok["verification_pending"]
    # A code works once.
    assert client_a.post("/api/v1/schedule/recipient/verify", json={"code": code}).status_code == 409


def test_code_locks_after_repeated_failures(client_a, capture):
    client_a.post("/api/v1/schedule/recipient", json={"email": "m@r.test"})
    code = code_from(captured(capture)[-1])
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(svc.MAX_CODE_FAILURES):
        client_a.post("/api/v1/schedule/recipient/verify", json={"code": wrong})
    r = client_a.post("/api/v1/schedule/recipient/verify", json={"code": code})
    assert r.status_code == 409 and r.json()["error"]["code"] == "code_locked"


@pytest.mark.parametrize("address", ["a@b", "x@y.test\r\nBcc: victim@z.test", "Name <a@b.test>", "a@b.test,c@d.test",
                                     "a b@c.test", "@b.test", "a@-b.test", "a" * 65 + "@b.test"])
def test_only_plain_single_addresses(client_a, capture, address):
    assert not valid_address(address)
    assert client_a.post("/api/v1/schedule/recipient", json={"email": address}).status_code == 422
    assert captured(capture) == []


def test_header_injection_is_impossible():
    with pytest.raises(ValueError):
        build_message(Outgoing(to="a@b.test", subject="Hi\r\nBcc: x@y.test", text="t"), "r@unar.test")
    with pytest.raises(ValueError):
        build_message(Outgoing(to="a@b.test\nBcc: x@y.test", subject="Hi", text="t"), "r@unar.test")


def test_verification_codes_are_rate_limited(client_a, capture):
    for i in range(get_settings().email_verification_per_hour):
        assert client_a.post("/api/v1/schedule/recipient", json={"email": f"m{i}@r.test"}).status_code == 200
    r = client_a.post("/api/v1/schedule/recipient", json={"email": "again@r.test"})
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"


def test_per_address_limit_spans_workspaces(client_a, client_b, capture, monkeypatch):
    monkeypatch.setenv("UNAR_EMAIL_RECIPIENT_PER_DAY", "2")
    get_settings.cache_clear()
    assert client_a.post("/api/v1/schedule/recipient", json={"email": "target@r.test"}).status_code == 200
    assert client_b.post("/api/v1/schedule/recipient", json={"email": "target@r.test"}).status_code == 200
    third = client_b.post("/api/v1/schedule/recipient", json={"email": "TARGET@r.test"})
    assert third.status_code == 429


def test_schedule_settings_and_next_run(client_a, capture):
    verify(client_a, capture)
    body = client_a.put("/api/v1/schedule", json={"enabled": True, "weekday": 0, "send_time": "09:00"}).json()
    assert body["enabled"] and body["blocking_reasons"] == ["scheduled_delivery_off"]
    assert client_a.put("/api/v1/schedule", json={"send_time": "25:00"}).status_code == 422
    assert client_a.put("/api/v1/schedule", json={"weekday": 7}).status_code == 422
    sched = ReportSchedule(weekday=0, send_time="09:00", timezone="Asia/Kolkata")
    # Sunday 20 Dec 2026 23:00 IST -> Monday 21 Dec 09:00 IST (03:30 UTC).
    assert svc.next_run(sched, datetime(2026, 12, 20, 17, 30, tzinfo=UTC)) == MONDAY_9_IST
    # Exactly at 09:00 Monday -> the following Monday.
    assert svc.next_run(sched, MONDAY_9_IST) == MONDAY_9_IST + timedelta(days=7)
    assert svc.report_week_for(sched, MONDAY_9_IST) == date(2026, 12, 14)


def _due(db, workspace_id):
    sched = db.query(ReportSchedule).filter_by(workspace_id=workspace_id).one()
    sched.next_run_at = MONDAY_9_IST - timedelta(minutes=1)
    db.commit()
    return sched


def test_scheduled_send_needs_operator_switch_and_is_queued_once(client_a, capture, db):
    live_data(client_a)
    verify(client_a, capture)
    client_a.put("/api/v1/schedule", json={"enabled": True})
    sched = _due(db, db.query(ReportSchedule).one().workspace_id)
    assert svc.queue_due(db, MONDAY_9_IST, settings()) == 0  # UNAR_SCHEDULED_EMAIL_ENABLED is false
    on = settings(scheduled_email_enabled=True)
    assert svc.queue_due(db, MONDAY_9_IST, on) == 1
    _due(db, sched.workspace_id)  # a second worker, or a clock hiccup, sees it due again
    assert svc.queue_due(db, MONDAY_9_IST, on) == 0  # unique scheduled:<week> key
    [delivery] = db.query(ReportDelivery).filter_by(kind="scheduled").all()
    assert delivery.week_start == date(2026, 12, 14) and delivery.dedupe_key == "scheduled:2026-12-14"

    before = len(captured(capture))
    assert svc.deliver_once(db, MONDAY_9_IST, on)
    db.expire_all()
    assert db.get(ReportDelivery, delivery.id).status == "delivered"
    msg = captured(capture)[before]
    assert msg["Subject"] == "Unar weekly report: 14 Dec – 20 Dec 2026"
    assert [p.get_filename() for p in msg.iter_attachments()] == ["Unar-Weekly-Report-2026-12-14.pdf"]
    html = msg.get_body(("html",)).get_content()
    assert "Weekly feedback report" in html and "<script" not in html.lower()
    assert not svc.deliver_once(db, MONDAY_9_IST, on)  # nothing else due: never sent twice


def test_demo_data_is_never_emailed_automatically(client_a, capture, db):
    client_a.post("/api/v1/demo", params={"dataset": "two_weeks"})
    run_all()
    verify(client_a, capture)
    client_a.put("/api/v1/schedule", json={"enabled": True})
    _due(db, db.query(ReportSchedule).one().workspace_id)
    on = settings(scheduled_email_enabled=True)
    svc.queue_due(db, MONDAY_9_IST, on)
    before = len(captured(capture))
    svc.deliver_once(db, MONDAY_9_IST, on)
    delivery = db.query(ReportDelivery).filter_by(kind="scheduled").one()
    assert (delivery.status, delivery.last_error) == ("skipped", "demo_data")
    assert len(captured(capture)) == before


def test_manual_send_is_idempotent_and_limited(client_a, capture, db):
    live_data(client_a)
    verify(client_a, capture)
    headers = {"Idempotency-Key": "send-1"}
    assert client_a.post("/api/v1/schedule/send", json={"week_start": "2026-12-14"}, headers=headers).status_code == 202
    assert client_a.post("/api/v1/schedule/send", json={"week_start": "2026-12-14"}, headers=headers).status_code == 202
    assert db.query(ReportDelivery).filter_by(kind="manual").count() == 1
    for i in range(2, get_settings().email_manual_per_day + 1):
        client_a.post("/api/v1/schedule/send", json={}, headers={"Idempotency-Key": f"send-{i}"})
    over = client_a.post("/api/v1/schedule/send", json={}, headers={"Idempotency-Key": "send-x"})
    assert over.status_code == 429
    assert svc.deliver_once(db, datetime.now(UTC), settings())
    history = client_a.get("/api/v1/schedule").json()["history"]
    assert any(h["kind"] == "manual" and h["status"] == "delivered" for h in history)


def test_week_without_reviews_records_no_data(client_a, capture, db):
    verify(client_a, capture)
    client_a.post("/api/v1/schedule/send", json={"week_start": "2026-11-02"})
    svc.deliver_once(db, datetime.now(UTC), settings())
    assert db.query(ReportDelivery).filter_by(kind="manual").one().status == "no_data"


class FlakySMTP:
    """Stands in for smtplib.SMTP: fails the way the test asks, never opens a socket."""

    failures: ClassVar[list[BaseException]] = []
    sent: ClassVar[list] = []

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        pass

    def login(self, user, password):
        if FlakySMTP.failures and isinstance(FlakySMTP.failures[0], smtplib.SMTPAuthenticationError):
            raise FlakySMTP.failures.pop(0)

    def send_message(self, msg):
        if FlakySMTP.failures:
            raise FlakySMTP.failures.pop(0)
        FlakySMTP.sent.append(msg)
        return {}


def smtp_settings(**extra) -> Settings:
    values = {"email_provider": "smtp", "email_from": "reports@unar.test", "smtp_host": "smtp.invalid",
              "smtp_username": "unar", "smtp_password": SecretStr("s3cret-value"), **extra}
    return settings(**values)


def test_smtp_errors_become_safe_codes(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP", FlakySMTP)
    provider = SmtpProvider(smtp_settings())
    out = Outgoing(to="m@r.test", subject="Hi", text="Hello")
    cases = [(smtplib.SMTPAuthenticationError(535, b"5.7.8 bad password for unar s3cret-value"), "auth_failed", False),
             (smtplib.SMTPResponseException(451, b"try later"), "smtp_temporary", True),
             (smtplib.SMTPResponseException(550, b"no such user"), "smtp_rejected", False),
             (TimeoutError("timed out"), "timeout", True),
             (OSError("connection refused"), "connection_failed", True)]
    for error, code, transient in cases:
        FlakySMTP.failures = [error]
        with pytest.raises(EmailSendError) as info:
            provider.send(out)
        assert (info.value.code, info.value.transient) == (code, transient)
        assert "s3cret" not in str(info.value)


def test_transient_failures_retry_with_backoff_then_give_up(client_a, capture, db, monkeypatch):
    live_data(client_a)
    verify(client_a, capture)
    monkeypatch.setattr(smtplib, "SMTP", FlakySMTP)
    FlakySMTP.sent = []
    FlakySMTP.failures = [OSError("down")] * svc.MAX_ATTEMPTS
    client_a.post("/api/v1/schedule/send", json={"week_start": "2026-12-14"})
    s = smtp_settings()
    now = datetime.now(UTC)
    waits = []
    for _ in range(svc.MAX_ATTEMPTS):
        assert svc.deliver_once(db, now, s)
        d = db.query(ReportDelivery).filter_by(kind="manual").one()
        db.refresh(d)
        if d.status == "pending":
            next_at = d.next_attempt_at if d.next_attempt_at.tzinfo else d.next_attempt_at.replace(tzinfo=UTC)
            waits.append(round((next_at - now).total_seconds() / 60))
            now = next_at
    assert waits == list(svc.BACKOFF_MINUTES)
    assert (d.status, d.last_error, d.attempts) == ("failed", "connection_failed", svc.MAX_ATTEMPTS)
    assert FlakySMTP.sent == []
    history = client_a.get("/api/v1/schedule").json()["history"]
    assert all("down" not in (h["last_error"] or "") for h in history)


def test_expired_lease_is_marked_unknown_not_resent(client_a, capture, db):
    live_data(client_a)
    verify(client_a, capture)
    client_a.post("/api/v1/schedule/send", json={"week_start": "2026-12-14"})
    d = db.query(ReportDelivery).filter_by(kind="manual").one()
    d.status, d.claim_token = "processing", "dead-worker"
    d.lease_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    before = len(captured(capture))
    assert not svc.deliver_once(db, datetime.now(UTC), settings())
    db.refresh(d)
    assert (d.status, d.last_error) == ("unknown", "outcome_unknown")
    assert len(captured(capture)) == before


def test_recipient_change_cancels_queued_sends(client_a, capture, db):
    live_data(client_a)
    verify(client_a, capture)
    client_a.post("/api/v1/schedule/send", json={"week_start": "2026-12-14"})
    client_a.delete("/api/v1/schedule/recipient")
    svc.deliver_once(db, datetime.now(UTC), settings())
    assert db.query(ReportDelivery).filter_by(kind="manual").one().status == "cancelled"


def test_preview_never_sends_and_is_workspace_scoped(client_a, client_b, capture):
    live_data(client_a)
    a = client_a.get("/api/v1/schedule/preview", params={"week_start": "2026-12-14"}).json()
    b = client_b.get("/api/v1/schedule/preview", params={"week_start": "2026-12-14"}).json()
    assert a["has_data"] and not b["has_data"]
    assert "L1" not in b["html"] and captured(capture) == []


def test_configuration_problems_name_settings_never_values():
    problems = configuration_problems(smtp_settings(smtp_host=""))
    assert problems == ["UNAR_SMTP_HOST is not set"]
    assert get_email_provider(smtp_settings(smtp_host="")).name == "disabled"
    assert all("s3cret" not in p for p in configuration_problems(smtp_settings(email_from="bad")))


def test_process_email_once_runs_from_worker(client_a, capture):
    assert svc.process_email_once(dbmod.session_factory(), settings()) is False
