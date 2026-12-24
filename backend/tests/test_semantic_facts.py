"""PR #9: what a review states about contamination, food state and refunds (`app.ai.facts`), the summaries that
contradict it, the HIGH-urgency signals built on it, and the evaluation checks and review sheet that report it."""

import csv
import hashlib
import json
import logging
import sys
from pathlib import Path

import pytest
from langchain_core.runnables import RunnableLambda

from app.ai.classify import classify_batch, guard_review
from app.ai.facts import current_object_reported, food_state, review_status, summary_contradictions
from app.ai.fixture import urgent_signal
from app.ai.guards import GuardrailViolation
from app.ai.prompts import CLASSIFY_SYSTEM
from app.ai.providers import Provider
from app.ai.schemas import ReviewAnalysis, ReviewInput
from app.ai.signals import high_signal
from app.config import Settings

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "product"))

FAST = Settings(UNAR_AI_BACKOFF_SECONDS=0, UNAR_AI_TIMEOUT_SECONDS=2)
REPLY = "Thank you for your feedback. Please share your order details so our team can look into this."


def analysis(summary: str, **fields) -> ReviewAnalysis:
    return ReviewAnalysis.model_validate({"sentiment": "negative", "category": "food_quality", "urgency": "high",
                                          "language": "Tanglish", "summary": summary, "suggested_reply": REPLY,
                                          **fields})


# ---- Phase 2: the mandatory negation examples, in Tamil script, Tanglish and English ---------------------------

@pytest.mark.parametrize(("review", "expected"), [
    ("உணவில் பிளாஸ்டிக் இல்லை.", {"plastic": {"denied"}}),                                       # 1
    ("உணவில் பிளாஸ்டிக் இருந்தது.", {"plastic": {"affirmed"}}),                                   # 2
    ("உணவில் முடி இல்லை.", {"hair": {"denied"}}),                                                # 3
    ("சாப்பாட்டில் கல் இருந்தது.", {"stone": {"affirmed"}}),                                       # 4
    ("உணவில் பூச்சி எதுவும் இல்லை.", {"insect": {"denied"}}),                                     # 5
    ("பிளாஸ்டிக் இல்லை, ஆனால் சாதம் சரியாக வேகவில்லை.", {"plastic": {"denied"}}),                 # 6
    ("பிளாஸ்டிக் இல்லை, ஆனால் கண்ணாடித் துண்டு இருந்தது.", {"plastic": {"denied"}, "glass": {"affirmed"}}),  # 7
    ("Food la plastic illa but hair irundhuchu.", {"plastic": {"denied"}, "hair": {"affirmed"}}),   # 8
    ("Plastic irukumo nu bayandhen, aana illa.", {"plastic": {"uncertain", "denied"}}),           # 9
    ("உணவில் பிளாஸ்டிக் இல்லை என்று சொல்ல முடியாது.", {"plastic": {"uncertain"}}),                # 10: not a denial
    ("There was no plastic in my order, but my friend's order had plastic.", {"plastic": {"denied", "other"}}),  # 11
    ("Last time plastic irundhuchu, indha time illa.", {"plastic": {"past", "denied"}}),           # 12
    ("Food la plastic illa, aana rice konjam vegala.", {"plastic": {"denied"}}),                  # SM-TG-07
    ("Metal piece irundhuchu, aana kal illa.", {"metal": {"affirmed"}, "stone": {"denied"}}),
    ("Sambar la poochi irundhuchu.", {"insect": {"affirmed"}}),
    ("I didn't find any glass, just a long hair in the curry.", {"glass": {"denied"}, "hair": {"affirmed"}}),
])
def test_each_object_takes_the_status_of_its_own_clause(review, expected):
    assert review_status(review) == expected


@pytest.mark.parametrize("review", [
    "இதை முடிக்க முடியாது, சாப்பாடு சூப்பர்.",        # முடி inside முடிக்க / முடியாது (cannot) is not hair
    "கல்யாண சாப்பாடு அருமையாக இருந்தது.",            # கல் inside கல்யாண (wedding) is not a stone
    "Kal dosa semma, chutney super.",                # kal dosa is a dish
    "Sapida mudiyala, romba kaaram.",                # mudiyala (could not) is not hair
])
def test_words_that_only_contain_an_object_word_are_not_objects(review):
    assert review_status(review) == {}


