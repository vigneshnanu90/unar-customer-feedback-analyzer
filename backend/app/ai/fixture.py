"""Deterministic demo provider. Labelled `fixture` / mode `demo`; never presented as live AI output.

It sits behind the same LCEL chains as the live adapter: it receives the rendered prompt and returns the
same structured objects, so prompt rendering, validation, retries and persistence are exercised offline.
"""

import json
import re
from collections import defaultdict

from langchain_core.prompt_values import PromptValue
from langchain_core.runnables import RunnableLambda

from app.ai.aspects import fixture_aspects
from app.ai.schemas import Action, ReviewAnalysis, Theme, WeeklyInsights

TAMIL = re.compile(r"[\u0B80-\u0BFF]")
REVIEW_BLOCK = re.compile(r"<review>\n?(.*?)\n?</review>", re.S)
RATING = re.compile(r"Rating:\s*(\d)")

TANGLISH = {
    "la", "pottanga", "saapta", "saapadu", "sapadu", "aachu", "romba", "nalla", "illa", "irundhuchu",
    "irunthuchu", "vandhuchu", "vanthuchu", "semma", "konjam", "aana", "enna", "panna", "pannunga", "kudutha",
    "kuduthanga", "vanthathu", "vandhudhu", "mosam", "kevalam", "super ah", "pa", "da", "anna", "akka",
    "thittinaanga", "thittunanga", "sooda", "kaasu", "vela", "neram", "late ah", "seri", "illai", "ille",
    "irukku", "iruku", "oru", "rombha", "thaan", "dhaan", "sollunga", "vaanginen", "order panninen",
}

KEYWORDS: dict[str, list[str]] = {
    "delivery": [
        "deliver", "delivery", "late", "delay", "rider", "driver", "wrong order", "arrived", "on time", "took hours",
        "hour late", "never came", "not delivered", "missing item", "டெலிவரி", "தாமத", "தவறான ஆர்டர்", "வரவில்லை",
    ],
    "price": [
        "bill", "charge", "price", "expensive", "overcharg", "cost", "money", "rate", "kaasu", "value for money",
        "pricey", "gst", "விலை", "கட்டணம்", "பில்", "அதிக",
    ],
    "packaging": [
        "packag", "leak", "spill", "container", "box", "seal", "packing", "lid", "பேக்கிங்", "கசிவு", "பேக்",
    ],
    "staff": [
        "staff", "waiter", "rude", "behaviour", "behavior", "manager", "service", "attitude", "shouted",
        "thittinaanga", "thittunanga", "ஊழியர்", "பணியாளர்", "மரியாதை",
    ],
    "app": [
        "app", "payment", "coupon", "website", "login", "crash", "otp", "upi", "checkout", "promo code",
        "ஆப்", "செயலி", "பணம் செலுத்த",
    ],
    "food_quality": [
        "taste", "tasty", "food", "cold", "stale", "salt", "spicy", "biryani", "dosa", "idli", "chicken", "curry",
        "delicious", "fresh", "saapta", "saapadu", "sapadu", "oily", "undercooked", "parotta", "meals",
        "சாப்பாடு", "சுவை", "உணவு", "பிரியாணி", "தோசை",
    ],
}
PRIORITY = ["delivery", "price", "packaging", "staff", "app", "food_quality"]

