"""Policy signals: what raises urgency to HIGH, what must not, and what the demo classifier says about it.

Examples are written for these tests; none is taken from the evaluation sets (test_eval_integrity checks the app
code, these tests only exercise it)."""

import pytest

from app.ai.fixture import classify_text, detect_language, urgent_signal
from app.ai.signals import high_signal


@pytest.mark.parametrize(("text", "group"), [
    ("There was a glass piece in the kurma.", "safety"),
    ("Rasam-la oru karappan poochi.", "safety"),
    ("குழம்பில் கரப்பான் பூச்சி.", "safety"),
    ("My daughter had diarrhoea the whole night after the noodles.", "illness"),
    ("Saaptadhum vayiru vali, doctor kitta poga vendiyadhaa pochu.", "illness"),
    ("The prawns had clearly gone off.", "spoiled"),
    ("முட்டை கெட்டுப்போயிருந்தது.", "spoiled"),
    ("The cook was serving with bare hands after handling cash.", "hygiene"),
    ("The sticker on the bag was torn and the box was half empty.", "tampered"),
    ("I'm pure veg and the kurma had mutton pieces in it, which they sent anyway.", "wrong_order"),
    ("Two hours later the order never arrived.", "wrong_order"),
    ("The rider cancelled my order on the way.", "wrong_order"),
    ("The security guard pushed me at the gate.", "abuse"),
    ("Manager jaathi pathi pesinaar.", "abuse"),
    ("Delivery boy extra 40 rupees kettaru before giving the bag.", "abuse"),
    ("Return my money back today or I go to the consumer court.", "escalation"),
])
def test_high_signals_follow_the_label_policy(text, group):
    assert urgent_signal(text) == group


@pytest.mark.parametrize("text", [
    "Wonderful hospitality from the whole team.",          # "hospital" is a whole word only
    "They served a glass of buttermilk with the meals.",   # a drinking glass is not a foreign object
    "I have no complaint with the food at all.",           # "complaint with" is not an escalation
    "I'm sick of waiting so long for a table.",            # "sick of" is not illness
    "We ate at the food court, the dosa was fine.",        # "court" alone is not legal action
    "OTP varave illa, login aagala.",                      # an OTP that never came is not an undelivered order
    "Only the papad was missing, everything else came.",   # a missing side item is medium
    "The waiter pushed us to order dessert.",              # sales pressure is not physical contact
    "Rating the place five stars.",                        # "rat" is a whole word only
])
def test_look_alikes_do_not_raise_urgency(text):
    assert high_signal(text) is None


def test_escalation_takes_the_topic_it_is_about():
    assert classify_text("Refund venum, illana FSSAI-ku complaint.", 1).category == "food_quality"
    assert classify_text("I want my money back for this order.", 1).category == "price"


def test_summaries_name_what_happened_in_english():
    r = classify_text("சாம்பாரில் கரப்பான் பூச்சி இருந்தது.", 1)
    assert (r.urgency, r.category) == ("high", "food_quality")
    assert r.summary == "Customer found a cockroach in the sambar."
    r = classify_text("Delivery 2 hours late, food ellam aaripochu.", 2)
    assert "late" in r.summary and "cold" in r.summary


def test_negation_and_taste_preferences():
    assert classify_text("Honestly the kurma was not bad at all.", 4).sentiment == "positive"
    tea = classify_text("The coffee was too sweet for me.", 2)
    assert (tea.sentiment, tea.urgency) == ("negative", "low")
    salty = classify_text("Soup was too salty, I could not eat it.", 2)
    assert salty.urgency == "medium"


@pytest.mark.parametrize(("text", "language"), [
    ("Food ellam cold-a irundhuchu, waste of money.", "Tanglish"),
    ("Order panniten, innum varala.", "Tanglish"),
    ("The masala dosa was crisp and the chutney was fresh.", "English"),
    ("Paneer tikka masala was lovely and the naan was soft.", "English"),
])
def test_language_detection_uses_tamil_morphology_without_catching_english(text, language):
    assert detect_language(text) == language
