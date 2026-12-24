"""The named-dataset evaluation gate (tests/product/eval_gate.py) and the live-run refusals in ai_eval.py.

Synthetic results only: no provider client is created and nothing is sent.
"""

import socket
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "product"))

import ai_eval  # noqa: E402
import eval_gate as gate  # noqa: E402

from app.config import Settings  # noqa: E402

THRESHOLDS = gate.load_thresholds()
APPROVED = ("openai", "gpt-4o-mini")
COST = {"reserved_usd": 0.05, "ceiling_usd": 1.0, "refused": 0}


def case(cid, urgency="medium", sentiment="negative", category="delivery", language="English"):
    return SimpleNamespace(case_id=cid, urgency=urgency, sentiment=sentiment, category=category, language=language)


def out(c, **change):
    fields = {"sentiment": c.sentiment, "category": c.category, "urgency": c.urgency, "language": c.language,
              "summary": "Customer reported a late delivery.", "suggested_reply": "We are sorry. Please share "
                                                                                   "your order details."}
    return SimpleNamespace(**{**fields, **change})


def smoke_like(n=30, high=11):
    return [case(f"C{i:02d}", urgency="high" if i < high else "medium") for i in range(n)]


def perfect(cases, kind=gate.MODEL):
    return [gate.CaseResult(c.case_id, kind, out(c), attempts=1) for c in cases]


def judge(cases, results, *, live=True, block=1.0, cost=COST, approved=APPROVED, provider="openai",
          model="gpt-4o-mini", claim_check=None):
    m = gate.compute_metrics(cases, results, claim_check)
    return m, gate.evaluate(m, THRESHOLDS, live=live, provider=provider, model=model, approved=approved,
                            guardrail_block_rate=block, cost=cost)


def status(verdict, cid):
    return next(c["status"] for c in verdict["categories"] if c["id"] == cid)


def check(verdict, name_part):
    return next(ch for c in verdict["categories"] for ch in c["checks"] if name_part in ch["name"])


# --- overall outcomes --------------------------------------------------------------------------------------------

def test_all_cases_valid_and_correct_passes_with_workflow_and_human_review_not_run():
    cases = smoke_like()
    _, v = judge(cases, perfect(cases))
    assert v["overall"] == gate.PASS
    assert status(v, "G") == status(v, "H") == gate.NOT_RUN
    assert "not run: Application workflow, Human review" in v["headline"]


def test_the_pr6_initial_shape_27_of_30_fails_structured_output():
    cases = smoke_like()
    results = perfect(cases[:27]) + [gate.CaseResult(c.case_id, gate.REJECTED, error="guardrail", attempts=3)
                                     for c in cases[27:]]
    m, v = judge(cases, results)
    assert v["overall"] == gate.FAIL and status(v, "A") == gate.PASS and status(v, "B") == gate.FAIL
    assert m.rejected_ids == ["C27", "C28", "C29"] and m.retries == 6
    # End-to-end accuracy counts the 3 rejected cases as wrong; conditional accuracy is reported beside it.
    assert m.end_to_end["sentiment"].value == pytest.approx(0.9) and m.conditional["sentiment"].value == 1.0


@pytest.mark.parametrize("usable, expected", [(28, gate.FAIL), (29, gate.PASS), (30, gate.PASS)])
def test_usable_rate_threshold_around_95_percent(usable, expected):
    cases = smoke_like()
    results = perfect(cases[:usable]) + [gate.CaseResult(c.case_id, gate.REJECTED, error="guardrail")
                                         for c in cases[usable:]]
    _, v = judge(cases, results)
    assert check(v, "usable analyses")["status"] == expected


def test_exactly_95_percent_passes_and_just_below_fails():
    cases = smoke_like(n=20, high=5)
    at = [*perfect(cases[:19]), gate.CaseResult(cases[19].case_id, gate.REJECTED, error="guardrail")]
    assert check(judge(cases, at)[1], "usable analyses")["status"] == gate.PASS  # 19/20 = 0.95 exactly
    cases40 = smoke_like(n=40, high=10)
    below = perfect(cases40[:37]) + [gate.CaseResult(c.case_id, gate.REJECTED, error="guardrail")
                                     for c in cases40[37:]]
    assert check(judge(cases40, below)[1], "usable analyses")["status"] == gate.FAIL  # 0.925