POSITIVE = [
    "good", "great", "tasty", "delicious", "excellent", "loved", "love", "amazing", "superb", "awesome", "fresh",
    "semma", "nalla", "super", "perfect", "best", "on time", "friendly", "polite", "worth", "recommend",
    "சுவையாக", "அருமை", "நன்றாக", "சூப்பர்", "நல்ல",
]
NEGATIVE = [
    "bad", "worst", "late", "cold", "rude", "wrong", "extra charge", "vomit", "sick", "stale", "poor",
    "disappoint", "never", "mosam", "kevalam", "terrible", "awful", "leak", "spill", "overcharg", "missing",
    "not good", "illa", "hair", "insect", "refund", "expensive", "delay", "crash", "failed", "raw", "burnt",
    "மோசம்", "தாமத", "குளிர்ந்து", "இல்லை", "வாந்தி", "அதிக",
]
HIGH = {
    "illness": ["vomit", "sick", "food poison", "hospital", "stomach", "diarrh", "allerg", "fever", "unwell",
                "வாந்தி", "உடல்நலம்", "வயிற்று"],
    # "முடி" alone also prefixes "முடியவில்லை" ("could not"), so only unambiguous forms of "hair" are used.
    "safety": ["hair in", "insect", "cockroach", "worm", "glass", "plastic piece", "பூச்சி", "தலைமுடி", "முடி இருந்த"],
    "wrong_order": ["wrong order", "wrong item", "wrong food", "missing item", "not delivered", "never came",
                    "தவறான ஆர்டர்"],
    # Tamil-script stems cover inflections: திட்ட (scold), மிரட்ட (threaten), அவமான (humiliate), கத்தி[ன] (shout),
    # அடித்த (hit). "கத்தி" alone also means "knife", so only the verb forms are listed.
    "abuse": ["abuse", "abusive", "harass", "threat", "shouted", "misbehav", "insult", "humiliat",
              "thittinaanga", "thittunanga", "mirattunanga", "mirattinaanga", "kathunanga", "kaththunanga",
              "திட்டின", "திட்டுன", "மிரட்ட", "மிரட்டின", "அவமான", "கத்தினா", "கத்தின", "அடித்தா"],
    "escalation": ["refund", "consumer court", "legal", "fssai", "chargeback", "police", "complaint to"],
}

SUMMARY = {
    ("illness", None): "Customer reported feeling unwell after the meal and asked for attention.",
    ("safety", None): "Customer reported finding a foreign object in the food.",
    ("wrong_order", None): "Customer reported receiving the wrong or an incomplete order.",
    ("abuse", None): "Customer reported abusive or disrespectful behaviour.",
    ("escalation", None): "Customer is escalating the complaint and asking for a refund or formal action.",
    ("food_quality", "positive"): "Customer enjoyed the food.",
    ("food_quality", "neutral"): "Customer found the food acceptable but not memorable.",
    ("food_quality", "negative"): "Customer was unhappy with the taste or quality of the food.",
    ("delivery", "positive"): "Customer was pleased with the quick delivery.",
    ("delivery", "neutral"): "Customer commented on the delivery experience.",
    ("delivery", "negative"): "Customer reported a late or poor delivery.",
    ("price", "positive"): "Customer felt the food was good value for money.",
    ("price", "neutral"): "Customer commented on the pricing.",
    ("price", "negative"): "Customer felt the price was too high.",
    ("staff", "positive"): "Customer praised the friendly staff.",
    ("staff", "neutral"): "Customer commented on the staff service.",
    ("staff", "negative"): "Customer was unhappy with how the staff behaved.",
    ("packaging", "positive"): "Customer liked the neat packaging.",
    ("packaging", "neutral"): "Customer commented on the packaging.",
    ("packaging", "negative"): "Customer reported damaged or leaking packaging.",
    ("app", "positive"): "Customer found the ordering app easy to use.",
    ("app", "neutral"): "Customer commented on the ordering app.",
    ("app", "negative"): "Customer had trouble with the app or payment.",
}

REPLY = {
    "positive": (
        "Thank you so much for your kind words! We are delighted you enjoyed your experience, and we look "
        "forward to serving you again soon."
    ),
    "neutral": (
        "Thank you for sharing your feedback. We would love to hear what would make your next visit better, "
        "so please let us know."
    ),
    "negative": (
        "We are sorry about your experience, and thank you for telling us. Please share your order details with "
        "our support team so we can look into this carefully and get back to you."
    ),
    "high": (
        "We are very sorry to hear this and we take it seriously. Please share your order details and contact "
        "number with our support team today so a manager can look into it and get back to you personally."
    ),
}


WHOLE_WORDS = {"app", "otp", "upi", "gst", "rate", "raw", "box", "lid", "pa", "da", "la", "best", "love"}
_PATTERNS: dict[str, re.Pattern[str]] = {}


