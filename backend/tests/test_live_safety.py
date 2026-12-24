"""Live-AI failure and cost safety, entirely offline: every provider here is a local stand-in or points at a closed
port, and the evaluation dry run is checked to construct no client and open no connection."""

import csv
import json
import socket
import sys
from pathlib import Path

import pytest
from langchain_core.runnables import RunnableLambda

from app.ai.classify import classify_batch, prompt_inputs
from app.ai.guards import check_reply
from app.ai.prompts import classify_prompt
from app.ai.providers import (
    CostBudget,
    CostCeilingExceeded,
    LiveAIDisabled,
    Provider,
    cost_guarded,
    get_provider,
    live_gate_problems,
)
from app.ai.schemas import ReviewAnalysis, ReviewInput
from app.config import Settings

ROOT = Path(__file__).resolve().parents[2]
OFFLINE = {"UNAR_OPENAI_BASE_URL": "http://127.0.0.1:9/v1", "OPENAI_API_KEY": "sk-test-not-a-real-key"}
APPROVED = {**OFFLINE, "UNAR_AI_PROVIDER": "openai", "UNAR_LIVE_AI_ENABLED": True, "UNAR_OPENAI_MODEL": "test-model",
            "UNAR_AI_INPUT_USD_PER_MTOK": 1.0, "UNAR_AI_OUTPUT_USD_PER_MTOK": 4.0, "UNAR_AI_MAX_COST_USD": 0.05,
            "UNAR_AI_MAX_RUN_COST_USD": 1.0, "UNAR_AI_BACKOFF_SECONDS": 0, "UNAR_AI_TIMEOUT_SECONDS": 2}
GOOD = {"sentiment": "negative", "category": "delivery", "urgency": "medium", "language": "English",
        "summary": "Customer reported a late delivery.",
        "suggested_reply": "We are sorry about the delay. Please share your order details so our team can look "
                           "into it."}


def item(text: str, rid: str = "R1") -> ReviewInput:
    return ReviewInput(review_id=rid, platform="Zomato", rating=2, review_text=text)


def live(fn, settings: Settings | None = None, budget: CostBudget | None = None) -> Provider:
    """A live-mode provider whose model is `fn`, behind the real cost guard."""
    settings = settings or Settings(**APPROVED)
    model = cost_guarded(RunnableLambda(fn), ReviewAnalysis, settings, budget)
    return Provider("openai:test-model", "live", model, model)


class Status(Exception):
    def __init__(self, status_code: int, text: str):
        super().__init__(text)
        self.status_code = status_code


# --- configuration -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("change, needle", [
    ({"OPENAI_API_KEY": ""}, "OPENAI_API_KEY"),
    ({"UNAR_OPENAI_MODEL": ""}, "UNAR_OPENAI_MODEL"),
    ({"UNAR_AI_INPUT_USD_PER_MTOK": 0}, "USD_PER_MTOK"),
    ({"UNAR_AI_MAX_RUN_COST_USD": 0}, "UNAR_AI_MAX_RUN_COST_USD"),
    ({"UNAR_LIVE_AI_ENABLED": False}, "UNAR_LIVE_AI_ENABLED"),
])
def test_missing_configuration_blocks_live_ai(change, needle):
    settings = Settings(**{**APPROVED, **change})
    assert any(needle in p for p in live_gate_problems(settings))
    with pytest.raises(LiveAIDisabled):
        get_provider(settings)


def test_invalid_provider_name_is_refused():
    with pytest.raises(LiveAIDisabled):
        get_provider(Settings(**{**APPROVED, "UNAR_AI_PROVIDER": "anthropic-typo"}))


def test_unknown_pricing_refuses_the_request_before_sending():
    sent = []
    settings = Settings(**{**APPROVED, "UNAR_AI_INPUT_USD_PER_MTOK": 0, "UNAR_AI_OUTPUT_USD_PER_MTOK": 0})
    model = cost_guarded(RunnableLambda(lambda p: sent.append(p) or GOOD), ReviewAnalysis, settings)
    with pytest.raises(CostCeilingExceeded, match="prices are not configured"):
        model.invoke("prompt")
    assert sent == []


# --- provider failures never fall back to the fixture -------------------------------------------------------------

def _raise(exc: Exception):
    def fn(_prompt):
        raise exc
    return fn


