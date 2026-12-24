"""Chain 1: individual review classification (ChatPromptTemplate | structured model, LCEL)."""

import logging
from collections.abc import Callable, Iterator
from typing import Any

from langchain_core.runnables import Runnable, RunnableLambda, RunnableParallel

from app.ai.aspects import validate_aspects
from app.ai.fixture import urgent_signal
from app.ai.guards import GuardrailViolation, check_review_analysis, language_from_script
from app.ai.prompts import classify_prompt, escape_review_text
from app.ai.providers import Provider
from app.ai.runtime import Outcome, run_bounded
from app.ai.schemas import ReviewAnalysis, ReviewInput
from app.config import Settings, get_settings

log = logging.getLogger("unar.ai")

# Used in place of a suggested reply that broke a reply rule. It promises nothing and claims no action.
SAFE_REPLY = ("Thank you for taking the time to share your feedback. Please share your order details with our "
              "support team so we can look into this.")


def guard_review(result: ReviewAnalysis, review_text: str | None = None) -> ReviewAnalysis:
    """Content guardrails, keeping a valid analysis whose only fault is its suggested reply.

    `review_text` is the customer's review: a reply may acknowledge only what it confirms (`app.ai.claims`).
    The language label is first made consistent with the review's script (`language_from_script`).
    A reply that promises a refund or claims an action is never kept: it is replaced by SAFE_REPLY, and the
    summary, sentiment, category and urgency (checked in full) are kept. Any other violation still rejects the
    result, so it is retried and, failing that, marked for review.
    """
    language = language_from_script(result.language, review_text)
    if language != result.language:
        result = result.corrected("language", language)
    try:
        return check_review_analysis(result, review_text)
    except GuardrailViolation as exc:
        if str(exc) != "reply_promises_or_claims_action":
            raise
        log.info("suggested reply rejected by guardrail; using the safe reply")
        safe = check_review_analysis(result.model_copy(update={"suggested_reply": SAFE_REPLY}), review_text)
        safe._reply_replaced = True
        return safe


def _coerce(raw: Any) -> ReviewAnalysis:
    if isinstance(raw, ReviewAnalysis):
        return raw
    if isinstance(raw, dict):
        return ReviewAnalysis.model_validate(raw)
    raise ValueError("structured output missing")


def build_classify_chain(provider: Provider) -> Runnable[dict[str, Any], ReviewAnalysis]:
    """prompt → provider structured model → schema coercion → content guardrails (which also see the review)."""
    analyse = classify_prompt | provider.review_model | RunnableLambda(_coerce, name="coerce_review_analysis")
    return (
        RunnableParallel(result=analyse, review_text=RunnableLambda(lambda inputs: inputs.get("review_text")))
        | RunnableLambda(lambda d: guard_review(d["result"], d["review_text"]), name="review_guardrails")
    )


def prompt_inputs(item: ReviewInput) -> dict[str, Any]:
    # review_id is deliberately absent: it is preserved by the caller, never sent to or taken from the model.
    return {"platform": item.platform, "rating": item.rating, "review_text": escape_review_text(item.review_text)}


def escalate_urgency(outcome: Outcome[ReviewAnalysis], review_text: str) -> Outcome[ReviewAnalysis]:
    """Safety net: deterministic multilingual HIGH signals (illness, food safety, wrong order, abuse, refund or legal
    escalation) raise urgency to high. The model may raise urgency but never lower it below these rules."""
    if outcome.value is not None and outcome.value.urgency != "high" and urgent_signal(review_text):
        outcome.value = outcome.value.corrected("urgency", "high")
    return outcome


def keep_quoted_aspects(outcome: Outcome[ReviewAnalysis], review_text: str) -> Outcome[ReviewAnalysis]:
    """Drop aspects whose evidence is not quoted from the review (or repeat a category). Never fails the review."""
    if outcome.value is not None and outcome.value.aspects:
        outcome.value = outcome.value.model_copy(
            update={"aspects": validate_aspects(outcome.value.aspects, review_text)})
    return outcome


def _classifier(provider: Provider, settings: Settings) -> Callable[[ReviewInput], Outcome[ReviewAnalysis]]:
    chain = build_classify_chain(provider)

    def one(item: ReviewInput) -> Outcome[ReviewAnalysis]:
        inputs = prompt_inputs(item)
        rejected: list[str] = []

        def attempt() -> ReviewAnalysis:
            try:
                return chain.invoke(inputs)
            except GuardrailViolation as exc:
                rejected.append(f"{exc} ({exc.detail})" if exc.detail else str(exc))
                raise

        outcome = run_bounded(
            attempt,
            timeout=settings.ai_timeout_seconds,
            retries=settings.ai_max_retries,
            backoff=settings.ai_backoff_seconds,
        )
        outcome = keep_quoted_aspects(escalate_urgency(outcome, item.review_text), item.review_text)
        outcome.rejections = list(rejected)
        if rejected:
            log.info("review %s: guardrail rejected %d attempt(s): %s", item.review_id, len(rejected),
                     ", ".join(rejected))
        if outcome.value is not None and outcome.value.corrections:
            # Field names and labels only, never review text: lets an evaluation separate the model's own answer.
            log.info("review %s: deterministic corrections %s", item.review_id,
                     ", ".join(f"{k} {v}->{getattr(outcome.value, k)}" for k, v in sorted(
                         outcome.value.corrections.items())))
        return outcome

    return one


def classify_batch(
    items: list[ReviewInput], provider: Provider, settings: Settings | None = None
) -> list[Outcome[ReviewAnalysis]]:
    """Classify one batch (≤ batch size) with bounded concurrency. Outcomes keep input order."""
    settings = settings or get_settings()
    runner = RunnableLambda(_classifier(provider, settings), name="classify_with_retries")
    return runner.batch(items, config={"max_concurrency": settings.ai_max_concurrency})


def classify_stream(
    items: list[ReviewInput],
    provider: Provider,
    settings: Settings | None = None,
    should_start: Callable[[int], bool] | None = None,
) -> Iterator[tuple[int, Outcome[ReviewAnalysis] | None]]:
    """Yield (index, outcome) as each review finishes, with the same bounded concurrency as classify_batch.

    `should_start(index)` is checked just before a review is sent to the model; when it returns False the review is
    skipped (no model call) and yielded with outcome None. The worker uses this to stop early when it has lost
    ownership of a row or is shutting down.
    """
    settings = settings or get_settings()
    classify = _classifier(provider, settings)

    def one(indexed: tuple[int, ReviewInput]) -> Outcome[ReviewAnalysis] | None:
        index, item = indexed
        if should_start is not None and not should_start(index):
            return None
        return classify(item)

    runner = RunnableLambda(one, name="classify_with_retries")
    yield from runner.batch_as_completed(
        list(enumerate(items)), config={"max_concurrency": settings.ai_max_concurrency}
    )