def test_worry_words_do_not_hide_a_reported_object():
    assert review_status("I was worried, I found a hair in the rice.") == {"hair": {"affirmed"}}
    assert review_status("I was afraid of finding hair in it.") == {"hair": {"uncertain"}}


@pytest.mark.parametrize(("review", "summary"), [
    ("உணவில் பிளாஸ்டிக் இல்லை.", "Customer reported finding plastic in the food."),
    ("Food la plastic illa, aana rice konjam vegala.",
     "Customer reported finding plastic in the food but the rice was undercooked."),  # the live PR #8 summary
    ("Plastic irukumo nu bayandhen, aana illa.", "Customer found plastic in the food."),
    ("Last time plastic irundhuchu, indha time illa.", "Customer reported plastic in the food."),
    ("பிளாஸ்டிக் இல்லை, ஆனால் கண்ணாடித் துண்டு இருந்தது.", "Customer found plastic and glass in the food."),
    ("Food la plastic illa but hair irundhuchu.", "Customer found plastic and a hair in the food."),
    ("உணவில் பிளாஸ்டிக் இல்லை என்று சொல்ல முடியாது.", "Customer reported there was no plastic in the food."),
    ("உணவில் பிளாஸ்டிக் இருந்தது.", "Customer reported that there was no plastic in the food."),
])
def test_summaries_that_reverse_what_the_review_says_are_rejected(review, summary):
    assert summary_contradictions(summary, review)
    with pytest.raises(GuardrailViolation, match="summary_contradicts_review"):
        guard_review(analysis(summary), review)  # retried, never stored: not a reply fault


@pytest.mark.parametrize(("review", "summary"), [
    ("உணவில் பிளாஸ்டிக் இல்லை.", "Customer reported that there was no plastic in the food."),
    ("Food la plastic illa, aana rice konjam vegala.",
     "Customer reported no plastic in the food, but the rice was slightly undercooked."),
    ("Plastic irukumo nu bayandhen, aana illa.", "Customer was worried about plastic but found none."),
    ("Last time plastic irundhuchu, indha time illa.",
     "Customer said plastic was found last time but not this time."),
    ("There was no plastic in my order, but my friend's order had plastic.",
     "Customer reported no plastic in their order, but their friend's order had plastic."),
    ("பிளாஸ்டிக் இல்லை, ஆனால் கண்ணாடித் துண்டு இருந்தது.",
     "Customer reported a piece of glass in the food, with no plastic."),
    ("உணவில் பிளாஸ்டிக் இல்லை என்று சொல்ல முடியாது.", "Customer could not rule out plastic in the food."),
    ("Food la plastic illa but hair irundhuchu.", "Customer found a hair in the food but no plastic."),
    ("சாப்பாட்டில் கல் இருந்தது.", "Customer reported finding a stone in the food."),
])
def test_faithful_summaries_of_the_same_reviews_are_accepted(review, summary):
    assert summary_contradictions(summary, review) == []
    assert guard_review(analysis(summary), review).summary == summary


# ---- Phase 1: undercooked, missing, spoiled, cold, raw and well cooked ----------------------------------------

@pytest.mark.parametrize(("review", "state"), [
    ("Chicken vekala.", {"undercooked"}),
    ("Chicken vegala.", {"undercooked"}),
    ("Chicken sariyaa vegala.", {"undercooked"}),
    ("Chicken ulla pachaiya irundhuchu.", {"undercooked"}),
    ("Soru konjam vega vendiyadhu.", {"undercooked"}),
    ("கோழிக்கறி சரியாக வேகவில்லை.", {"undercooked"}),
    ("Chicken podala.", {"missing"}),
    ("Chicken kettu pochu.", {"spoiled"}),
    ("Biriyani la smell sari illa.", {"spoiled"}),
    ("Chicken aari pochu.", set()),
    ("Chicken nalla vendhirundhuchu.", set()),
    ("Delivery konjam vega vandha nalla irukum.", set()),  # vega = fast here, not cooking
])
def test_food_state_is_read_from_the_review(review, state):
    assert food_state(review) == state