@pytest.mark.parametrize("fn, code", [
    (_raise(Status(401, "invalid api key")), "provider_error"),
    (_raise(Status(429, "rate limit reached")), "rate_limited"),
    (_raise(Status(503, "service unavailable")), "provider_error"),
    (_raise(TimeoutError("read timed out")), "timeout"),
    (lambda _p: {"sentiment": "furious"}, "malformed_output"),
    (lambda _p: {**GOOD, "summary": "Late delivery. Cold food too."}, "guardrail"),
])
def test_provider_failures_are_reported_and_never_replaced_by_fixture_output(fn, code):
    outcome = classify_batch([item("Delivery was late.")], live(fn), Settings(**APPROVED))[0]
    assert outcome.value is None and outcome.error == code, outcome
    assert outcome.attempts == 3  # one attempt plus UNAR_AI_MAX_RETRIES retries, then it gives up


def test_a_slow_provider_times_out_per_attempt():
    import time

    outcome = classify_batch([item("Delivery was late.")],
                             live(lambda _p: time.sleep(3) or GOOD),
                             Settings(**{**APPROVED, "UNAR_AI_TIMEOUT_SECONDS": 0.2, "UNAR_AI_MAX_RETRIES": 0}))[0]
    assert outcome.value is None and outcome.error == "timeout"


def test_partial_failure_keeps_successful_rows_and_order():
    def fn(prompt):
        if "zqx-fail-marker" in prompt.to_string():
            raise Status(500, "server error")
        return GOOD

    items = [item("Delivery was late.", "A"), item("zqx-fail-marker text", "B"), item("Delivery was late again.", "C")]
    outcomes = classify_batch(items, live(fn), Settings(**APPROVED))
    assert [o.ok for o in outcomes] == [True, False, True]
    assert outcomes[1].error == "provider_error"


def test_retry_exhaustion_then_success_on_a_later_attempt():
    calls = []

    def fn(_prompt):
        calls.append(1)
        if len(calls) < 3:
            raise Status(429, "rate limit")
        return GOOD

    outcome = classify_batch([item("Delivery was late.")], live(fn), Settings(**APPROVED))[0]
    assert outcome.ok and outcome.attempts == 3 and len(calls) == 3


def test_processing_returns_no_provider_rather_than_the_fixture_when_live_is_unavailable(monkeypatch):
    from app.services import processing

    class LiveJob:
        provider = "openai:test-model"

    monkeypatch.setattr(processing, "get_provider", lambda *a, **k: (_ for _ in ()).throw(LiveAIDisabled("off")))
    assert processing.provider_for(LiveJob()) is None  # rows wait; they are never labelled by the fixture


# --- whole-run cost ceiling ---------------------------------------------------------------------------------------

def test_run_budget_counts_every_retry_and_refuses_before_sending():
    settings = Settings(**APPROVED)
    prompt = classify_prompt.invoke(prompt_inputs(item("Delivery was late.")))
    from app.ai.providers import worst_case_cost_usd

    one = worst_case_cost_usd(prompt.to_string(), ReviewAnalysis, settings)
    budget = CostBudget(one * 4.5)  # room for four attempts, not five
    sent = []

    def fn(_prompt):
        sent.append(1)
        raise Status(429, "rate limit")

    outcomes = classify_batch([item("Delivery was late.", "A"), item("Delivery was late.", "B")],
                              live(fn, settings, budget), settings.model_copy(update={"ai_max_concurrency": 1}))
    assert len(sent) == 4 and budget.attempts == 4 and budget.refused >= 1
    assert budget.reserved_usd <= budget.limit_usd
    assert outcomes[1].error == "cost_ceiling"


def test_concurrent_reservations_never_overshoot_the_budget():
    import threading

    budget = CostBudget(1.0)
    refused = []

    def worker():
        for _ in range(50):
            try:
                budget.reserve(0.01)
            except CostCeilingExceeded:
                refused.append(1)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert budget.attempts == 100 and len(refused) == 300 and budget.reserved_usd <= 1.0 + 1e-9


def test_reports_and_replies_share_the_run_budget_with_classification():
    settings = Settings(**APPROVED)
    budget = CostBudget(1e-9)  # nothing fits
    provider = get_provider(settings, budget=budget)
    from app.ai.providers import model_for
    from app.ai.schemas import ReplyDraftOutput, WeeklyInsights

    for runnable in (provider.review_model, provider.insights_model, model_for(provider, ReplyDraftOutput),
                     model_for(provider, WeeklyInsights)):
        with pytest.raises(CostCeilingExceeded, match="run budget"):
            runnable.invoke("a short prompt")  # refused by the guard; the closed port is never contacted
    assert budget.attempts == 0 and budget.refused == 4


