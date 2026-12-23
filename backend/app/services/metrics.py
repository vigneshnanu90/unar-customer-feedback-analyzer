"""pandas metrics shared by the dashboard (A4) and weekly reports (A5). The only source of numbers."""

from datetime import date, timedelta

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.schemas import CATEGORIES, LANGUAGES, SENTIMENTS, URGENCIES
from app.models import Analysis, ReviewResult

COLUMNS = ["id", "review_id", "row_number", "review_date", "platform", "rating", "state", "sentiment", "category",
           "urgency", "language", "summary", "resolution"]


def load_frame(db: Session, analysis: Analysis) -> pd.DataFrame:
    rows = db.execute(
        select(*[getattr(ReviewResult, c) for c in COLUMNS]).where(
            ReviewResult.analysis_id == analysis.id, ReviewResult.workspace_id == analysis.workspace_id)
    ).all()
    df = pd.DataFrame([tuple(r) for r in rows], columns=COLUMNS)
    if df.empty:
        df = pd.DataFrame({c: pd.Series(dtype="object") for c in COLUMNS})
    df["review_date"] = pd.to_datetime(df["review_date"]).dt.date
    df["rating"] = pd.to_numeric(df["rating"])
    return df


def between(df: pd.DataFrame, start: date | None, end: date | None) -> pd.DataFrame:
    mask = pd.Series(True, index=df.index)
    if start:
        mask &= df["review_date"] >= start
    if end:
        mask &= df["review_date"] <= end
    return df[mask]


def pct(count: int, denominator: int) -> float | None:
    return round(count * 100.0 / denominator, 1) if denominator else None


def buckets(series: pd.Series, keys: tuple[str, ...] | None, denominator: int) -> list[dict]:
    counts = series.value_counts()
    ordered = list(keys) if keys else sorted(counts.index.tolist())
    extra = [k for k in counts.index.tolist() if keys and k not in keys]
    return [{"key": str(k), "count": int(counts.get(k, 0)), "pct": pct(int(counts.get(k, 0)), denominator)}
            for k in [*ordered, *extra]]


def summarize(df: pd.DataFrame) -> dict:
    """Core numbers for any slice of rows. Denominators: uploaded = all rows, analysed = state done."""
    analysed = df[df["state"] == "done"]
    n_all, n_done = len(df), len(analysed)
    high = analysed[analysed["urgency"] == "high"]
    return {
        "uploaded": n_all,
        "analysed": n_done,
        "failed": int((df["state"] == "failed").sum()),
        "pending": int(df["state"].isin(["pending", "processing"]).sum()),
        "mean_rating": round(float(df["rating"].mean()), 2) if n_all else None,
        "sentiment": buckets(analysed["sentiment"], SENTIMENTS, n_done),
        "category": buckets(analysed["category"], CATEGORIES, n_done),
        "language": buckets(analysed["language"], LANGUAGES, n_done),
        "urgency": buckets(analysed["urgency"], URGENCIES, n_done),
        "platform": buckets(df["platform"], None, n_all),
        "high_total": len(high),
        "high_open": int((high["resolution"] == "open").sum()),
        "high_resolved": int((high["resolution"] == "resolved").sum()),
    }


def daily(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    out = []
    for day, group in sorted(df.groupby("review_date"), key=lambda kv: kv[0]):
        done = group[group["state"] == "done"]
        out.append({
            "date": day,
            "total": len(group),
            "positive": int((done["sentiment"] == "positive").sum()),
            "neutral": int((done["sentiment"] == "neutral").sum()),
            "negative": int((done["sentiment"] == "negative").sum()),
            "high": int((done["urgency"] == "high").sum()),
        })
    return out


def week_start_for(d: date) -> date:
    """Monday of the Monday–Sunday week. Review dates are calendar dates in India time (Asia/Kolkata)."""
    return d - timedelta(days=d.weekday())


def weeks(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    starts = df["review_date"].map(week_start_for)
    out = []
    for start in sorted(starts.unique(), reverse=True):
        part = df[starts == start]
        out.append({"week_start": start, "week_end": start + timedelta(days=6), "reviews": len(part),
                    "analysed": int((part["state"] == "done").sum())})
    return out