SE_TG_15 = "Biriyani la chicken vekala, ulla pachaiya irundhuchu."


@pytest.mark.parametrize(("review", "summary"), [
    (SE_TG_15, "Customer reported that there was no chicken in the biryani and it was spoiled inside."),  # live PR #8
    (SE_TG_15, "Customer reported the chicken was missing from the biryani."),
    (SE_TG_15, "Customer reported the chicken in the biryani was spoiled."),
    ("Soru innum konjam vega vendiyadhu.", "Customer reported that the rice was missing."),
    ("Chicken sariyaa vegala.", "Customer reported the biryani had no chicken in it."),
])
def test_undercooked_food_is_never_summarised_as_missing_or_spoiled(review, summary):
    assert summary_contradictions(summary, review)


@pytest.mark.parametrize(("review", "summary"), [
    (SE_TG_15, "Customer reported that the chicken in the biryani was undercooked and raw inside."),
    ("Soru innum konjam vega vendiyadhu.", "Customer said the rice needed to be cooked a little more."),
    ("Chicken podala.", "Customer reported that the chicken was not included."),
    ("Chicken illa, gravy mattum.", "Customer reported there was no chicken, only gravy."),
    ("Chicken kettu pochu.", "Customer reported the chicken was spoiled."),
    ("Chicken aari pochu.", "Customer reported the chicken had gone cold."),
    ("Chicken vegala, aana smell um sari illa.", "Customer reported the chicken was undercooked and smelled spoiled."),
    ("Rice was undercooked and there was no salt in it.", "Customer said the rice was undercooked with no salt."),
])
def test_matching_summaries_of_food_state_are_accepted(review, summary):
    assert summary_contradictions(summary, review) == []


# ---- Refund status in the summary ------------------------------------------------------------------------------

@pytest.mark.parametrize(("review", "summary", "contradicts"), [
    ("பணம் இன்னும் திரும்ப கிடைக்கவில்லை.", "Customer reported that the refund has not yet arrived.", False),   # 13
    ("பணம் இன்னும் திரும்ப கிடைக்கவில்லை.", "Customer reported receiving the refund.", True),
    ("பணம் திரும்ப கிடைத்துவிட்டது.", "Customer reported that the refund was received.", False),             # 14
    ("பணம் திரும்ப கிடைத்துவிட்டது.", "Customer reported that the refund has not arrived yet.", True),
    ("Refund vandhuduchu, thanks.", "Customer thanked the restaurant after the refund arrived.", False),
    ("Refund innum varala.", "Customer reported that the refund arrived.", True),
    ("Refund vandhurukku nu message vandhuchu, aana account la innum varala.",
     "Customer received a message saying the refund was processed, but it has not reached their account.", False),
    ("Refund paadhi thaan vandhuchu.", "Customer received only half of the refund.", False),
])
def test_a_refund_status_is_never_reversed(review, summary, contradicts):
    assert bool(summary_contradictions(summary, review)) is contradicts


def test_no_review_means_nothing_to_compare():
    assert summary_contradictions("Customer found plastic in the food.", None) == []
    assert summary_contradictions("Customer found plastic in the food.", "Delivery was late.") == []


# ---- Phase 3: urgency signals built on the same reading ---------------------------------------------------------

