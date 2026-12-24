"""Correctness of the demo classifier and the urgency safety net on statements that are easy to misread:
negated problems, refunds that already arrived, allergy instructions versus reactions, ambiguous object words and
mixed reviews. The urgency safety net (`urgent_signal`) runs for every provider, live ones included, so a false HIGH
here would also mislabel live results."""

import pytest

from app.ai.aspects import fixture_aspects
from app.ai.fixture import classify_text, urgent_signal

# --- negation is resolved inside its own clause -----------------------------------------------------------------

DENIED = [
    "No glass in the food, just a missing spoon.",
    "There was no plastic in my food.",
    "No food poisoning, the parcel was just late.",
    "The food was not spoiled.",
    "சாப்பாட்டில் கண்ணாடித் துண்டு எதுவும் இல்லை.",
    "Food la plastic illa, spoon mattum missing.",
    "We didn't find any hair in the biryani this time.",
    "Chicken was not undercooked at all, perfectly done.",
]


@pytest.mark.parametrize("text", DENIED)
def test_denied_problems_are_not_high(text):
    out = classify_text(text, 3)
    assert out.urgency != "high" and urgent_signal(text) is None, out
    assert not out.summary.startswith("Customer found"), out.summary


@pytest.mark.parametrize("text, words", [
    ("There was no plastic in my food.", ["no plastic"]),
    ("The food was not spoiled.", ["not spoiled"]),
    ("No glass in the food, just a missing spoon.", ["missing spoon"]),
    ("Food la plastic illa, spoon mattum missing.", ["missing spoon"]),
])
def test_summary_keeps_what_was_actually_said(text, words):
    summary = classify_text(text, 3).summary.lower()
    assert all(w in summary for w in words), summary


@pytest.mark.parametrize("text, where", [
    ("Food was excellent but I found glass in the rice.", "glass in the rice"),
    ("No issue with delivery, but there was a sharp metal piece in the food.", "metal"),
    ("The staff said there was no glass, but I found a broken piece in my meal.", "in the meal"),
    ("Packaging had no damage, however there was a piece of wire inside the noodles.", "wire"),
])
def test_a_later_clause_still_reports_the_problem(text, where):
    out = classify_text(text, 2)
    assert out.urgency == "high" and out.category == "food_quality", out
    assert where in out.summary.lower(), out.summary
    assert urgent_signal(text) == "safety"


# --- refunds have a lifecycle ------------------------------------------------------------------------------------

COMPLETED = [
    "My refund came through yesterday.",
    "Refund received. Thank you for resolving this.",
    "The refund was processed successfully.",
    "I finally got my money back.",
    "பணம் திரும்ப வந்துவிட்டது, நன்றி.",
    "Refund vandhuduchu, thanks.",
    "Enakku kaasu thirumbi vandhuruchu.",
]


@pytest.mark.parametrize("text", COMPLETED)
def test_a_received_refund_is_not_a_demand(text):
    out = classify_text(text, 4)
    assert out.urgency == "low" and out.sentiment == "positive" and out.category == "price", out
    assert "demand" not in out.summary.lower() and "received" in out.summary.lower(), out.summary
    assert urgent_signal(text) is None


@pytest.mark.parametrize("text, phrase", [
    ("Still waiting for my refund after two weeks.", "still waiting"),
    ("Refund approved but money has not reached me.", "approved refund has not reached"),
    ("Only half my refund has arrived.", "only part of the refund"),
    ("They refused to refund the duplicate charge.", "refused"),
    ("Refund இன்னும் வரவில்லை.", "still waiting"),
    ("Refund innum varala.", "still waiting"),
    ("I want a full refund for this order.", "refund"),
])
def test_an_outstanding_refund_stays_high(text, phrase):
    out = classify_text(text, 1)
    assert out.urgency == "high" and out.category == "price", out
    assert phrase in out.summary.lower(), out.summary
    assert urgent_signal(text) in {"refund", "escalation"}


def test_a_received_refund_does_not_hide_a_legal_threat():
    assert classify_text("Refund received, but I am still taking this to consumer court.", 1).urgency == "high"


# --- allergies: an ignored instruction is HIGH, but it is not a reaction -----------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("My son is allergic to cashews and you ignored the allergy note.",
     "Customer reported that their son's cashew allergy instruction was ignored."),
    ("I am allergic to peanuts and the note was ignored.",
     "Customer reported that their peanut allergy instruction was ignored."),
    ("I asked for no cashews but received cashews.", "Customer reported receiving cashews despite asking for none."),
])
def test_ignored_allergy_instruction_is_high_without_claiming_a_reaction(text, expected):
    out = classify_text(text, 1)
    assert out.urgency == "high" and out.category == "food_quality", out
    assert out.summary == expected
    for claim in ("reaction", "ate ", "eating", "diagnos", "caused"):
        assert claim not in out.summary.lower()


@pytest.mark.parametrize("text", [
    "எனக்கு வேர்க்கடலை ஒவ்வாமை உள்ளது. அதைச் சேர்க்க வேண்டாம் என்று கூறியும் சேர்த்துள்ளனர்.",
    "Peanut allergy nu sonnen, aana add pannitanga.",
])
def test_ignored_allergy_instruction_in_tamil_and_tanglish(text):
    out = classify_text(text, 1)
    assert out.urgency == "high" and "peanut allergy instruction was ignored" in out.summary, out


