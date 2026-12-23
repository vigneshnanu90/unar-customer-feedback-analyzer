"""Chain 1: individual review classification (ChatPromptTemplate | structured model, LCEL)."""

from typing import Any

from langchain_core.runnables import Runnable, RunnableLambda

from app.ai.fixture import urgent_signal
from app.ai.guards import check_review_analysis
from app.ai.prompts import classify_prompt, escape_review_text
from app.ai.providers import Provider
from app.ai.runtime import Outcome, run_bounded
from app.ai.schemas import ReviewAnalysis, ReviewInput
from app.config import Settings, get_settings


def _coerce(raw: Any) -> ReviewAnalysis:
    if isinstance(raw, ReviewAnalysis):
        return raw
    if isinstance(raw, dict):
        return ReviewAnalysis.model_validate(raw)
    raise ValueError("structured output missing")


def build_classify_chain(provider: Provider) -> Runnable[dict[str, Any], ReviewAnalysis]:
    """prompt → provider structured model → schema coercion → content guardrails."""
    return (
        classify_prompt
        | provider.review_model
        | RunnableLambda(_coerce, name="coerce_review_analysis")
        | RunnableLambda(check_review_analysis, name="review_guardrails")
    )


def prompt_inputs(item: ReviewInput) -> dict[str, Any]:
    # review_id is deliberately absent: it is preserved by the caller, never sent to or taken from the model.
    return {"platform": item.platform, "rating": item.rating, "review_text": escape_review_text(item.review_text)}


def escalate_urgency(outcome: Outcome[ReviewAnalysis], review_text: str) -> Outcome[ReviewAnalysis]:
    """Safety net: deterministic multilingual HIGH signals (illness, food safety, wrong order, abuse, refund or legal
    escalation) raise urgency to high. The model may raise urgency but never lower it below these rules."""
    if outcome.value is not None and outcome.value.urgency != "high" and urgent_signal(review_text):
        outcome.value = outcome.value.model_copy(update={"urgency": "high"})
    return outcome


def classify_batch(
    items: list[ReviewInput], provider: Provider, settings: Settings | None = None
) -> list[Outcome[ReviewAnalysis]]:
    """Classify one batch (≤ batch size) with bounded concurrency. Outcomes keep input order."""
    settings = settings or get_settings()
    chain = build_classify_chain(provider)

    def one(item: ReviewInput) -> Outcome[ReviewAnalysis]:
        inputs = prompt_inputs(item)
        outcome = run_bounded(
            lambda: chain.invoke(inputs),
            timeout=settings.ai_timeout_seconds,
            retries=settings.ai_max_retries,
            backoff=settings.ai_backoff_seconds,
        )
        return escalate_urgency(outcome, item.review_text)

    runner = RunnableLambda(one, name="classify_with_retries")
    return runner.batch(items, config={"max_concurrency": settings.ai_max_concurrency})
