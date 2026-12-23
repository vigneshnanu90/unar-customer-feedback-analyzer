"""Deterministic demo provider. Labelled `fixture` / mode `demo`; never presented as live AI output.

It sits behind the same LCEL chains as the live adapter: it receives the rendered prompt and returns the
same structured objects, so prompt rendering, validation, retries and persistence are exercised offline.

Classification follows the label policy in docs/ai-evaluation.md through the lexicons in app.ai.signals:
HIGH-urgency groups decide urgency and topic first, then weighted topic terms (the complaint after "but" counts
more), negation-aware sentiment, and a summary built from what was actually detected (the dish, the object, the
symptom) rather than one sentence per topic.
"""

import json
import re
from collections import defaultdict

from langchain_core.prompt_values import PromptValue
from langchain_core.runnables import RunnableLambda

from app.ai.aspects import fixture_aspects
from app.ai.schemas import Action, ReviewAnalysis, Theme, WeeklyInsights
from app.ai.signals import (
    ACTIONABLE,
    CONTRAST,
    DELIVERY_PERSON,
    INEDIBLE,
    NEGATED_NEGATIVE,
    NEUTRAL_HEDGE,
    PRICE_COMPOUNDS,
    SIDE_ITEM,
    SUGGESTION,
    TAMIL,
    TASTE_PREFERENCE,
    Signal,
    count,
    dish,
    first,
    high_signal,
    pattern,
)

REVIEW_BLOCK = re.compile(r"<review>\n?(.*?)\n?</review>", re.S)
RATING = re.compile(r"Rating:\s*(\d)")

# Romanised Tamil function words and common verb forms. One hit marks a review as Tanglish.
TANGLISH = {
    "la", "pottanga", "saapta", "saapadu", "sapadu", "aachu", "romba", "nalla", "illa", "irundhuchu",
    "irunthuchu", "vandhuchu", "vanthuchu", "semma", "konjam", "aana", "enna", "panna", "pannunga", "kudutha",
    "kuduthanga", "vanthathu", "vandhudhu", "mosam", "kevalam", "super ah", "pa", "da", "anna", "akka",
    "thittinaanga", "thittunanga", "sooda", "kaasu", "vela", "neram", "late ah", "seri", "illai", "ille",
    "irukku", "iruku", "oru", "rombha", "thaan", "dhaan", "sollunga", "vaanginen", "order panninen",
    # added for PR5: everyday verbs, postpositions and pronouns (from Tamil grammar, not from test cases)
    "panniten", "pannitten", "panninen", "pannala", "pannalum", "pannirukaanga", "kattinen", "kuduthaanga",
    "kuduthaan", "kudukka", "kekuraan", "kekkuraan", "illana", "illama", "poitaru", "poyittaru", "solli", "sollitu",
    "sollraanga", "sollanum", "onnum", "onnume", "pochu", "poche", "thirumbi", "mattum", "mathathu", "matha", "ellam",
    "ellaam", "thadava", "thanni", "ketta", "kooda", "nu", "ku", "pathi", "pesi", "vaikala", "edukala", "tharala",
    "varala", "aagala", "paththala", "vaanga", "enakku", "enga", "neenga", "avanga", "saaptu", "saapten",
    "anupitten", "kaatuthu", "kaatudhu", "maranthuttaaru", "irundhaanga", "irundhaaru", "vandhaaru", "aagiduchu",
    "aaripochu", "aarippochu", "vandhave", "varave", "innum", "rendu", "moonu", "ippo", "appo", "apram", "venum",
    "vendam", "theriyala", "mudiyala", "kammi", "adhigam", "athigam", "ah",
}
# Tamil verb endings in romanised form ("-aanga", "-inaaru", "-uchu"): rare at the end of English words.
TANGLISH_SUFFIX = re.compile(r"[a-z]{2,}(?:aanga|aangal|inaaru|inaar|ittaaru|ttaaru|uchu|ichu|aachu|pochu|nnen)$")