def test_allergy_mention_without_eating_or_reaction_is_not_high():
    out = classify_text("My son has a nut allergy. Thankfully he did not eat the food.", 2)
    assert out.urgency != "high" and "reaction" in out.summary and "did not report" in out.summary, out


def test_followed_allergy_instructions_are_praise():
    out = classify_text("The allergy instructions were followed carefully.", 5)
    assert (out.sentiment, out.urgency, out.category) == ("positive", "low", "food_quality"), out


@pytest.mark.parametrize("text, symptom", [
    ("After eating the food I developed a rash.", "a rash"),
    ("Saapitta apram udambu fulla arippu.", "itching"),
])
def test_a_reported_reaction_is_high_and_framed_as_the_customers_report(text, symptom):
    out = classify_text(text, 1)
    assert out.urgency == "high", out
    assert out.summary.startswith("Customer reported") and symptom in out.summary, out.summary


# --- foreign objects are judged in context -----------------------------------------------------------------------

@pytest.mark.parametrize("text, thing", [
    ("I nearly swallowed a staple hidden in the rice.", "staple"),
    ("Found a screw in the biryani.", "screw"),
    ("There was a stone in the dal.", "stone"),
    ("Pongal la oru stapler pin irundhuchu.", "staple"),
    ("சாம்பாரில் ஒரு சிறிய ஆணி இருந்தது.", "nail"),
])
def test_objects_found_in_food_are_high(text, thing):
    out = classify_text(text, 1)
    assert out.urgency == "high" and thing in out.summary.lower(), out


@pytest.mark.parametrize("text", [
    "Rice is a staple food in our home.",
    "Ordered a glass of juice.",
    "The restaurant has a glass door.",
    "The box was secured using a staple outside the food container.",
    "The chicken was pink inside.",  # "pin" must not match "pink" (undercooked is its own HIGH group)
])
def test_object_words_outside_the_food_are_not_safety_reports(text):
    assert urgent_signal(text) != "safety"


# --- mixed reviews keep both sides and the stated facts ---------------------------------------------------------

@pytest.mark.parametrize("text, rating, fact, category", [
    ("Excellent food, delivery took 90 minutes.", 3, "90-minute delivery time", "delivery"),
    ("Food was amazing but delivery took two hours.", 3, "two-hour delivery time", "delivery"),
    ("சாப்பாடு அருமை, ஆனால் வருவதற்கு இரண்டு மணி நேரம் ஆனது.", 3, "two-hour delivery time", "delivery"),
    ("Saapadu super, aana delivery 90 minutes aachu.", 3, "90-minute delivery time", "delivery"),
    ("Taste nalla irundhuchu, bill la extra charge.", 3, "extra charge", "price"),
    ("Delivery was fast but the food arrived cold.", 3, "arrived cold", "delivery"),
    ("Packaging was neat, but one item was missing.", 3, "missing item", "delivery"),
])
def test_mixed_reviews_keep_praise_and_the_stated_complaint(text, rating, fact, category):
    out = classify_text(text, rating)
    assert out.summary.startswith("Customer praised") and fact in out.summary, out.summary
    assert out.urgency == "medium" and out.category == category, out
    assert "promised" not in out.summary and "expected" not in out.summary  # no invented promise
    assert len(out.summary.split()) <= 40


def test_a_long_duration_alone_is_not_high():
    assert classify_text("Excellent food, delivery took 90 minutes.", 3).urgency != "high"
    assert urgent_signal("We waited two hours but the biryani was worth it.") is None


def test_mixed_review_keeps_one_primary_category_and_aspects_for_both_sides():
    out = classify_text("Excellent food, delivery took 90 minutes.", 3)
    assert out.category == "delivery" and out.sentiment == "neutral"
    by_topic = {a.category: a.sentiment for a in fixture_aspects("Excellent food, delivery took 90 minutes.", 3)}
    assert by_topic.get("food_quality") == "positive" and by_topic.get("delivery") == "negative", by_topic


@pytest.mark.parametrize("text, high", [
    ("Said no cashews because of my wife's allergy, yet the korma came loaded with cashews.", True),
    ("Told them no nuts for my allergy and they kept it nut free.", False),
    ("My daughter has a nut allergy, the kitchen made it nut-free. Lovely.", False),
])
def test_an_allergen_asked_away_then_served_is_high_and_a_respected_request_is_not(text, high):
    out = classify_text(text, 2 if high else 5)
    assert (out.urgency == "high") is high, out
    if high:
        assert "allergy instruction was ignored" in out.summary and "reaction" not in out.summary


def test_demo_csv_urgent_cases_used_in_the_demo_script_stay_high():
    import csv
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "samples" / "unar-buildathon-demo.csv"
    rows = {r["review_id"]: r for r in csv.DictReader(path.open(encoding="utf-8-sig"))}
    for rid in ("BLD-021", "BLD-024", "BLD-028", "BLD-030"):  # glass, peanut allergy, rider extortion, broken seal
        out = classify_text(rows[rid]["review_text"], int(rows[rid]["rating"]))
        assert out.urgency == "high", (rid, out)
    assert "reaction" not in classify_text(rows["BLD-024"]["review_text"], int(rows["BLD-024"]["rating"])).summary
