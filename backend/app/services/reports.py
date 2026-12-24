"""A5 weekly report: pandas numbers + chain 2 prose grounded in stored review IDs.

Reading a report never calls a model. The verified numbers are recomputed with pandas on every read; the AI
narrative (complaints, praises, actions) is produced by a background job (`app.services.report_jobs`) that the
client requests explicitly with `POST .../report/insights`, and cached per (analysis, week) while its input
fingerprint and prompt version still match.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.schemas import InsightItem
from app.errors import ApiError
from app.models import Analysis, Report, utcnow
from app.schemas import ReportOut, WeekOut
from app.services.metrics import between, load_frame, pct, summarize, week_start_for, weeks

TIMEZONE = "Asia/Kolkata"
# Bump when the insights prompt or WeeklyInsights schema changes: cached prose from an older prompt is not reused.
PROMPT_VERSION = 2

MESSAGES = {
    "not_started": "Insights have not been generated for this week yet. The numbers shown are exact.",
    "pending": "Insights are queued. The numbers shown are already exact.",
    "processing": "Insights are being generated. The numbers shown are already exact.",
    "ai_unavailable": "Insights could not be generated and verified. The numbers shown are still exact.",
    "insufficient_data": "No analysed reviews in this week, so there is not enough data for insights.",
}


def list_weeks(db: Session, analysis: Analysis) -> list[WeekOut]:
    return [WeekOut.model_validate(w) for w in weeks(load_frame(db, analysis))]


def _fingerprint(items: list[InsightItem], provider_name: str) -> str:
    """Identity of chain 2's input. Triage changes (resolve/reopen) do not change it, so no new model call.
    The provider name includes the model (e.g. `openai:gpt-4o-mini`)."""
    payload = [provider_name, *[i.model_dump() for i in items]]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


@dataclass
class WeekInputs:
    """Everything a report needs for one week, computed from stored rows."""

    analysis: Analysis
    week_start: date
    week_end: date
    base: dict[str, Any]
    by_sentiment: dict[str, int]
    items: list[InsightItem]
    fingerprint: str

    @property
    def label(self) -> str:
        return f"{self.week_start:%d %b %Y} to {self.week_end:%d %b %Y}"


def week_inputs(db: Session, analysis: Analysis, week_start: date | None) -> WeekInputs:
    df_all = load_frame(db, analysis)
    if week_start is None:
        available = weeks(df_all)
        week_start = available[0]["week_start"] if available else week_start_for(utcnow().date())
    if week_start.weekday() != 0:
        raise ApiError(422, "validation_error", "week_start must be a Monday (weeks run Monday–Sunday, India time).",
                       [{"row": None, "field": "week_start", "code": "not_monday", "message": str(week_start)}])
    week_end = week_start + timedelta(days=6)
    df = between(df_all, week_start, week_end)

    # Verified numbers: recomputed from stored rows on every request (pandas), never cached or model-made.
    s = summarize(df)
    by = {b["key"]: b["count"] for b in s["sentiment"]}
    negatives = df[(df["state"] == "done") & (df["sentiment"] == "negative")]
    verified = {
        "reviews": s["uploaded"], "analysed": s["analysed"], "failed": s["failed"], "pending": s["pending"],
        "mean_rating": s["mean_rating"], "positive": by.get("positive", 0), "neutral": by.get("neutral", 0),
        "negative": by.get("negative", 0), "positive_pct": pct(by.get("positive", 0), s["analysed"]),
        "negative_pct": pct(by.get("negative", 0), s["analysed"]), "high_urgency": s["high_total"],
        "high_open": s["high_open"],
        "by_category_negative": [b for b in _cat_buckets(negatives) if b["count"]],
        "by_platform": s["platform"],
    }
    base = {"analysis_id": analysis.id, "week_start": week_start, "week_end": week_end, "timezone": TIMEZONE,
            "mode": analysis.mode, "provider": analysis.provider, "verified": verified}
    analysed = df[df["state"] == "done"].sort_values("row_number")
    items = [InsightItem(id=r.review_id, sentiment=r.sentiment, category=r.category, urgency=r.urgency,
                         summary=r.summary) for r in analysed.itertuples()]
    return WeekInputs(analysis, week_start, week_end, base, by, items, _fingerprint(items, analysis.provider))


def _job(db: Session, inputs: WeekInputs, *, lock: bool = False) -> Report | None:
    query = select(Report).where(Report.analysis_id == inputs.analysis.id,
                                 Report.workspace_id == inputs.analysis.workspace_id,
                                 Report.week_start == inputs.week_start)
    if lock:
        query = query.with_for_update()
    return db.scalars(query.execution_options(populate_existing=True)).first()


def _is_current(job: Report | None, inputs: WeekInputs) -> bool:
    return job is not None and job.fingerprint == inputs.fingerprint and job.prompt_version == PROMPT_VERSION


def _state(db: Session, inputs: WeekInputs) -> tuple[str, dict[str, Any] | None, datetime]:
    """(status, prose payload if ready, time of that state). Stale jobs read as not started."""
    if not inputs.items:
        return "insufficient_data", None, utcnow()
    job = _job(db, inputs)
    if not _is_current(job, inputs):
        return "not_started", None, utcnow()
    assert job is not None
    if job.status == "ready" and job.payload is not None:
        return "ready", job.payload, job.finished_at or job.created_at
    if job.status in ("pending", "processing"):
        return job.status, None, job.requested_at or job.created_at
    return "ai_unavailable", None, job.finished_at or job.requested_at or job.created_at


def build_report(db: Session, analysis: Analysis, week_start: date | None) -> ReportOut:
    """Read-only: verified numbers plus whatever insights state exists. Never calls a model."""
    inputs = week_inputs(db, analysis, week_start)
    status, prose, when = _state(db, inputs)
    prose = prose or {"complaints": [], "praises": [], "actions": []}
    by = inputs.by_sentiment
    # Counts and shares for each theme come from the validated IDs and pandas denominators.
    neg_neutral = by.get("negative", 0) + by.get("neutral", 0)
    n_pos = by.get("positive", 0)
    return ReportOut.model_validate({
        **inputs.base,
        "status": status,
        "message": None if status == "ready" else MESSAGES[status],
        "generated_at": when,
        "complaints": [
            {**t, "count": len(set(t["review_ids"])), "share_pct": pct(len(set(t["review_ids"])), neg_neutral)}
            for t in prose["complaints"]
        ],
        "praises": [{**t, "count": len(set(t["review_ids"])), "share_pct": pct(len(set(t["review_ids"])), n_pos)}
                    for t in prose["praises"]],
        "actions": prose["actions"],
    })


def request_insights(db: Session, analysis: Analysis, week_start: date | None) -> ReportOut:
    """Queue insight generation for the week's current data. Idempotent.

    Repeating the request while a job for the same input is queued, running or ready changes nothing (no
    duplicate model calls). A failed job, or one whose input changed (e.g. reviews retried since), is re-queued;
    re-queuing replaces the claim token, so a worker still running the obsolete job cannot publish its result.
    """
    inputs = week_inputs(db, analysis, week_start)
    if inputs.items:
        _enqueue(db, inputs)
    return build_report(db, analysis, inputs.week_start)


def _enqueue(db: Session, inputs: WeekInputs) -> None:
    for _ in range(2):  # a concurrent first request may win the insert; then update its row instead
        job = _job(db, inputs, lock=True)
        now = utcnow()
        if job is None:
            db.add(Report(analysis_id=inputs.analysis.id, workspace_id=inputs.analysis.workspace_id,
                          week_start=inputs.week_start, fingerprint=inputs.fingerprint, payload=None,
                          status="pending", prompt_version=PROMPT_VERSION, attempts=0, requested_at=now))
            try:
                db.commit()
                return
            except IntegrityError:
                db.rollback()
                continue
        if _is_current(job, inputs) and job.status in ("pending", "processing", "ready"):
            db.rollback()  # release the row lock; nothing to do
            return
        job.fingerprint, job.prompt_version = inputs.fingerprint, PROMPT_VERSION
        job.status, job.payload, job.last_error = "pending", None, None
        job.claim_token, job.lease_expires_at, job.finished_at = None, None, None
        job.attempts, job.requested_at = 0, now
        db.commit()
        return
    raise ApiError(409, "conflict", "The report is being updated by another request; try again.")


def _cat_buckets(negatives) -> list[dict]:
    from app.ai.schemas import CATEGORIES
    from app.services.metrics import buckets

    return buckets(negatives["category"], CATEGORIES, len(negatives))