# Topic terms. Specific issue words weigh 1; generic food nouns weigh half, so "the chicken came an hour late"
# is about delivery, not food.
KEYWORDS: dict[str, list[str]] = {
    "delivery": [
        "deliver", "delivery", "late", "delay", "rider", "driver", "wrong order", "arrived", "on time", "took hours",
        "hour late", "never came", "not delivered", "missing item", "wait", "waited", "waiting", "hours", "hour",
        "minutes", "reached", "address", "late-a", "late ah", "varala", "aari", "டெலிவரி", "தாமத", "தவறான ஆர்டர்",
        "வரவில்லை", "காத்திருந்", "மணி நேரம்", "ரைடர்", "வந்து சேர", "mani neram", "street",
    ],
    "price": [
        "bill", "charge", "price", "expensive", "overcharg", "cost", "money", "rate", "kaasu", "value for money",
        "pricey", "gst", "rs", "rupees", "₹", "fee", "fees", "worth", "value", "portion", "quantity", "combo",
        "service charge", "amount", "விலை", "கட்டணம்", "பில்", "அதிக", "ரூபாய்", "ஜிஎஸ்டி", "சர்வீஸ் சார்ஜ்",
    ],
    "packaging": [
        "packag", "leak", "spill", "container", "box", "seal", "packing", "lid", "cover", "label", "spoon", "tissue",
        "cutlery", "melted", "crushed", "bag", "பேக்கிங்", "கசிவு", "பேக்", "கவர்", "பாக்ஸ்", "மூடி", "சிந்தி",
        "உருகி", "நசுங்கி",
    ],
    "staff": [
        "staff", "waiter", "waitress", "rude", "behaviour", "behavior", "manager", "service", "attitude", "shouted",
        "cashier", "hostess", "server", "security", "guard", "watchman", "receptionist", "ignored",
        "arrogant", "nadandhuk", "thittinaanga", "thittunanga", "ஊழியர்", "பணியாளர்", "மரியாதை", "சர்வர்",
        "காசாளர்", "பரிமாறி", "வாட்ச்மேன்", "மேலாளர்", "போன் எடுக்க",
    ],
    "app": [
        "app", "payment", "coupon", "website", "login", "crash", "otp", "upi", "checkout", "promo code", "tracking",
        "online", "offer", "update", "cancel", "notification", "ஆப்", "செயலி", "பணம் செலுத்த", "செக்அவுட்",
        "ஆஃபர்", "அப்டேட்", "ரத்து", "ரேட்டிங்",
    ],
    "food_quality": [
        "taste", "tasty", "food", "cold", "stale", "salt", "spicy", "biryani", "dosa", "idli", "chicken", "curry",
        "delicious", "fresh", "saapta", "saapadu", "sapadu", "oily", "undercooked", "parotta", "meals", "bland",
        "soggy", "burnt", "hard", "rubber", "sweet", "crispy", "karugi", "சாப்பாடு", "சுவை", "உணவு", "பிரியாணி",
        "தோசை", "உப்பு", "காரம்", "இட்லி",
    ],
}
GENERIC_FOOD = {"food", "biryani", "dosa", "idli", "chicken", "curry", "saapta", "saapadu", "sapadu", "parotta",
                "meals", "சாப்பாடு", "உணவு", "பிரியாணி", "தோசை", "இட்லி"}
# People in the room: naming one makes the review about staff (praise for the chef is about the food).
STAFF_ROLES = {"waiter", "waitress", "cashier", "hostess", "server", "security", "guard", "watchman", "manager",
               "receptionist", "சர்வர்", "காசாளர்", "பரிமாறி", "வாட்ச்மேன்", "மேலாளர்"}
PRIORITY = ["delivery", "price", "packaging", "staff", "app", "food_quality"]

POSITIVE = [
    "good", "great", "tasty", "delicious", "excellent", "loved", "love", "amazing", "superb", "awesome", "fresh",
    "semma", "nalla", "super", "perfect", "best", "on time", "friendly", "polite", "worth", "recommend", "lovely",
    "nice", "kind", "helpful", "crispy", "soft", "vera level", "pasama", "piping hot", "hot ah", "came hot",
    "சுவையாக", "அருமை", "நன்றாக", "சூப்பர்", "நல்ல", "அன்பாக", "மென்மையாக", "தகுந்த", "சிறப்பாக",
]
NEGATIVE = [
    "bad", "worst", "late", "cold", "rude", "wrong", "extra charge", "vomit", "sick", "stale", "poor",
    "disappoint", "never", "mosam", "kevalam", "terrible", "awful", "leak", "spill", "overcharg", "missing",
    "not good", "illa", "hair", "insect", "refund", "expensive", "delay", "crash", "failed", "raw", "burnt",
    "ignored", "arrogant", "soggy", "tiny", "dishonest", "not worth", "forgot", "damaged", "broken", "torn",
    "waste", "kammi", "varala",
    "மோசம்", "தாமத", "குளிர்ந்து", "இல்லை", "வாந்தி", "அதிக", "கசிவு", "உடைந்து", "சிந்தி", "காணவில்லை",
    "வரவில்லை", "எரிச்சல்",
]