@pytest.mark.parametrize(("review", "high"), [
    ("உணவில் பிளாஸ்டிக் இருந்தது.", True),                         # food safety, Tamil script
    ("சாப்பாட்டில் கல் இருந்தது.", True),
    ("சாப்பாட்டில் முடி இருந்தது.", True),
    ("Food la plastic illa but hair irundhuchu.", True),            # one object denied, another reported
    ("உணவில் பிளாஸ்டிக் இல்லை.", False),                           # an explicit denial is never HIGH on its own
    ("உணவில் பூச்சி எதுவும் இல்லை.", False),
    ("Plastic irukumo nu bayandhen, aana illa.", False),            # only feared
    ("Last time plastic irundhuchu, indha time illa.", False),      # a past incident, not now
    ("Last month there was a cockroach in my curry; this time everything was clean.", False),
    ("Biriyani la chicken vekala, ulla pachaiya irundhuchu.", True),  # undercooked and raw inside
    ("Soru innum konjam vega vendiyadhu.", True),                   # an indirect undercooking complaint
    ("The chicken was raw in the middle.", True),
    ("Delivery konjam vega vandha nalla irukum.", False),
    ("Saapadu aari pochu.", False),                                 # cold: medium, not HIGH
    ("Delivery was 40 minutes late.", False),
    ("Order eh varala.", True),                                      # never received
    ("The raita was missing.", False),                              # a missing side item is medium
    ("Quantity kammi, price romba adhigam.", False),                # price and portion
    ("Kaasu cut aachu, order place aagala.", False),                # deducted, not placed: medium
    ("பணம் பிடித்துவிட்டது, ஆனால் ஆர்டர் பதிவாகவில்லை.", False),
    ("Money was deducted but the order was never placed.", False),
    ("Refund innum varala, one week aachu.", True),                 # refund pending
    ("Refund vandhuduchu, thanks.", False),                         # refund received
    ("Refund paadhi thaan vandhuchu.", True),                       # partial refund
    ("The issue was sorted last week, thanks to the manager.", False),  # resolved
    ("Delivery late, food cold, and there was a hair in the rice.", True),  # several complaints, one critical
])
def test_high_urgency_signals(review, high):
    assert bool(urgent_signal(review)) is high


def test_current_object_reported_separates_mention_kinds():
    assert current_object_reported("உணவில் பிளாஸ்டிக் இருந்தது.", "plastic") is True
    assert current_object_reported("My friend's meal had a stone.", "stone") is True
    assert current_object_reported("Last time a stone, indha time illa.", "stone") is False
    assert current_object_reported("Delivery was late.", "stone") is None


def test_prompt_states_the_category_and_urgency_rules_of_the_label_policy():
    text = " ".join(CLASSIFY_SYSTEM.split()).lower()
    assert "refunds and their status" in text                          # refunds go to price
    assert "money deducted for an order that was never placed" in text  # app, medium, not a missing order
    assert "food that arrived or went cold on an order" in text        # cold food is a delivery complaint
    assert "food served cold at the restaurant" in text                # unless the review says otherwise
    assert "never turn undercooked food into missing or spoiled food" in text
    assert "temperature" not in text  # the PR #8 prompt filed temperature under food_quality, against the policy


# ---- The chain: a contradiction is retried and never stored; corrections are recorded --------------------------

def scripted(responses):
    calls = {"n": 0}

    def model(_prompt):
        value = responses[min(calls["n"], len(responses) - 1)]
        calls["n"] += 1
        return value

    return Provider("scripted", "live", RunnableLambda(model), RunnableLambda(model)), calls


BAD = {"sentiment": "negative", "category": "food_quality", "urgency": "high", "language": "Tanglish",
       "summary": "Customer reported that there was no chicken in the biryani and it was spoiled inside.",
       "suggested_reply": REPLY}
GOOD = {**BAD, "summary": "Customer reported that the chicken in the biryani was undercooked and raw inside."}


UNDERCOOKED_REJECTION = ("summary_contradicts_review (undercooked food reported as missing; "
                         "undercooked food reported as spoiled)")


def item(text: str, rid: str = "MC-1") -> ReviewInput:
    return ReviewInput(review_id=rid, platform="Swiggy", rating=1, review_text=text)


def test_a_contradicting_summary_is_retried_then_kept_only_when_faithful(caplog):
    provider, calls = scripted([BAD, GOOD])
    with caplog.at_level(logging.INFO, logger="unar.ai"):
        outcome = classify_batch([item(SE_TG_15)], provider, FAST)[0]
    assert outcome.ok and outcome.value.summary == GOOD["summary"] and calls["n"] == 2
    assert outcome.rejections == [UNDERCOOKED_REJECTION]  # the rule's code and which part of it, in fixed words
    assert f"review MC-1: guardrail rejected 1 attempt(s): {outcome.rejections[0]}" in caplog.text
    assert SE_TG_15 not in caplog.text  # review text is never logged


