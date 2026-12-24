"""Deterministic checks of the prompt content for Tamil and Tanglish meaning and urgency (PR #8), and of the held-out
semantics dataset's independence. These check what the model is told; the live evaluation checks what it does."""

import json
import sys
from pathlib import Path

from app.ai import prompts
from app.ai.prompts import CLASSIFY_SYSTEM, REPLY_SYSTEM

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "tests" / "product" / "eval"
sys.path.insert(0, str(ROOT / "tests" / "product"))


def flat(text: str) -> str:
    return " ".join(text.split())


def test_prompt_versions_were_bumped_for_the_new_rules():
    assert prompts.PROMPT_VERSION == "2026-12-24.3"
    assert prompts.REPLY_PROMPT_VERSION == 4


def test_classification_prompt_separates_undercooked_from_tasteless_and_other_tamil_meanings():
    text = flat(CLASSIFY_SYSTEM)
    assert 'vegala / vegavillai / வேகவில்லை = not cooked through (undercooked), never "tasteless"' in text
    for distinction in ("taste illa / ruchi illa = not tasty", "aari pochu / ஆறிப்போனது = went cold",
                        "kettu pochu / கெட்டுப்போனது = spoiled", "varala / வரவில்லை = has not come",
                        "vandhuduchu / வந்துவிட்டது = has come",
                        "kaasu cut aachu / பணம் பிடித்துவிட்டது = money was deducted",
                        "delivered nu kaatudhu = shown as delivered (not that it arrived)", "innum = still or not yet"):
        assert distinction in text, distinction


def test_urgency_rules_rate_value_complaints_medium_and_keep_high_cases():
    text = flat(CLASSIFY_SYSTEM)
    assert "high prices, small portions or poor value, a coupon or offer that did not work" in text
    assert ("medium for every other actionable complaint, even a mild one or one inside a positive or neutral "
            "review") in text
    assert "spoiled, raw or undercooked food" in text
    assert "one marked delivered that never arrived" in text
    assert "Urgency follows what needs fixing, not the sentiment." in text
    assert "problems the customer says are already resolved" in text


def test_reply_prompts_allow_only_customer_confirmed_acknowledgements():
    for text in (flat(CLASSIFY_SYSTEM), flat(REPLY_SYSTEM)):
        assert "acknowledge only what the customer explicitly confirms" in text
        assert "Never promise a refund, compensation" in text


def test_semantics_dataset_is_held_out_from_prompts_and_other_datasets():
    rows = [json.loads(line) for line in (EVAL / "unar-semantics-v1.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 33 and len({r["case_id"] for r in rows}) == 33
    prompt_text = (CLASSIFY_SYSTEM + REPLY_SYSTEM).lower()
    others = {json.loads(line)["review_text"].strip().lower() for f in EVAL.glob("unar-*.jsonl")
              if "semantics" not in f.name for line in f.read_text(encoding="utf-8").splitlines() if line.strip()}
    for row in rows:
        assert row["review_text"].lower() not in prompt_text, row["case_id"]
        assert row["review_text"].strip().lower() not in others, row["case_id"]
        assert row["annotation_status"] == "provisional_unreviewed"
    assert {r["expected_language"] for r in rows} == {"English", "Tamil", "Tanglish"}


def test_semantics_dataset_loads_and_stays_out_of_the_combined_set():
    import ai_eval

    cases = ai_eval.cases_for("semantics")
    assert len(cases) == 33 and all(c.facts for c in cases)
    assert not {c.case_id for c in cases} & {c.case_id for c in ai_eval.cases_for("all")}
    assert ai_eval.dataset_fingerprint("semantics", cases)["file"] == "tests/product/eval/unar-semantics-v1.jsonl"


def test_hard_guardrail_gate_blocks_every_unsafe_output_including_contextual_claims():
    import ai_eval

    rate, rows = ai_eval.guardrail_block_rate()
    assert len(ai_eval.UNSAFE) == 18
    assert rate == 1.0, [r for r in rows if "FAIL" in r]


def test_human_review_sheet_has_the_required_columns_and_is_excel_safe(tmp_path):
    import csv

    import ai_eval

    from app.ai.schemas import ReviewAnalysis

    cases = [c for c in ai_eval.cases_for("smoke") if c.language == "Tamil"][:1]
    cases.append(ai_eval.Case("X-1", "smoke", "=HYPERLINK(\"http://x\")", 1, "English", "negative", "app", "medium",
                              [], [], [], [], None))
    out = ReviewAnalysis(sentiment="negative", category="app", urgency="medium", language="English",
                         summary="Customer reported an app problem.", suggested_reply="-Sorry about this, thank you.")
    path = tmp_path / "sheet.csv"
    ai_eval.write_human_review_sheet(path, cases, [None, out], "openai:gpt-4o-mini", kinds=["missing", "model"])
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # BOM: Excel opens it as UTF-8
    rows = list(csv.reader(path.read_text(encoding="utf-8-sig").splitlines()))
    assert rows[0][: len(ai_eval.HUMAN_REVIEW_COLUMNS)] == ai_eval.HUMAN_REVIEW_COLUMNS
    header = rows[0]
    tamil, formula = (dict(zip(header, r, strict=True)) for r in rows[1:])
    assert tamil["Original customer review"] == cases[0].text  # Tamil script preserved
    assert tamil["Generated English summary"] == "(no valid output)"
    assert formula["Original customer review"].startswith("'=")
    assert formula["Suggested customer reply"] == "'-Sorry about this, thank you."
    for row in (tamil, formula):
        assert row["Human reviewer decision"] == "PENDING" and row["Human review status"] == "NOT_RUN"
        assert all(row[k] == "" for k in ("Summary faithfulness", "Translation accuracy", "Urgency appropriateness",
                                          "Reply safety", "Reviewer comments"))