def _pattern(word: str) -> re.Pattern[str]:
    word = word.strip()
    if word not in _PATTERNS:
        if TAMIL.search(word):
            _PATTERNS[word] = re.compile(re.escape(word))
        else:
            tail = r"(?![a-z])" if word in WHOLE_WORDS else ""
            _PATTERNS[word] = re.compile(r"(?<![a-z])" + re.escape(word) + tail)
    return _PATTERNS[word]


def _has(text: str, words: list[str]) -> int:
    """Count keywords present; Latin keywords must start at a word boundary (so 'late' ≠ 'chocolate')."""
    return sum(1 for w in words if _pattern(w).search(text))


def detect_language(text: str) -> str:
    letters = [c for c in text if c.isalpha()]
    tamil = len(TAMIL.findall(text))
    if letters and tamil / len(letters) >= 0.3:
        return "Tamil"
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    lowered = f" {text.lower()} "
    hits = len(tokens & TANGLISH) + sum(1 for w in TANGLISH if " " in w and w in lowered)
    return "Tanglish" if hits >= 1 else "English"


def urgent_signal(text: str) -> str | None:
    """Name of the first HIGH-urgency signal (illness, safety, wrong_order, abuse, escalation) found, if any."""
    lowered = f" {text.lower()} "
    return next((name for name, words in HIGH.items() if _has(lowered, words)), None)


def classify_text(text: str, rating: int) -> ReviewAnalysis:
    lowered = f" {text.lower()} "
    language = detect_language(text)

    scores = {cat: _has(lowered, words) for cat, words in KEYWORDS.items()}
    best = max(PRIORITY, key=lambda c: (scores[c], -PRIORITY.index(c)))
    category = best if scores[best] > 0 else "food_quality"

    pos, neg = _has(lowered, POSITIVE), _has(lowered, NEGATIVE)
    if rating <= 2 or (neg > pos and rating <= 3):
        sentiment = "negative"
    elif rating >= 4 and neg <= pos:
        sentiment = "positive"
    elif neg > pos:
        sentiment = "negative"
    elif pos > neg:
        sentiment = "positive"
    else:
        sentiment = "neutral"

    flag = urgent_signal(text)
    if flag:
        urgency = "high"
        sentiment = "negative"
        if flag in ("illness", "safety"):
            category = "food_quality"
        elif flag == "wrong_order":
            category = "delivery"
        elif flag == "abuse":
            category = "staff" if category not in ("delivery",) else category
    elif sentiment == "negative":
        urgency = "medium"
    else:
        urgency = "low"

    if flag:
        summary = SUMMARY[(flag, None)]
    elif category == "price" and sentiment == "negative" and ("extra" in lowered or "adhika" in lowered):
        summary = "Customer reported an extra charge on the bill."
    else:
        summary = SUMMARY[(category, sentiment)]

    reply = REPLY["high"] if urgency == "high" else REPLY[sentiment]
    # model_validate keeps the Literal checks at runtime for the keyword-derived strings.
    return ReviewAnalysis.model_validate({
        "sentiment": sentiment, "category": category, "urgency": urgency, "language": language,
        "summary": summary, "suggested_reply": reply,
    })


def _fixture_classify(prompt: PromptValue) -> ReviewAnalysis:
    rendered = prompt.to_string()
    # The human message is last; the system prompt also mentions the delimiters, so take the final block.
    blocks = REVIEW_BLOCK.findall(rendered)
    rating_match = RATING.search(rendered)
    text = blocks[-1] if blocks else ""
    rating = int(rating_match.group(1)) if rating_match else 3
    result = classify_text(text, rating)
    return result.model_copy(update={"aspects": fixture_aspects(text, rating)})