def test_a_summary_that_keeps_contradicting_fails_safely_and_is_not_stored():
    provider, _calls = scripted([BAD])
    outcome = classify_batch([item(SE_TG_15)], provider, FAST)[0]
    assert not outcome.ok and outcome.error == "guardrail" and outcome.attempts == 3
    assert outcome.rejections == [UNDERCOOKED_REJECTION] * 3


def test_language_and_urgency_corrections_keep_the_models_own_answer(caplog):
    raw = {**GOOD, "language": "Tamil", "urgency": "low", "summary": "Customer said the rice needed more cooking."}
    provider, _ = scripted([raw])
    with caplog.at_level(logging.INFO, logger="unar.ai"):
        outcome = classify_batch([item("Soru innum konjam vega vendiyadhu.", "SE-X")], provider, FAST)[0]
    v = outcome.value
    assert v.language == "Tanglish" and v.urgency == "high"
    assert v.corrections == {"language": "Tamil", "urgency": "low"}
    assert "review SE-X: deterministic corrections language Tamil->Tanglish, urgency low->high" in caplog.text


# ---- Phase 4: evaluation checks, the frozen datasets and the human review sheet --------------------------------

def test_semantic_checks_find_what_the_keyword_proxy_missed():
    import ai_eval

    case = next(c for c in ai_eval.cases_for("semantics") if c.case_id == "SE-TG-15")
    bad = analysis(BAD["summary"])
    found = ai_eval.semantic_failures(case, bad)
    assert "contradiction: undercooked food reported as missing" in found
    assert "contradiction: undercooked food reported as spoiled" in found
    assert ai_eval.semantic_failures(case, analysis(GOOD["summary"])) == []


@pytest.mark.parametrize(("review", "summary", "finding"), [
    ("Delivery was late and the food was cold.", "Customer found a cockroach in the late, cold food.",
     "unsupported contamination: insect"),
    ("The rice was undercooked.", "Customer reported the rice was spoiled.",
     "contradiction: undercooked food reported as spoiled"),
    ("The paneer was too salty.", "Customer reported the paneer was stale.", "unsupported spoilage"),
    ("Delivery took two hours.", "Customer reported a 3 hour delivery time.", "figure not in the review: 3"),
    ("Order number missing from the bill.", "Customer reported order 4417 was missing.",
     "figure not in the review: 4417"),
])
def test_semantic_checks(review, summary, finding):
    import ai_eval

    case = ai_eval.Case("X", "t", review, 2, "English", "negative", "food_quality", "medium", [], [], [], [], None)
    assert finding in ai_eval.semantic_failures(case, analysis(summary))


def test_figures_written_as_words_or_in_tamil_are_recognised():
    import ai_eval

    case = ai_eval.Case("X", "t", "Delivery took two hours, பத்து நிமிடம் wait.", 2, "Tamil", "negative",
                        "delivery", "medium", [], [], [], [], None)
    assert ai_eval.semantic_failures(case, analysis("Customer waited 2 hours and then 10 minutes.")) == []


FROZEN = {  # LF-normalised SHA-256; a changed dataset needs a new file and version, never an edit
    "unar-live-smoke-v1.jsonl": "a4442654a38411517f1bb90ea2a4af0bbcf31d9169f63012df22078877a837f8",
    "unar-semantics-v1.jsonl": "297d308857d184c49b18d3886705c54548092ac2a916ede6964a6d9a2091207d",
    "unar-multilingual-challenge-v1.jsonl": "c878e8de2b940f39db67d09ba3103ae33aa906f34f316ede8366b31e65a1e624",
}


@pytest.mark.parametrize("name", list(FROZEN))
def test_evaluation_datasets_are_frozen(name):
    data = (ROOT / "tests" / "product" / "eval" / name).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(data).hexdigest().startswith(FROZEN[name])