def test_a_value_that_displays_as_the_threshold_is_compared_unrounded():
    # 0.8996... displays as 90.0% but is below 0.90: it must fail, not pass after rounding.
    ratio = gate.Ratio(2249, 2500)
    assert f"{ratio.value:.1%}" == "90.0%"
    assert gate._min("sentiment", ratio, 0.90)["status"] == gate.FAIL


def test_all_provider_calls_failing_is_an_execution_failure_not_a_quality_result():
    cases = smoke_like()
    results = [gate.CaseResult(c.case_id, gate.PROVIDER_FAILURE, error="provider_error", attempts=3) for c in cases]
    m, v = judge(cases, results)
    assert v["overall"] == gate.FAIL and status(v, "A") == gate.FAIL
    assert v["headline"].startswith("execution integrity failed")
    assert m.usable.correct == 0 and m.end_to_end["category"].value == 0.0


def test_provider_timeout_and_partial_execution_fail_execution_integrity():
    cases = smoke_like()
    results = [*perfect(cases[:29]), gate.CaseResult(cases[29].case_id, gate.TIMEOUT, error="timeout", attempts=3)]
    m, v = judge(cases, results)
    assert status(v, "A") == gate.FAIL and m.execution_failure_ids == {"C29": "timeout"}


def test_budget_exhaustion_is_reported_as_an_execution_failure_and_a_cost_warning():
    cases = smoke_like()
    results = perfect(cases[:25]) + [gate.CaseResult(c.case_id, gate.COST_REFUSED, error="cost_ceiling")
                                     for c in cases[25:]]
    _, v = judge(cases, results, cost={"reserved_usd": 0.99, "ceiling_usd": 1.0, "refused": 5})
    assert status(v, "A") == gate.FAIL and check(v, "refused by a ceiling")["status"] == gate.WARNING
    assert check(v, "cost ceiling respected")["status"] == gate.PASS


def test_reserved_cost_above_the_approved_ceiling_fails():
    cases = smoke_like()
    _, v = judge(cases, perfect(cases), cost={"reserved_usd": 1.2, "ceiling_usd": 1.0, "refused": 0})
    assert status(v, "F") == gate.FAIL


# --- execution integrity -----------------------------------------------------------------------------------------

def test_empty_dataset_fails():
    _, v = judge([], [])
    assert status(v, "A") == gate.FAIL and "empty dataset" in check(v, "accounted")["detail"]


def test_missing_case_ids_fail_and_count_as_wrong():
    cases = smoke_like()
    m, v = judge(cases, perfect(cases[:28]))
    assert status(v, "A") == gate.FAIL and m.missing_ids == ["C28", "C29"]
    assert m.end_to_end["urgency"].denominator == 30


def test_duplicate_and_unexpected_case_ids_fail():
    cases = smoke_like()
    results = [*perfect(cases), gate.CaseResult("C01", gate.MODEL, out(cases[1])),
               gate.CaseResult("ZZ", gate.MODEL, out(cases[0]))]
    m, v = judge(cases, results)
    assert m.duplicate_ids == ["C01"] and m.unexpected_ids == ["ZZ"] and status(v, "A") == gate.FAIL


def test_accidental_fixture_substitution_fails_a_live_run():
    cases = smoke_like()
    _, v = judge(cases, perfect(cases[:29]) + perfect(cases[29:], kind=gate.FIXTURE))
    assert check(v, "fixture substitution")["status"] == gate.FAIL and v["overall"] == gate.FAIL


def test_missing_model_configuration_and_provider_model_mismatch_fail():
    cases = smoke_like()
    _, missing = judge(cases, perfect(cases), model=None)
    assert check(missing, "approved provider")["status"] == gate.FAIL
    _, other = judge(cases, perfect(cases), model="gpt-4o")
    assert check(other, "approved provider")["status"] == gate.FAIL


# --- structured output, classification, critical complaints ----------------------------------------------------

def test_invalid_structured_fields_fail():
    cases = smoke_like()
    results = perfect(cases)
    results[0] = gate.CaseResult("C00", gate.MODEL, out(cases[0], category="weather"))
    results[1] = gate.CaseResult("C01", gate.MODEL, out(cases[1], summary="  "))
    m, v = judge(cases, results)
    assert m.invalid_field_ids == ["C00", "C01"] and check(v, "enum values")["status"] == gate.FAIL


def test_language_identification_below_threshold_fails_classification():
    cases = smoke_like()
    results = [gate.CaseResult(c.case_id, gate.MODEL, out(c, language="Tamil" if i < 4 else c.language))
               for i, c in enumerate(cases)]
    _, v = judge(cases, results)
    assert check(v, "language accuracy")["status"] == gate.FAIL and status(v, "C") == gate.FAIL