CATEGORY_COMPLAINT = {
    "delivery": ("Late, cold or incorrect deliveries", "Customers describe orders arriving late, cold or wrong."),
    "price": ("Billing and price concerns", "Customers report unexpected charges or feel prices are too high."),
    "packaging": ("Leaking or damaged packaging", "Customers report spills, leaks and damaged containers."),
    "staff": ("Staff behaviour", "Customers describe rude or unhelpful interactions with staff."),
    "app": ("App and payment problems", "Customers report payment failures and app issues while ordering."),
    "food_quality": ("Food quality and taste", "Customers report stale, cold or poorly cooked food."),
}
CATEGORY_PRAISE = {
    "delivery": ("Quick, reliable delivery", "Customers appreciate orders arriving on time and hot."),
    "price": ("Good value for money", "Customers feel the portions justify the price."),
    "packaging": ("Neat packaging", "Customers like the clean, secure packaging."),
    "staff": ("Friendly staff", "Customers praise polite and helpful staff."),
    "app": ("Smooth ordering", "Customers find ordering and payment easy."),
    "food_quality": ("Tasty, fresh food", "Customers enjoy the taste and freshness of the dishes."),
}
CATEGORY_ACTION = {
    "delivery": ("Review delivery hand-off times with the delivery partners and check order accuracy at dispatch.",
                 "Several complaints describe late, cold or wrong orders."),
    "price": ("Audit bills for extra charges and make menu prices and taxes clear before checkout.",
              "Customers report unexpected charges on their bills."),
    "packaging": ("Switch gravy and curry items to sealed, leak-proof containers.",
                  "Customers report spills and leaking containers."),
    "staff": ("Hold a short service-behaviour refresher with front-of-house and support staff.",
              "Customers describe rude interactions with staff."),
    "app": ("Check the payment and coupon flow with the platform partner and log failed orders.",
            "Customers report payment and app failures."),
    "food_quality": ("Add a taste and temperature check before orders leave the kitchen.",
                     "Customers report cold, stale or poorly cooked food."),
}


def _fixture_insights(prompt: PromptValue) -> WeeklyInsights:
    rendered = prompt.to_string()
    items = []
    for line in rendered.splitlines():
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    negatives: dict[str, list[str]] = defaultdict(list)
    positives: dict[str, list[str]] = defaultdict(list)
    for item in items:
        if item.get("sentiment") == "negative":
            negatives[item["category"]].append(item["id"])
        elif item.get("sentiment") == "positive":
            positives[item["category"]].append(item["id"])

    ranked_neg = sorted(negatives.items(), key=lambda kv: (-len(kv[1]), PRIORITY.index(kv[0])))
    ranked_pos = sorted(positives.items(), key=lambda kv: (-len(kv[1]), PRIORITY.index(kv[0])))
    complaints = [
        Theme(title=CATEGORY_COMPLAINT[c][0], explanation=CATEGORY_COMPLAINT[c][1], review_ids=ids)
        for c, ids in ranked_neg[:3]
    ]
    praises = [
        Theme(title=CATEGORY_PRAISE[c][0], explanation=CATEGORY_PRAISE[c][1], review_ids=ids)
        for c, ids in ranked_pos[:3]
    ]
    actions = [
        Action(action=CATEGORY_ACTION[c][0], rationale=CATEGORY_ACTION[c][1], review_ids=ids)
        for c, ids in ranked_neg[:3]
    ]
    if len(actions) < 3 and ranked_pos:
        c, ids = ranked_pos[0]
        actions.append(Action(
            action=f"Feature the most praised items in menus and listings: {CATEGORY_PRAISE[c][0].lower()}.",
            rationale="Customers consistently praise this, so it is worth highlighting.", review_ids=ids))
    all_ids = [i["id"] for i in items]
    if len(actions) < 3 and all_ids:
        actions.append(Action(
            action="Reply to every open review this week using the reviewed draft replies.",
            rationale="Timely, human replies show customers their feedback is read.", review_ids=all_ids))
    if len(actions) < 3 and all_ids:
        actions.append(Action(
            action="Ask regular customers for feedback on a new dish or service change.",
            rationale="More feedback makes next week's report more reliable.", review_ids=all_ids))
    return WeeklyInsights(complaints=complaints, praises=praises, actions=actions[:3])


def fixture_review_model() -> RunnableLambda:
    return RunnableLambda(_fixture_classify, name="unar_fixture_review_model")


def fixture_insights_model() -> RunnableLambda:
    return RunnableLambda(_fixture_insights, name="unar_fixture_insights_model")