def test_live_analysis_over_the_run_ceiling_is_refused_before_the_job_exists(monkeypatch):
    from app.errors import ApiError
    from app.services import analyses

    monkeypatch.setattr(analyses, "get_settings", lambda: Settings(**{**APPROVED, "UNAR_AI_MAX_RUN_COST_USD": 0.01}))
    with pytest.raises(ApiError) as err:
        analyses.check_run_cost([("Google", 2, "Delivery was late. " * 50)] * 20)
    assert err.value.code == "cost_ceiling" and "Nothing was sent" in err.value.message
    monkeypatch.setattr(analyses, "get_settings", lambda: Settings(**APPROVED))
    analyses.check_run_cost([("Google", 2, "Delivery was late.")] * 20)  # well inside the default $1 ceiling


# --- replies never give medical advice ---------------------------------------------------------------------------

@pytest.mark.parametrize("reply", [
    "We are so sorry. Please take an antihistamine and share your order details with our team.",
    "Sorry to hear this. Try taking a tablet for the itching and contact our support team.",
])
def test_reply_with_medical_advice_is_rejected(reply):
    from app.ai.guards import GuardrailViolation

    with pytest.raises(GuardrailViolation):
        check_reply(reply, "English")


# --- the evaluation runner: dataset selection and an isolated dry run --------------------------------------------

@pytest.fixture()
def ai_eval(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT / "tests" / "product"))
    sys.modules.pop("ai_eval", None)
    import ai_eval as module

    monkeypatch.setattr(module, "OUT_DIR", tmp_path)
    return module


def test_dataset_selection(ai_eval):
    assert ai_eval.selected_dataset(["x", "--dataset", "smoke"]) == "smoke"
    assert ai_eval.selected_dataset(["x", "--dataset=challenge"]) == "challenge"
    assert ai_eval.selected_dataset(["x"]) is None
    with pytest.raises(SystemExit):
        ai_eval.selected_dataset(["x", "--dataset", "everything"])
    smoke = ai_eval.cases_for("smoke")
    assert len(smoke) == 30 and {lang: sum(c.language == lang for c in smoke)
                                 for lang in ("English", "Tamil", "Tanglish")} == {"English": 10, "Tamil": 10,
                                                                                    "Tanglish": 10}
    assert len(ai_eval.cases_for("challenge")) == 60 and len(ai_eval.cases_for("benchmark")) == 304
    assert len(ai_eval.cases_for("all")) == 304 + 60 + 40 + len(ai_eval.cases_for("targeted")) + 30


def test_live_run_must_name_a_dataset(ai_eval, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["ai_eval.py", "--live"])
    with pytest.raises(SystemExit, match="must name its dataset"):
        ai_eval.main()


