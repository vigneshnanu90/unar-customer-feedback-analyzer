"""The workspace feedback pool: every stored review of one workspace (or one analysis), deduplicated.

Week-over-week comparison, drill-down, Ask Unar, scheduled reports and the PDF all read reviews through this one
function, so they count the same rows in the same way.

Deduplication policy (duplicate or overlapping uploads)
- A review's identity is (platform, review_id), case- and whitespace-insensitive. The same review uploaded twice
  (the same CSV again, or two exports whose date ranges overlap) is counted once.
- The copy kept is the most recent successfully analysed one; if no copy was analysed, the most recent copy.
  "Most recent" is the analysis creation time, then the analysis ID, so the choice is deterministic.
- Different review IDs are different reviews, even with identical text: Unar never guesses that two customers'
  reviews are the same one.
"""

from dataclasses import dataclass, field

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Analysis, ReviewAspect, ReviewResult
from app.services.metrics import COLUMNS

POOL_COLUMNS = [*COLUMNS, "analysis_id", "aspect_version", "analysis_created_at", "mode"]
TEXT_COLUMNS = ["review_text"]
DEDUPE_POLICY = "latest_analysed_copy"


@dataclass
class Pool:
    frame: pd.DataFrame
    analysis_ids: list[str]
    duplicates_removed: int
    modes: list[str] = field(default_factory=list)


def load_pool(db: Session, workspace_id: str, analysis_id: str | None = None, *, with_text: bool = False) -> Pool:
    columns = [getattr(ReviewResult, c) for c in COLUMNS] + [ReviewResult.analysis_id, ReviewResult.aspect_version,
                                                              Analysis.created_at, Analysis.mode]
    names = list(POOL_COLUMNS)
    if with_text:
        columns.append(ReviewResult.review_text)
        names += TEXT_COLUMNS
    query = (select(*columns).join(Analysis, Analysis.id == ReviewResult.analysis_id)
             .where(ReviewResult.workspace_id == workspace_id, Analysis.workspace_id == workspace_id))
    if analysis_id is not None:
        query = query.where(ReviewResult.analysis_id == analysis_id)
    rows = db.execute(query).all()
    df = pd.DataFrame([tuple(r) for r in rows], columns=names)
    if df.empty:
        df = pd.DataFrame({c: pd.Series(dtype="object") for c in names})
    df["review_date"] = pd.to_datetime(df["review_date"]).dt.date
    df["rating"] = pd.to_numeric(df["rating"])

    before = len(df)
    if before:
        df["_key"] = df["platform"].astype(str).str.strip().str.casefold() + "\x1f" + \
            df["review_id"].astype(str).str.strip().str.casefold()
        df["_done"] = (df["state"] == "done").astype(int)
        df = (df.sort_values(["_done", "analysis_created_at", "analysis_id"], ascending=[False, False, False])
              .drop_duplicates("_key", keep="first")
              .drop(columns=["_key", "_done"])
              .sort_values(["review_date", "analysis_created_at", "row_number"])
              .reset_index(drop=True))
    return Pool(frame=df, analysis_ids=sorted(set(df["analysis_id"].dropna().tolist())),
                duplicates_removed=before - len(df), modes=sorted(set(df["mode"].dropna().tolist())))


def load_aspects(db: Session, workspace_id: str, frame: pd.DataFrame) -> pd.DataFrame:
    """Aspect rows (review_result_id, category, sentiment, evidence) for the reviews in `frame`, workspace-scoped."""
    cols = ["review_result_id", "category", "sentiment", "evidence"]
    analysis_ids = sorted(set(frame["analysis_id"].dropna().tolist())) if not frame.empty else []
    if not analysis_ids:
        return pd.DataFrame({c: pd.Series(dtype="object") for c in cols})
    rows = db.execute(
        select(ReviewAspect.review_result_id, ReviewAspect.category, ReviewAspect.sentiment, ReviewAspect.evidence)
        .where(ReviewAspect.workspace_id == workspace_id, ReviewAspect.analysis_id.in_(analysis_ids))
    ).all()
    aspects = pd.DataFrame([tuple(r) for r in rows], columns=cols)
    if aspects.empty:
        return pd.DataFrame({c: pd.Series(dtype="object") for c in cols})
    return aspects[aspects["review_result_id"].isin(set(frame["id"].tolist()))].reset_index(drop=True)