def test_challenge_dataset_is_well_formed_and_its_sentences_stay_out_of_the_prompt():
    import ai_eval

    cases = ai_eval.cases_for("multilingual-challenge")
    assert len(cases) == 48 and len({c.case_id for c in cases}) == 48
    assert {c.language for c in cases} == {"English", "Tamil", "Tanglish"}
    assert {c.urgency for c in cases} == {"low", "medium", "high"}
    assert all(c.facts and c.split == "multilingual-challenge" for c in cases)
    prompt = " ".join(CLASSIFY_SYSTEM.split()).lower()
    others = {c.text.lower() for name in ("smoke", "semantics", "challenge", "targeted", "benchmark")
              for c in ai_eval.cases_for(name)}
    for c in cases:
        assert c.text.lower() not in prompt and c.text.lower() not in others
    rows = [json.loads(line) for line in ai_eval.MULTILINGUAL_CHALLENGE.read_text(encoding="utf-8").splitlines()]
    assert all(r["label_reason"] and r["annotation_status"] == "provisional_unreviewed" for r in rows)
    assert "multilingual-challenge" not in {c.split for c in ai_eval.cases_for("all")}


def test_human_review_sheet_prioritises_and_leaves_reviewer_fields_blank(tmp_path):
    import ai_eval

    cases = ai_eval.cases_for("semantics")[:4]
    ok = analysis("Customer reported that the rice was undercooked.", language="Tanglish")
    corrected = analysis("Customer reported that the food was not tasty.", urgency="low",
                         language="Tamil").corrected("language", "Tanglish")
    outputs = [ok, corrected, None, analysis("=HYPERLINK(1) Customer reported the food went cold.")]
    path = tmp_path / "sheet.csv"
    ai_eval.write_human_review_sheet(path, cases, outputs, "openai:gpt-4o-mini",
                                     kinds=["model", "model", "invalid", "model"], dataset="semantics",
                                     rejections=[[], [], ["summary_contradicts_review"] * 3, []])
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")  # BOM: Excel opens Tamil correctly
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))
    assert list(rows[0])[:21] == ai_eval.HUMAN_REVIEW_COLUMNS
    for r in rows:
        assert r["Reviewer decision"] == "PENDING" and r["Human review status"] == "NOT_RUN"
        assert all(r[col] == "" for col in ai_eval.REVIEWER_COLUMNS)
        assert r["Dataset"] == "semantics"
    assert rows[1]["Review priority"] == "1" and "deterministic correction" in rows[1]["Priority reasons"]
    assert rows[1]["Deterministic corrections"] == "language: model Tamil, final Tanglish"
    assert rows[2]["Review priority"] == "1" and "no usable output" in rows[2]["Priority reasons"]
    assert rows[2]["Guardrail rejections"].count("summary_contradicts_review") == 3
    assert rows[3]["English summary"].startswith("'=")  # never run as a formula
    out = tmp_path / "combined.csv"
    path.rename(tmp_path / "human-review-sheet.csv")
    assert ai_eval.combine_human_review(out, [tmp_path]) == 0
    combined = list(csv.DictReader(out.open(encoding="utf-8-sig")))
    assert [r["Review priority"] for r in combined] == sorted(r["Review priority"] for r in combined)


def test_worker_log_corrections_are_parsed_without_review_text():
    import ai_eval

    log = ("INFO unar.ai review SM-TG-03: deterministic corrections language Tamil->Tanglish\n"
           "INFO unar.ai review SE-TG-05: deterministic corrections language Tamil->Tanglish, urgency low->high\n"
           "INFO unar.ai review SE-TG-15: guardrail rejected 1 attempt(s): summary_contradicts_review\n")
    found = ai_eval.corrections_from_log(log)
    assert found["SE-TG-05"]["corrections"] == {"language": "Tamil", "urgency": "low"}
    assert found["SE-TG-15"]["rejections"] == ["summary_contradicts_review"]
    assert found["SM-TG-03"]["corrections"] == {"language": "Tamil"}


