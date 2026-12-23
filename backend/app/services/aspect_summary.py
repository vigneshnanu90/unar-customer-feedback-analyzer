"""Aspect analytics. Denominator: analysed reviews whose aspects were analysed (`covered`).

Reviews classified before aspect analysis existed have no aspect rows because nobody looked, not because they
mention nothing, so they are excluded from the denominator and reported separately as `not_covered`.
"""

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.ai.schemas import CATEGORIES
from app.services.metrics import between
from app.services.pool import load_aspects, load_pool


def _pct(n: int, d: int) -> float | None:
    return round(n * 100.0 / d, 1) if d else None


def aspect_summary(db: Session, workspace_id: str, *, analysis_id: str | None = None, date_from: date | None = None,
                   date_to: date | None = None) -> dict[str, Any]:
    frame = between(load_pool(db, workspace_id, analysis_id).frame, date_from, date_to)
    analysed = frame[frame["state"] == "done"]
    covered = analysed[analysed["aspect_version"].notna()]
    aspects = load_aspects(db, workspace_id, covered)
    multi = int((aspects.groupby("review_result_id").size() >= 2).sum()) if not aspects.empty else 0
    rows = []
    for category in CATEGORIES:
        part = aspects[aspects["category"] == category]
        counts = part["sentiment"].value_counts()
        mentions = len(part)
        rows.append({"category": category, "mentions": mentions, "positive": int(counts.get("positive", 0)),
                     "neutral": int(counts.get("neutral", 0)), "negative": int(counts.get("negative", 0)),
                     "mention_pct": _pct(mentions, len(covered)),
                     "negative_pct": _pct(int(counts.get("negative", 0)), len(covered))})
    return {"analysis_id": analysis_id, "date_from": date_from, "date_to": date_to, "analysed": len(analysed),
            "covered": len(covered), "not_covered": len(analysed) - len(covered), "multi_aspect_reviews": multi,
            "categories": rows,
            "denominator": f"{len(covered)} analysed reviews with aspect analysis"}
