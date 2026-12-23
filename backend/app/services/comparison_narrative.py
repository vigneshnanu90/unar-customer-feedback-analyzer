"""Optional AI wording for a week-over-week comparison, grounded in the verified metric table.

The model receives the metric table (IDs, labels, directions and verified values) and returns sentences that cite
metric IDs and contain no digits; the UI shows the verified numbers next to each sentence. Output that cites an
unknown ID or writes a number is rejected. Results are cached per workspace and comparison fingerprint (which covers
the numbers, the provider and the prompt version), so asking again costs nothing.
"""

import hashlib
import json
from typing import Any

from langchain_core.runnables import RunnableLambda
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.guards import check_cited, check_digit_free
from app.ai.prompts import NARRATIVE_PROMPT_VERSION, narrative_prompt
from app.ai.providers import LiveAIDisabled, Provider, model_for
from app.ai.runtime import run_bounded
from app.ai.schemas import ComparisonNarrativeOutput
from app.config import Settings, get_settings
from app.models import ComparisonNarrative, as_utc, utcnow

CATEGORY_LABEL = {"food_quality": "Food quality complaints", "delivery": "Delivery complaints",
                  "price": "Price complaints", "staff": "Staff complaints", "packaging": "Packaging complaints",
                  "app": "App complaints"}


def metric_table(comparison: dict[str, Any]) -> list[dict[str, Any]]:
    """The citable rows: headline metrics plus complaint share per category."""
    rows = [{"id": m["id"], "label": m["label"], "polarity": m["polarity"], "assessment": m["assessment"],
             "direction": m["direction"], "low_sample": m["low_sample"], "current": m["current"],
             "previous": m["previous"], "change": m["change"], "unit": m["unit"],
             "magnitude": abs(m["relative_change_pct"] if m["kind"] == "count" and m["relative_change_pct"]
                              is not None else (m["change"] or 0))}
            for m in comparison["metrics"] if m["id"] not in ("reviews", "analysed")]
    low = "low_sample" in comparison["warnings"]
    for c in comparison["categories"]:
        pp = c["change_pp"]
        if pp is None:
            assessment, direction = "no_previous_data", "none"
        elif abs(pp) < 0.05:
            assessment, direction = "unchanged", "flat"
        else:
            assessment, direction = ("deteriorated", "up") if pp > 0 else ("improved", "down")
        rows.append({"id": f"category:{c['key']}", "label": CATEGORY_LABEL.get(c["key"], c["key"]),
                     "polarity": "lower_better", "assessment": assessment, "direction": direction,
                     "low_sample": low, "current": c["current_pct"], "previous": c["previous_pct"],
                     "change": pp, "unit": "pp", "magnitude": abs(pp or 0)})
    return rows


def _cache_key(comparison: dict[str, Any], provider: Provider) -> str:
    raw = f"{comparison['fingerprint']}|{provider.name}|{NARRATIVE_PROMPT_VERSION}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _validate(result: Any, known: set[str]) -> ComparisonNarrativeOutput:
    out = result if isinstance(result, ComparisonNarrativeOutput) else ComparisonNarrativeOutput.model_validate(result)
    check_digit_free(out.headline, *[p.text for p in out.points])
    points = [p.model_copy(update={"metric_ids": check_cited(p.metric_ids, known)}) for p in out.points]
    return out.model_copy(update={"points": points})


def get_or_create_narrative(db: Session, workspace_id: str, comparison: dict[str, Any], provider: Provider,
                            settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    base = {"fingerprint": comparison["fingerprint"], "provider": provider.name, "mode": provider.mode}
    if comparison["current"]["analysed"] == 0 or comparison["previous"]["analysed"] == 0:
        return {**base, "status": "insufficient_data", "headline": None, "points": [], "generated_at": None}
    key = _cache_key(comparison, provider)
    cached = db.scalar(select(ComparisonNarrative).where(ComparisonNarrative.workspace_id == workspace_id,
                                                         ComparisonNarrative.fingerprint == key))
    if cached is not None:
        return {**base, "status": "ready", **cached.payload, "generated_at": as_utc(cached.created_at)}

    table = metric_table(comparison)
    known = {r["id"] for r in table}
    label = f"{comparison['current']['label']} against {comparison['previous']['label']}"
    inputs = {"label": label, "table": "\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in table)}
    try:
        chain = narrative_prompt | model_for(provider, ComparisonNarrativeOutput) | RunnableLambda(
            lambda r: _validate(r, known))
    except LiveAIDisabled:
        return {**base, "status": "ai_unavailable", "headline": None, "points": [], "generated_at": None}
    outcome = run_bounded(lambda: chain.invoke(inputs), timeout=settings.ai_timeout_seconds,
                          retries=settings.ai_max_retries, backoff=settings.ai_backoff_seconds)
    if not outcome.ok or outcome.value is None:
        return {**base, "status": "ai_unavailable", "error": outcome.error, "headline": None, "points": [],
                "generated_at": None}
    payload = {"headline": outcome.value.headline, "points": [p.model_dump() for p in outcome.value.points]}
    row = ComparisonNarrative(workspace_id=workspace_id, fingerprint=key, provider=provider.name,
                              mode=provider.mode, payload=payload)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:  # a concurrent request cached the same wording first: use theirs
        db.rollback()
        cached = db.scalar(select(ComparisonNarrative).where(ComparisonNarrative.workspace_id == workspace_id,
                                                             ComparisonNarrative.fingerprint == key))
        assert cached is not None
        row, payload = cached, cached.payload
    return {**base, "status": "ready", **payload, "generated_at": as_utc(row.created_at) or utcnow()}