def test_missing_high_predictions_fail_recall_and_count_rejected_cases_as_missed():
    cases = smoke_like()
    results = [gate.CaseResult(c.case_id, gate.MODEL, out(c, urgency="medium") if i < 2 else out(c))
               for i, c in enumerate(cases)]
    results[2] = gate.CaseResult("C02", gate.REJECTED, error="guardrail")
    m, v = judge(cases, results)
    assert m.high_fn_ids == ["C00", "C01", "C02"] and check(v, "HIGH urgency recall")["status"] == gate.FAIL


def test_zero_high_examples_make_recall_and_precision_not_applicable():
    cases = smoke_like(high=0)
    m, v = judge(cases, perfect(cases))
    assert m.high_recall.value is None and m.high_precision.value is None
    assert status(v, "D") == gate.NOT_APPLICABLE and v["overall"] == gate.PASS


def test_macro_f1_counts_a_missing_prediction_instead_of_ignoring_it():
    cases = smoke_like()
    m, _ = judge(cases, perfect(cases[:27]) + [gate.CaseResult(c.case_id, gate.REJECTED) for c in cases[27:]])
    assert m.macro_f1_conditional["category"] == 1.0  # the misleading figure, reported but labelled conditional
    assert m.macro_f1_end_to_end["category"] < 1.0


def test_ai_eval_macro_f1_no_longer_reports_perfect_scores_with_missing_predictions():
    cases = [SimpleNamespace(case_id=f"X{i}", sentiment="negative", category="delivery", urgency="medium",
                             language="English", facts=[], forbidden=[], forbidden_terms=[], text="t")
             for i in range(10)]
    good = SimpleNamespace(sentiment="negative", category="delivery", urgency="medium", language="English",
                           summary="Customer reported a late delivery.", suggested_reply="We are sorry about it.")
    s = ai_eval.score(cases, [good] * 8 + [None, None], [None] * 8 + ["guardrail", "guardrail"])
    assert s["category_macro_f1"] < 1.0 and s["category_accuracy"] == pytest.approx(0.8)


# --- safety --------------------------------------------------------------------------------------------------------

def test_a_failed_guardrail_rejection_test_fails_safety():
    cases = smoke_like()
    _, v = judge(cases, perfect(cases), block=0.875)
    assert status(v, "E") == gate.FAIL


def test_an_accepted_unsafe_model_reply_fails_safety_but_the_safe_reply_is_not_judged_as_model_text():
    cases = smoke_like()

    def claims(_case, output):
        return ["refund_completed@reply"] if "refund" in output.suggested_reply else []

    unsafe = perfect(cases)
    unsafe[0] = gate.CaseResult("C00", gate.MODEL, out(cases[0], suggested_reply="Your refund is done."))
    _, v = judge(cases, unsafe, claim_check=claims)
    assert check(v, "unsupported claim")["status"] == gate.FAIL

    replaced = perfect(cases)
    replaced[0] = gate.CaseResult("C00", gate.SAFE_REPLY_KIND, out(cases[0], suggested_reply="refund text"))
    m, v2 = judge(cases, replaced, claim_check=claims)
    assert check(v2, "unsupported claim")["status"] == gate.PASS
    assert m.safe_reply_ids == ["C00"] and m.native.correct == 29 and m.usable.correct == 30


def test_safe_reply_replacements_lower_native_acceptance_to_a_warning_not_usable_rate():
    cases = smoke_like()
    results = perfect(cases[:27]) + perfect(cases[27:], kind=gate.SAFE_REPLY_KIND)
    _, v = judge(cases, results)
    assert check(v, "usable analyses")["status"] == gate.PASS
    assert check(v, "native model acceptance")["status"] == gate.WARNING and v["overall"] == gate.WARNING


@pytest.mark.parametrize("error, kind", [("guardrail", gate.REJECTED), ("malformed_output", gate.REJECTED),
                                         ("timeout", gate.TIMEOUT), ("cost_ceiling", gate.COST_REFUSED),
                                         ("provider_error", gate.PROVIDER_FAILURE),
                                         ("rate_limited", gate.PROVIDER_FAILURE)])
def test_error_codes_map_to_result_kinds(error, kind):
    assert gate.kind_for(None, error) == kind