ROLES = [
    ("delivery partner", DELIVERY_PERSON),
    ("manager", ["manager", "மேலாளர்", "மேனேஜர்"]),
    ("cashier", ["cashier", "காசாளர்"]),
    ("security guard", ["security", "guard", "watchman", "வாட்ச்மேன்"]),
    ("waiter", ["waiter", "waitress", "server", "சர்வர்", "பரிமாறி"]),
    ("chef", ["chef"]),
]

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


def _has(text: str, words: list[str]) -> int:
    """Count keywords present; Latin keywords must start at a word boundary (so 'late' ≠ 'chocolate')."""
    return count(text, words)


def detect_language(text: str) -> str:
    letters = [c for c in text if c.isalpha()]
    tamil = len(TAMIL.findall(text))
    if letters and tamil / len(letters) >= 0.3:
        return "Tamil"
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    lowered = f" {text.lower()} "
    hits = len(tokens & TANGLISH) + sum(1 for w in TANGLISH if " " in w and w in lowered)
    hits += sum(1 for tok in tokens if TANGLISH_SUFFIX.search(tok))
    return "Tanglish" if hits >= 1 else "English"


def urgent_signal(text: str) -> str | None:
    """Name of the HIGH-urgency group (illness, safety, spoiled, hygiene, tampered, wrong_order, abuse,
    escalation) found in the review, if any. Used by the demo provider and by the safety net for every provider."""
    found = high_signal(text)
    return found.group if found else None


def _strip(text: str, phrases: list[str]) -> tuple[str, int]:
    hits = 0
    for p in phrases:
        text, n = pattern(p).subn(" ", text)
        hits += 1 if n else 0
    return text, hits


def _sentiment(lowered: str, rating: int) -> str:
    text, negated = _strip(lowered, NEGATED_NEGATIVE)  # "not bad at all" is praise, not a complaint
    pos, neg = count(text, POSITIVE) + negated, count(text, NEGATIVE)
    hedge = count(text, NEUTRAL_HEDGE)
    if rating <= 2:
        return "negative"
    if rating == 3:
        if (pos and neg) or (hedge and not neg):
            return "neutral"  # balanced praise and complaint, or "average"
        return "negative" if neg > pos else "positive" if pos > neg else "neutral"
    if pos or not neg:
        return "positive"  # mild criticism inside clear praise stays positive
    return "negative"


def _category(lowered: str, sentiment: str) -> tuple[str, float]:
    """Topic and its score. Weighted terms; the complaint after "but"/"aana"/"ஆனால்" (or the clause asking for an
    improvement) counts more; in plain praise the first subject mentioned is the main one."""
    text, compounds = _strip(lowered, PRICE_COMPOUNDS)
    cut = min((text.find(c) for c in CONTRAST if c in text), default=-1)
    clauses = [m.span() for m in re.finditer(r"[^,.!?;]+", text)]
    suggest = [span for span in clauses if count(text[span[0]:span[1]], SUGGESTION)]
    scores: dict[str, float] = {"price": 2.0 * compounds}
    starts: dict[str, int] = {}
    for cat, words in KEYWORDS.items():
        total = scores.get(cat, 0.0)
        for w in words:
            m = pattern(w).search(text)
            if not m:
                continue
            weight = 0.5 if (cat == "food_quality" and w in GENERIC_FOOD) else 1.5 if w in STAFF_ROLES else 1.0
            if cut >= 0 and sentiment != "positive" and m.start() > cut:
                weight += 1.0
            if any(a <= m.start() < b for a, b in suggest):
                weight += 2.0
            total += weight
            starts[cat] = min(starts.get(cat, m.start()), m.start())
        scores[cat] = total
    if sentiment == "positive" and not suggest:
        mentioned = [c for c in PRIORITY if scores[c] > 0 and c in starts]
        if mentioned:
            best = min(mentioned, key=lambda c: (starts[c], PRIORITY.index(c)))
            return best, scores[best]
    best = max(PRIORITY, key=lambda c: (scores[c], -starts.get(c, 10**6), -PRIORITY.index(c)))
    return (best, scores[best]) if scores[best] > 0 else ("food_quality", 0.0)


def _role(lowered: str) -> str:
    return next((name for name, words in ROLES if first(lowered, words)), "staff")


def _the(text: str) -> str:
    d = dish(text)
    return f"the {d}" if d else "the food"


