"""A5 weekly report: pandas numbers + chain 2 prose grounded in stored review IDs. Cached per week."""

import hashlib
import json
import logging
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.insights import generate_insights
from app.ai.schemas import InsightItem
from app.errors import ApiError
from app.models import Analysis, Report, utcnow
from app.schemas import ReportOut, WeekOut
from app.services.metrics import between, load_frame, pct, summarize, week_start_for, weeks
from app.services.processing import provider_for

log = logging.getLogger("unar.reports")

TIMEZONE = "Asia/Kolkata"


def list_weeks(db: Session, analysis: Analysis) -> list[WeekOut]:
    return [WeekOut.model_validate(w) for w in weeks(load_frame(db, analysis))]


def _fingerprint(items: list[InsightItem], provider_name: str) -> str:
    """Identity of chain 2's input. Triage changes (resolve/reopen) do not change it, so no new model call."""
    payload = [provider_name, *[i.model_dump() for i in items]]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def build_report(db: Session, analysis: Analysis, week_start: date | None) -> ReportOut:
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
    fingerprint = _fingerprint(items, analysis.provider)
    cached = db.scalar(select(Report).where(
        Report.analysis_id == analysis.id, Report.workspace_id == analysis.workspace_id,
        Report.week_start == week_start))

    if cached is not None and cached.fingerprint == fingerprint:
        prose = cached.payload
    elif not items:
        prose = {"status": "insufficient_data", "complaints": [], "praises": [], "actions": [],
                 "message": "No analysed reviews in this week, so there is not enough data for insights.",
                 "generated_at": utcnow().isoformat()}
    else:
        provider = provider_for(analysis)
        label = f"{week_start:%d %b %Y} to {week_end:%d %b %Y}"
        outcome = generate_insights(items, label, provider) if provider else None
        if outcome is None or not outcome.ok or outcome.value is None:
            # Error code only (never review text): makes provider/guardrail failures visible to operators.
            log.warning("weekly insights unavailable for analysis %s week %s: %s", analysis.id, week_start,
                        "provider not available" if outcome is None else outcome.error)
            prose = {"status": "ai_unavailable", "complaints": [], "praises": [], "actions": [],
                     "message": "Insights could not be generated and verified. The numbers shown are still exact.",
                     "generated_at": utcnow().isoformat()}
        else:
            prose = {"status": "ready", "message": None, "generated_at": utcnow().isoformat(),
                     "complaints": [t.model_dump() for t in outcome.value.complaints],
                     "praises": [t.model_dump() for t in outcome.value.praises],
                     "actions": [a.model_dump() for a in outcome.value.actions]}
        if prose["status"] == "ready":  # only successful prose is cached; failures retry next time
            if cached is None:
                db.add(Report(analysis_id=analysis.id, workspace_id=analysis.workspace_id, week_start=week_start,
                              fingerprint=fingerprint, payload=prose))
            else:
                cached.fingerprint, cached.payload = fingerprint, prose
            db.commit()

    # Counts and shares for each theme come from the validated IDs and pandas denominators.
    neg_neutral = by.get("negative", 0) + by.get("neutral", 0)
    n_pos = by.get("positive", 0)
    return ReportOut.model_validate({
        **base,
        "status": prose["status"],
        "message": prose.get("message"),
        "generated_at": prose["generated_at"],
        "complaints": [
            {**t, "count": len(set(t["review_ids"])), "share_pct": pct(len(set(t["review_ids"])), neg_neutral)}
            for t in prose["complaints"]
        ],
        "praises": [{**t, "count": len(set(t["review_ids"])), "share_pct": pct(len(set(t["review_ids"])), n_pos)}
                    for t in prose["praises"]],
        "actions": prose["actions"],
    })


def _cat_buckets(negatives) -> list[dict]:
    from app.ai.schemas import CATEGORIES
    from app.services.metrics import buckets

    return buckets(negatives["category"], CATEGORIES, len(negatives))