def test_dry_run_sends_nothing_and_plans_the_selected_dataset(ai_eval, monkeypatch, tmp_path):
    # The synthetic test prices ($1/M input) are several times the real ones, so the run ceiling here is set
    # above the plan's synthetic worst case; the real smoke plan is checked by `--live --dry-run`.
    settings = Settings(**{**APPROVED, "UNAR_AI_MAX_RUN_COST_USD": 1.5})
    monkeypatch.setattr(ai_eval, "get_settings", lambda: settings)

    def forbidden(*_a, **_k):
        raise AssertionError("the dry run must not build a provider or open a connection")

    monkeypatch.setattr(ai_eval, "get_provider", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    assert ai_eval.live_dry_run("smoke") == 0
    plan = json.loads((tmp_path / "ai-evaluation-live-dry-run.json").read_text(encoding="utf-8"))
    p = plan["plan"]
    assert p["dataset"] == "smoke" and p["reviews"] == 30 and p["max_requests"] == 90 and p["ready"]
    assert p["provider"] == "openai" and p["model"] == "test-model" and 0 < p["worst_case_usd"] <= 1.5
    assert plan["workflow"]["reply_requests"] == 9
    text = (tmp_path / "ai-evaluation-live-dry-run.md").read_text(encoding="utf-8")
    assert "sk-test" not in text and "sk-test" not in json.dumps(plan)  # the key is never written


@pytest.mark.parametrize("change, problem", [
    ({"UNAR_AI_INPUT_USD_PER_MTOK": 0, "UNAR_AI_OUTPUT_USD_PER_MTOK": 0}, "USD_PER_MTOK"),
    ({"UNAR_AI_MAX_RUN_COST_USD": 0.001}, "exceeds UNAR_AI_MAX_RUN_COST_USD"),
    ({"UNAR_AI_MAX_COST_USD": 0.000001}, "exceed UNAR_AI_MAX_COST_USD"),
    ({"OPENAI_API_KEY": ""}, "OPENAI_API_KEY"),
])
def test_dry_run_blocks_when_a_limit_or_setting_would_refuse(ai_eval, monkeypatch, change, problem):
    monkeypatch.setattr(ai_eval, "get_settings", lambda: Settings(**{**APPROVED, **change}))
    assert ai_eval.live_dry_run("smoke") == 2
    plan = ai_eval.live_plan(ai_eval.cases_for("smoke"), "smoke", Settings(**{**APPROVED, **change}))
    assert not plan["ready"] and any(problem in p for p in plan["problems"]), plan["problems"]


def test_paid_run_is_refused_before_any_request_when_the_plan_is_not_ready(ai_eval, monkeypatch):
    monkeypatch.setattr(ai_eval, "get_settings", lambda: Settings(**{**APPROVED, "UNAR_AI_MAX_RUN_COST_USD": 0.001}))
    monkeypatch.setattr(ai_eval, "get_provider", lambda *a, **k: pytest.fail("provider must not be built"))
    with pytest.raises(SystemExit, match="refused before any request"):
        ai_eval.run_pipeline(ai_eval.cases_for("smoke"), True, "smoke")


def test_smoke_csv_matches_the_smoke_dataset():
    rows = [json.loads(line) for line in (ROOT / "tests/product/eval/unar-live-smoke-v1.jsonl")
            .read_text(encoding="utf-8").splitlines() if line.strip()]
    with (ROOT / "samples/unar-live-smoke-30.csv").open(encoding="utf-8-sig", newline="") as fh:
        csv_rows = list(csv.DictReader(fh))
    assert [(r["review_id"], r["review_text"], int(r["rating"])) for r in csv_rows] == \
        [(r["case_id"], r["review_text"], r["rating"]) for r in rows]
    assert all(r["annotation_status"] == "provisional_unreviewed" for r in rows)


def test_prompts_and_reply_guardrail_agree_on_refund_wording():
    """PR #8 policy, stated the same way to the model and enforced by the guardrail: a refund may be acknowledged
    only when the customer confirms it arrived; a pending refund is "the payment"; nothing is promised."""
    from app.ai import prompts
    from app.ai.guards import GuardrailViolation, check_reply

    ack = "We are glad your refund arrived. Thank you for letting us know."
    assert check_reply(ack, "English", "Refund received, thanks.") == ack
    for review in ("Refund still not received.", None):
        with pytest.raises(GuardrailViolation):
            check_reply(ack, "English", review)
    for text in (prompts.CLASSIFY_SYSTEM, prompts.REPLY_SYSTEM):
        flat = " ".join(text.lower().split())
        assert "acknowledge only what the customer explicitly confirms" in flat
        assert '"the payment"' in flat and "never promise a refund" in flat


def test_an_unsafe_suggested_reply_is_replaced_and_the_valid_analysis_is_kept():
    from app.ai.classify import SAFE_REPLY, guard_review
    from app.ai.guards import GuardrailViolation, check_review_analysis
    from app.ai.schemas import ReviewAnalysis

    base = {"sentiment": "positive", "category": "price", "urgency": "low", "language": "English",
            "summary": "Customer confirmed that their refund was received."}
    unsafe = ReviewAnalysis(**base, suggested_reply="We're glad to hear that your refund has been processed.")
    with pytest.raises(GuardrailViolation):  # the guardrail itself is unchanged
        check_review_analysis(unsafe)
    kept = guard_review(unsafe)
    assert kept.suggested_reply == SAFE_REPLY and kept.summary == base["summary"] and kept.urgency == "low"
    assert check_review_analysis(kept) == kept  # the fallback passes every reply rule
    # Any other violation still rejects the whole result.
    with pytest.raises(GuardrailViolation):
        guard_review(ReviewAnalysis(**{**base, "summary": "Refund came. Thanks."}, suggested_reply=SAFE_REPLY))


def test_a_live_classification_with_an_unsafe_reply_is_valid_with_the_safe_reply():
    from app.ai.classify import SAFE_REPLY, classify_batch
    from app.ai.providers import Provider

    out = {"sentiment": "positive", "category": "price", "urgency": "low", "language": "English",
           "summary": "Customer confirmed that their refund was received.",
           "suggested_reply": "Your refund has been processed."}
    provider = Provider(name="scripted", mode="live", review_model=RunnableLambda(lambda _: out),
                        insights_model=RunnableLambda(lambda _: None))
    [result] = classify_batch([ReviewInput(review_id="R1", platform="Google", rating=4,
                                           review_text="My refund arrived today. Thanks.")], provider)
    assert result.ok and result.attempts == 1 and result.value.suggested_reply == SAFE_REPLY