def _high_summary(signal: Signal, text: str, lowered: str) -> str:
    g, phrase = signal.group, signal.phrase
    if g == "safety":
        return f"Customer found {phrase} in {_the(text)}."
    if g == "illness":
        return f"Customer reported {phrase} after eating {_the(text)}."
    if g == "spoiled":
        return f"Customer reported that {_the(text)} was {phrase}."
    if g == "hygiene":
        return f"Customer reported {phrase}."
    if g == "tampered":
        return f"Customer reported that {phrase}."
    if g == "wrong_order":
        return f"Customer {phrase}." if phrase.startswith("received") else f"Customer reported that {phrase}."
    if g == "abuse":
        return f"Customer reported {phrase} by the {_role(lowered)}."
    wants = []
    if count(lowered, ["refund", "money back", "திருப்பி", "thirupi"]):
        wants.append("is demanding a refund")
    if phrase != "a refund":
        wants.append(f"is threatening {phrase}")
    return "Customer " + " and ".join(wants or ["is escalating the complaint"]) + "."


def _summary(category: str, sentiment: str, text: str, lowered: str, low_taste: bool) -> str:
    d = dish(text)
    if sentiment == "negative":
        if category == "delivery":
            if count(lowered, ["missing", "காணவில்லை", "வரவில்லை", "varala"]) and first(lowered, SIDE_ITEM):
                return f"Customer reported that the {d or 'side item'} was missing from the order."
            waited = count(lowered, ["hour", "hours", "minutes", "wait", "மணி நேரம்", "காத்திரு", "mani neram"])
            cold = count(lowered, ["cold", "soggy", "aari", "குளிர்ந்"])
            if waited:
                tail = ", and the food arrived cold." if cold else "."
                return "Customer reported a long wait and a late delivery" + tail
            return "Customer reported a late or poor delivery."
        if category == "price":
            if count(lowered, ["twice", "two times", "double", "duplicate", "இரண்டு முறை", "rendu thadava"]):
                return "Customer reported being charged twice on the bill."
            if count(lowered, ["extra", "கூடுதல", "adhika", "additional", "hidden"]):
                return "Customer reported an extra charge on the bill."
            return "Customer felt the price was too high for what they received."
        if category == "packaging":
            if count(lowered, ["leak", "spill", "கசிவு", "சிந்தி", "ottirundh"]):
                return f"Customer reported that the {d or 'food'} leaked or spilled in the packaging."
            return "Customer reported damaged or incomplete packaging."
        if category == "staff":
            return f"Customer reported rude or unhelpful behaviour from the {_role(lowered)}."
        if category == "app":
            if count(lowered, ["payment", "paid", "money", "deduct", "பணம்", "kaasu", "charged"]):
                return "Customer reported a payment problem with the ordering app."
            return "Customer had trouble using the ordering app."
        if low_taste:
            return f"Customer felt {_the(text)} was not to their taste."
        return f"Customer was unhappy with the taste or quality of {_the(text)}."
    if sentiment == "neutral":
        if category == "price":
            return "Customer liked the food but felt the price was high."
        if category == "delivery" and first(lowered, SIDE_ITEM):
            return f"Customer reported that the {d or 'side item'} was missing, otherwise the order was fine."
        return {
            "food_quality": f"Customer found {_the(text)} acceptable but not memorable.",
            "delivery": "Customer had mixed feelings about the delivery.",
            "packaging": "Customer commented on the packaging.",
            "staff": "Customer commented on the staff service.",
            "app": "Customer commented on the ordering app.",
        }.get(category, "Customer shared mixed feedback.")
    return {
        "food_quality": f"Customer enjoyed {_the(text)}.",
        "delivery": "Customer was pleased with the quick delivery.",
        "price": "Customer felt the food was good value for money.",
        "staff": "Customer praised the friendly staff.",
        "packaging": "Customer liked the neat packaging.",
        "app": "Customer found the ordering app easy to use.",
    }[category]


def classify_text(text: str, rating: int) -> ReviewAnalysis:
    lowered = f" {text.lower()} "
    language = detect_language(text)
    sentiment = _sentiment(lowered, rating)
    category, topic_score = _category(lowered, sentiment)
    signal = high_signal(text)
    low_taste = False
    if signal:
        # An escalation takes the topic it is about; a bare refund demand is a price issue (label policy).
        topic = signal.category or (category if topic_score >= 1.0 else "price")
        urgency, sentiment, category = "high", "negative", topic
        summary = _high_summary(signal, text, lowered)
    else:
        # Label policy: taste preferences ("too sweet", "oily") are low urgency even when the review is negative.
        low_taste = (sentiment == "negative" and category == "food_quality" and bool(first(lowered, TASTE_PREFERENCE))
                     and not first(lowered, INEDIBLE))
        actionable = sentiment == "neutral" and bool(first(lowered, ACTIONABLE))
        urgency = "medium" if (sentiment == "negative" and not low_taste) or actionable else "low"
        summary = _summary(category, sentiment, text, lowered, low_taste)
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
