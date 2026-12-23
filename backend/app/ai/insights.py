"""Chain 2: weekly insights. The model writes prose that cites IDs; pandas computes every number."""

import json
from collections import OrderedDict
from typing import Any

from langchain_core.runnables import Runnable, RunnableLambda

from app.ai.guards import check_insights
from app.ai.prompts import insights_prompt
from app.ai.providers import Provider
from app.ai.runtime import Outcome, run_bounded
from app.ai.schemas import Action, InsightItem, Theme, WeeklyInsights
from app.config import Settings, get_settings

CHUNK_SIZE = 80


def _coerce(raw: Any) -> WeeklyInsights:
    if isinstance(raw, WeeklyInsights):
        return raw
    if isinstance(raw, dict):
        return WeeklyInsights.model_validate(raw)
    raise ValueError("structured output missing")


def build_insights_chain(provider: Provider) -> Runnable[dict[str, Any], WeeklyInsights]:
    return insights_prompt | provider.insights_model | RunnableLambda(_coerce, name="coerce_weekly_insights")


def render_items(items: list[InsightItem]) -> str:
    return "\n".join(json.dumps(i.model_dump(), ensure_ascii=False) for i in items)


def _merge(parts: list[WeeklyInsights]) -> WeeklyInsights:
    """Merge chunk outputs: same-titled themes union their IDs; actions keep first occurrence."""

    def merge_themes(themes: list[Theme]) -> list[Theme]:
        merged: OrderedDict[str, Theme] = OrderedDict()
        for t in themes:
            key = t.title.strip().lower()
            if key in merged:
                ids = list(dict.fromkeys([*merged[key].review_ids, *t.review_ids]))
                merged[key] = merged[key].model_copy(update={"review_ids": ids})
            else:
                merged[key] = t
        return sorted(merged.values(), key=lambda t: -len(set(t.review_ids)))

    actions: OrderedDict[str, Action] = OrderedDict()
    for part in parts:
        for a in part.actions:
            key = a.action.strip().lower()
            if key in actions:
                ids = list(dict.fromkeys([*actions[key].review_ids, *a.review_ids]))
                actions[key] = actions[key].model_copy(update={"review_ids": ids})
            else:
                actions[key] = a
    ranked_actions = sorted(actions.values(), key=lambda a: -len(set(a.review_ids)))
    return WeeklyInsights(
        complaints=merge_themes([t for p in parts for t in p.complaints])[:6],
        praises=merge_themes([t for p in parts for t in p.praises])[:6],
        actions=ranked_actions[:6],
    )


def generate_insights(
    items: list[InsightItem], week_label: str, provider: Provider, settings: Settings | None = None
) -> Outcome[WeeklyInsights]:
    """Run chain 2 over compact items, chunking as needed, then validate against the input IDs."""
    settings = settings or get_settings()
    if not items:
        return Outcome(WeeklyInsights(), None, 0)
    chain = build_insights_chain(provider)
    require_actions = len(items) >= 3
    parts: list[WeeklyInsights] = []
    attempts = 0
    for start in range(0, len(items), CHUNK_SIZE):
        chunk = items[start : start + CHUNK_SIZE]
        inputs = {"week_label": week_label, "items": render_items(chunk)}

        def attempt(inputs: dict[str, Any] = inputs, chunk: list[InsightItem] = chunk) -> WeeklyInsights:
            # Validate each chunk on its own IDs (actions are only required for the merged result).
            return check_insights(chain.invoke(inputs), chunk, require_actions=False)

        outcome = run_bounded(
            attempt, timeout=settings.ai_timeout_seconds, retries=settings.ai_max_retries,
            backoff=settings.ai_backoff_seconds,
        )
        attempts += outcome.attempts
        if not outcome.ok:
            return Outcome(None, outcome.error, attempts)
        assert outcome.value is not None
        parts.append(outcome.value)
    merged = _merge(parts)
    try:
        return Outcome(check_insights(merged, items, require_actions=require_actions), None, attempts)
    except ValueError as exc:
        return Outcome(None, f"guardrail:{exc}", attempts)
