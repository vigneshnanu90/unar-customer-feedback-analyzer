"""Workspace-level drill-down: the reviews behind a comparison number, counted exactly as the comparison counts
them (the same deduplicated pool, the same week boundaries)."""

from datetime import date, timedelta

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import ReviewResult
from app.schemas import ReviewOut
from app.services.metrics import between
from app.services.pool import load_aspects, load_pool
from app.services.reviews import STATUSES, ReviewFilters, aspects_for, review_out

URGENCY_RANK = {"high": 0, "medium": 1, "low": 2}


def _status_mask(df: pd.DataFrame, statuses: list[str]) -> pd.Series:
    masks = {
        "open": (df["state"] == "done") & (df["resolution"] == "open"),
        "resolved": (df["state"] == "done") & (df["resolution"] == "resolved"),
        "needs_review": df["state"] == "failed",
        "pending": df["state"].isin(["pending", "processing"]),
    }
    out = pd.Series(False, index=df.index)
    for s in statuses:
        out |= masks[s]
    return out


def list_pool_reviews(db: Session, workspace_id: str, f: ReviewFilters, *, week_start: date | None,
                      analysis_id: str | None, page: int, page_size: int) -> tuple[list[ReviewOut], int]:
    bad = [s for s in f.status if s not in STATUSES]
    if bad:
        raise ApiError(422, "validation_error", "Unknown status filter.",
                       [{"row": None, "field": "status", "code": "invalid", "message": ", ".join(bad)}])
    if week_start is not None and week_start.weekday() != 0:
        raise ApiError(422, "validation_error", "week_start must be a Monday (weeks run Monday–Sunday, India time).",
                       [{"row": None, "field": "week_start", "code": "not_monday", "message": str(week_start)}])
    pool = load_pool(db, workspace_id, analysis_id, with_text=bool(f.q and f.q.strip()))
    df = pool.frame
    if week_start is not None:
        df = between(df, week_start, week_start + timedelta(days=6))
    df = between(df, f.date_from, f.date_to)
    for column, values in (("platform", f.platform), ("language", f.language), ("rating", f.rating),
                           ("category", f.category), ("urgency", f.urgency), ("sentiment", f.sentiment)):
        if values:
            df = df[df[column].isin(values)]
    if f.status:
        df = df[_status_mask(df, f.status)]
    if f.q and f.q.strip():
        needle = f.q.strip()[:200].casefold()
        hay = (df["review_text"].fillna("") + "\x1f" + df["summary"].fillna("") + "\x1f" + df["review_id"].fillna(""))
        df = df[hay.str.casefold().str.contains(needle, regex=False)]
    if f.aspect or f.aspect_sentiment:
        aspects = load_aspects(db, workspace_id, df)
        if f.aspect:
            aspects = aspects[aspects["category"].isin(f.aspect)]
        if f.aspect_sentiment:
            aspects = aspects[aspects["sentiment"].isin(f.aspect_sentiment)]
        df = df[df["id"].isin(set(aspects["review_result_id"].tolist()))]

    total = len(df)
    if not total:
        return [], 0
    ordered = df.assign(_u=df["urgency"].map(URGENCY_RANK).fillna(3)).sort_values(
        ["_u", "review_date", "review_id"], ascending=[True, False, True])
    page_ids = ordered["id"].iloc[(page - 1) * page_size: page * page_size].tolist()
    modes = dict(zip(ordered["id"], ordered["mode"], strict=True))
    rows = {r.id: r for r in db.scalars(select(ReviewResult).where(
        ReviewResult.id.in_(page_ids), ReviewResult.workspace_id == workspace_id)).all()}
    found = [rows[i] for i in page_ids if i in rows]
    aspects_by_row = aspects_for(db, found)
    return [review_out(r, modes[r.id], aspects_by_row.get(r.id)) for r in found], total