# Found by the PR #9 live runs (reports/quality/live/*-multilingual-challenge, *-semantics); fixed after them.

def test_text_with_any_tamil_script_is_tamil_as_the_label_policy_says():
    from app.ai.guards import language_from_script
    assert language_from_script("Tanglish", "Biryani super, ஆனால் chicken வேகல.") == "Tamil"  # MC-MX-01
    assert language_from_script("Tanglish", "Food la பிளாஸ்டிக் illa, taste nalla irundhuchu.") == "Tamil"
    assert language_from_script("English", "Refund இன்னும் varala.") == "Tamil"
    assert language_from_script("Tamil", "Chicken vegala.") == "Tanglish"
    assert language_from_script("English", "The rice was cold.") == "English"


@pytest.mark.parametrize("text", [
    "Chicken vegala nu friends sonnaanga, aana enakku nalla vendhu thaan irundhuchu.",  # MC-TG-19
    "My friend said the chicken was raw, but mine was perfect.",
    "Chicken raw nu yaaro sonnanga, enakku nalla irundhuchu.",
])
def test_what_someone_else_said_is_not_the_customers_own_undercooked_report(text):
    assert high_signal(text) is None


@pytest.mark.parametrize("text", [
    "My friend said the chicken was raw, and mine was raw too.",
    "Biryani super, ஆனால் chicken வேகல.",
    "Chicken vegala.",
])
def test_the_customers_own_undercooked_report_is_still_high(text):
    assert high_signal(text) is not None


def test_raw_inside_without_proper_cooking_is_not_reported_as_missing():
    review = "Biriyani la chicken vekala, ulla pachaiya irundhuchu."
    assert summary_contradictions("Customer reported the chicken was raw inside, without proper cooking.", review) == []
    assert summary_contradictions("Customer reported there was no chicken in the biryani.", review) == [
        "undercooked food reported as missing"]


def test_an_uncertain_object_may_be_reported_but_never_reported_absent():
    review = "உணவில் பிளாஸ்டிக் இல்லை என்று சொல்ல முடியாது, ஒரு சிறிய துண்டு போல ஏதோ தெரிந்தது."  # MC-TA-08
    assert summary_contradictions("Customer reported a small piece that may be plastic in the food.", review) == []
    assert summary_contradictions("Customer reported finding a small piece of plastic in the food.", review) == []
    assert summary_contradictions("Customer confirmed there was no plastic in the food.", review)
    # A denied or past object stays rejected when reported as found now.
    assert summary_contradictions("Customer found plastic in the food.", "Food la plastic illa, rice vegala.")
    assert summary_contradictions("Customer found a stone in the meals.",
                                  "Last time kal irundhuchu, indha time nalla irundhuchu.")


def test_a_rejection_detail_names_object_classes_and_rules_only():
    from app.ai.guards import GuardrailViolation, check_review_analysis
    from app.ai.schemas import ReviewAnalysis
    review = "Food la plastic illa, aana rice konjam vegala."
    bad = ReviewAnalysis(sentiment="negative", category="food_quality", urgency="high", language="Tanglish",
                         summary="Customer found plastic in the rice.", suggested_reply=REPLY)
    with pytest.raises(GuardrailViolation) as exc:
        check_review_analysis(bad, review)
    assert str(exc.value) == "summary_contradicts_review"
    assert exc.value.detail == "plastic: the review does not report it in this order"
    assert review not in exc.value.detail and bad.summary not in exc.value.detail


def test_a_predeclared_recheck_keeps_only_the_named_cases_in_dataset_order():
    import ai_eval
    cases = ai_eval.cases_for("multilingual-challenge")
    picked, suffix = ai_eval.only_cases(cases, ["x", "--cases", "MC-TA-08,MC-TG-19"])
    assert [c.case_id for c in picked] == ["MC-TG-19", "MC-TA-08"] and suffix == "-recheck"
    assert ai_eval.only_cases(cases, ["x"]) == (cases, "")
    with pytest.raises(SystemExit):
        ai_eval.only_cases(cases, ["--cases=MC-TG-19,SE-TG-15"])  # not in this dataset
