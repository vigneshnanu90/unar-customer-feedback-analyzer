"""AI provider interface: deterministic fixture (default) or configuration-gated live adapters (OpenAI, Gemini).

Live adapters are built only when every owner approval is configured, and every live call passes through a
cost guard that refuses the request before it is sent if its worst-case price exceeds UNAR_AI_MAX_COST_USD.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import BaseModel

from app.ai.fixture import fixture_insights_model, fixture_review_model
from app.ai.fixture_intel import fixture_structured_model
from app.ai.schemas import ReviewAnalysis, WeeklyInsights
from app.config import Settings, get_settings

LIVE_PROVIDERS = ("openai", "gemini")


class LiveAIDisabled(RuntimeError):
    """Raised when live inference is requested without every owner approval in place."""


class CostCeilingExceeded(RuntimeError):
    """Raised before sending a request whose worst-case cost is above the configured ceiling."""


@dataclass(frozen=True)
class Provider:
    name: str
    mode: Literal["demo", "live"]
    review_model: Runnable[Any, Any]
    insights_model: Runnable[Any, Any]
    # Structured model for any further output schema (replies, comparison wording, Ask Unar wording).
    structured: Callable[[type[BaseModel]], Runnable[Any, Any]] | None = None


def model_for(provider: Provider, schema: type[BaseModel]) -> Runnable[Any, Any]:
    """The provider's structured model for `schema`. Demo providers fall back to the deterministic fixture."""
    if provider.structured is not None:
        return provider.structured(schema)
    if provider.mode == "demo":
        return fixture_structured_model(schema)
    raise LiveAIDisabled(f"provider {provider.name!r} has no structured model for {schema.__name__}")


def fixture_provider() -> Provider:
    return Provider("fixture", "demo", fixture_review_model(), fixture_insights_model(), fixture_structured_model)


def _secret_missing(value: Any) -> bool:
    return value is None or not value.get_secret_value().strip()


def live_gate_problems(settings: Settings) -> list[str]:
    """Every reason the configured live provider may not run. Empty means all approvals are configured."""
    provider = settings.ai_provider
    problems = []
    if provider not in LIVE_PROVIDERS:
        return [f"UNAR_AI_PROVIDER {provider!r} is not a live provider ({', '.join(LIVE_PROVIDERS)})"]
    if not settings.live_ai_enabled:
        problems.append("UNAR_LIVE_AI_ENABLED is not true")
    if provider == "openai":
        if _secret_missing(settings.openai_api_key):
            problems.append("OPENAI_API_KEY is not set")
        if not settings.openai_model.strip():
            problems.append("UNAR_OPENAI_MODEL is blank (owner decision)")
    else:
        if _secret_missing(settings.google_api_key):
            problems.append("GOOGLE_API_KEY is not set")
        if not settings.gemini_model.strip():
            problems.append("UNAR_GEMINI_MODEL is blank (owner decision)")
        if not settings.gemini_region.strip():
            problems.append("UNAR_GEMINI_REGION is blank (owner decision)")
    if settings.ai_max_cost_usd <= 0:
        problems.append("UNAR_AI_MAX_COST_USD must be positive")
    if settings.ai_input_usd_per_mtok <= 0 or settings.ai_output_usd_per_mtok <= 0:
        problems.append("UNAR_AI_INPUT_USD_PER_MTOK and UNAR_AI_OUTPUT_USD_PER_MTOK must be the model's list prices")
    if settings.ai_max_output_tokens <= 0:
        problems.append("UNAR_AI_MAX_OUTPUT_TOKENS must be positive")
    return problems


def worst_case_cost_usd(prompt_text: str, schema: type[BaseModel], settings: Settings) -> float:
    """Upper bound for one request: every character counted as a token (BPE tokens are >= 1 character, and Tamil
    script tokenizes densely), plus the output schema sent as a tool definition, plus the full output allowance."""
    input_tokens = len(prompt_text) + len(json.dumps(schema.model_json_schema())) + 200  # message/tool framing
    return (input_tokens * settings.ai_input_usd_per_mtok
            + settings.ai_max_output_tokens * settings.ai_output_usd_per_mtok) / 1_000_000