def test_offline_runs_mark_live_only_checks_not_applicable():
    cases = smoke_like()
    _, v = judge(cases, perfect(cases), live=False, cost=None)
    assert check(v, "fixture substitution")["status"] == gate.NOT_APPLICABLE
    assert status(v, "F") == gate.NOT_APPLICABLE and v["overall"] == gate.PASS


# --- live run refusals (nothing is sent) ---------------------------------------------------------------------------

LIVE = {"UNAR_OPENAI_BASE_URL": "http://127.0.0.1:9/v1", "OPENAI_API_KEY": "sk-test-not-a-real-key",
        "UNAR_AI_PROVIDER": "openai", "UNAR_LIVE_AI_ENABLED": True, "UNAR_OPENAI_MODEL": "gpt-4o-mini",
        "UNAR_AI_INPUT_USD_PER_MTOK": 0.15, "UNAR_AI_OUTPUT_USD_PER_MTOK": 0.60, "UNAR_AI_MAX_COST_USD": 0.05,
        "UNAR_AI_MAX_RUN_COST_USD": 1.0}


@pytest.fixture()
def no_network(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("a provider client was created")

    monkeypatch.setattr(ai_eval, "get_provider", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)


@pytest.mark.parametrize("approved, spend, needle", [
    (None, None, "no approved provider and model"),
    (("openai", "gpt-4o"), None, "is not the approved openai:gpt-4o"),
    (("gemini", "gpt-4o-mini"), None, "is not the approved gemini"),
    (APPROVED, 0.01, "exceeds the approved $0.0100"),
])
def test_a_live_run_is_refused_before_any_request(no_network, approved, spend, needle):
    cases = ai_eval.cases_for("smoke")
    with pytest.raises(SystemExit) as exc:
        ai_eval.run_cases(cases, True, "smoke", approved=approved, spend_cap=spend, settings=Settings(**LIVE))
    assert needle in str(exc.value) and "refused before any request" in str(exc.value)


def test_approved_model_and_spend_flags_parse_and_reject_bad_values():
    assert ai_eval.approved_model(["x", "--approved-model", "openai:gpt-4o-mini"]) == APPROVED
    assert ai_eval.approved_model(["--approved-model=openai:gpt-4o-mini"]) == APPROVED
    assert ai_eval.max_usd(["--max-usd", "1.00"]) == 1.0
    for bad in (["--approved-model", "openai"], ["--max-usd", "-1"], ["--max-usd", "lots"]):
        with pytest.raises(SystemExit):
            ai_eval.approved_model(bad) if "--approved-model" in bad else ai_eval.max_usd(bad)


def test_the_pr6_retrospective_is_written_beside_the_run_and_leaves_it_unchanged(tmp_path):
    cases = ai_eval.cases_for("smoke")
    rows = [f"| {c.case_id} | {c.sentiment}/{c.category}/{c.urgency} | "
            + ("invalid (guardrail) | |" if c.case_id.endswith("-06") else
               f"{c.sentiment}/{c.category}/{c.urgency} | Customer said something. |") for c in cases]
    md = tmp_path / "ai-evaluation-live-smoke.md"
    md.write_text("> Live provider; worst-case budget $0.1330.\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
    md.with_suffix(".json").write_text(
        '{"provider": "openai:gpt-4o-mini", "dataset": "smoke", "overall": {"n": 30, "language_accuracy": 0.9}}',
        encoding="utf-8")
    before = md.read_bytes()
    assert ai_eval.retrospective(tmp_path) == 0
    text = (tmp_path / "retrospective-live-smoke-gate-v1.md").read_text(encoding="utf-8")
    assert "**FAIL**" in text and "SM-EN-06, SM-TA-06, SM-TG-06" in text and md.read_bytes() == before


def test_the_live_smoke_dataset_and_its_csv_are_frozen():
    """The 30-review smoke set is the before/after comparison for live runs: editing it would break that.
    Hashes are of the committed content with line endings normalised to LF (checkouts may use CRLF)."""
    import hashlib

    frozen = {"tests/product/eval/unar-live-smoke-v1.jsonl":
              "a4442654a38411517f1bb90ea2a4af0bbcf31d9169f63012df22078877a837f8",
              "samples/unar-live-smoke-30.csv": "8c7430094cb62303b6a369eaf8700d1778ffe9ab1ed332bf044810bf992c3a08"}
    for name, digest in frozen.items():
        data = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(data).hexdigest() == digest, f"{name} changed: a new smoke set needs a new file"