def cost_guarded(model: Runnable[Any, Any], schema: type[BaseModel], settings: Settings) -> Runnable[Any, Any]:
    """Refuse the call (no request sent) when the worst-case price of the invocation, every allowed retry
    included, exceeds the per-invocation ceiling."""

    attempts = settings.ai_max_retries + 1  # the ceiling covers the whole invocation, retries included

    def guard(prompt: Any) -> Any:
        text = prompt.to_string() if hasattr(prompt, "to_string") else str(prompt)
        cost = worst_case_cost_usd(text, schema, settings) * attempts
        if cost > settings.ai_max_cost_usd:
            raise CostCeilingExceeded(
                f"worst-case cost ${cost:.4f} over {attempts} attempt(s) exceeds UNAR_AI_MAX_COST_USD "
                f"${settings.ai_max_cost_usd:.4f}")
        return prompt

    return RunnableLambda(guard, name="cost_ceiling") | model


def _structured(llm: BaseChatModel, settings: Settings, **kwargs: Any) -> tuple[Runnable[Any, Any], Runnable[Any, Any]]:
    return (
        cost_guarded(llm.with_structured_output(ReviewAnalysis, **kwargs), ReviewAnalysis, settings),
        cost_guarded(llm.with_structured_output(WeeklyInsights, **kwargs), WeeklyInsights, settings),
    )


def _structured_factory(llm: BaseChatModel, settings: Settings, **kwargs: Any
                        ) -> Callable[[type[BaseModel]], Runnable[Any, Any]]:
    def make(schema: type[BaseModel]) -> Runnable[Any, Any]:
        return cost_guarded(llm.with_structured_output(schema, **kwargs), schema, settings)
    return make


def _temperature(settings: Settings) -> dict[str, Any]:
    return {"temperature": float(settings.ai_temperature)} if settings.ai_temperature.strip() else {}


def openai_provider(settings: Settings) -> Provider:
    problems = live_gate_problems(settings)
    if problems:
        raise LiveAIDisabled("; ".join(problems))
    from langchain_openai import ChatOpenAI  # imported lazily: never loaded in demo mode

    assert settings.openai_api_key is not None
    llm = ChatOpenAI(
        model=settings.openai_model,
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url.strip() or None,
        max_retries=0,  # Unar owns retries, so the cost ceiling sees every attempt
        timeout=settings.ai_timeout_seconds,
        max_completion_tokens=settings.ai_max_output_tokens,
        **_temperature(settings),
    )
    # Function calling (not strict json_schema): the Pydantic length/enum constraints are enforced by Unar's
    # own validation and guardrails, and strict mode rejects some of them.
    review, insights = _structured(llm, settings, method="function_calling")
    return Provider("openai:" + settings.openai_model, "live", review, insights,
                    _structured_factory(llm, settings, method="function_calling"))


def gemini_provider(settings: Settings) -> Provider:  # pragma: no cover - requires approved credentials
    problems = live_gate_problems(settings)
    if problems:
        raise LiveAIDisabled("; ".join(problems))
    from langchain_google_genai import ChatGoogleGenerativeAI  # imported lazily: never loaded in demo mode

    assert settings.google_api_key is not None
    llm = ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.google_api_key.get_secret_value(),
        max_retries=0,
        timeout=settings.ai_timeout_seconds,
        max_output_tokens=settings.ai_max_output_tokens,
        **_temperature(settings),
    )
    review, insights = _structured(llm, settings)
    return Provider("gemini:" + settings.gemini_model, "live", review, insights, _structured_factory(llm, settings))


def get_provider(settings: Settings | None = None) -> Provider:
    settings = settings or get_settings()
    if settings.ai_provider == "fixture":
        return fixture_provider()
    if settings.ai_provider == "openai":
        return openai_provider(settings)
    if settings.ai_provider == "gemini":
        return gemini_provider(settings)
    raise LiveAIDisabled(f"Unknown UNAR_AI_PROVIDER {settings.ai_provider!r}")
