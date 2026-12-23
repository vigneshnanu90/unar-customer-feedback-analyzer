"""Policy-derived multilingual signals for the demo classifier and the urgency safety net.

Every group follows one line of the label policy in docs/ai-evaluation.md (what makes a review HIGH urgency, which
topic owns it, what counts as a taste preference). Terms are concepts in English, Tamil script and romanised Tamil
(Tanglish), each with the plain-English phrase a summary should use. They are written from the policy, not copied
from evaluation cases, and they are deliberately conservative: a signal raises urgency, so a false match costs a
reviewer's attention while a miss can leave a food-safety complaint unread.

Matching rules: Latin terms must start at a word boundary ("late" does not match "chocolate"); Tamil terms match as
substrings, because Tamil inflects by suffix (கெட்டுப்போ matches கெட்டுப்போன, கெட்டுப்போயிருந்தது).
"""

import re
from dataclasses import dataclass

TAMIL = re.compile(r"[\u0B80-\u0BFF]")
VIRAMA = "\u0bcd"
_PATTERNS: dict[str, re.Pattern[str]] = {}
# Short Latin terms that must also end at a word boundary ("rat" must not match "rating").
WHOLE_WORDS = {
    "app",
    "otp",
    "upi",
    "gst",
    "rate",
    "raw",
    "box",
    "lid",
    "pa",
    "da",
    "la",
    "best",
    "love",
    "rat",
    "rats",
    "sick",
    "ill",
    "nu",
    "ku",
    "court",
    "fee",
    "bag",
    "egg",
    "fish",
    "meat",
    "wire",
    "hit",
    "rs",
    "veg",
    "tea",
    "ok",
    "okay",
    "cash",
    "card",
    "bill",
    "hospital",
    "rash",
}


def pattern(word: str) -> re.Pattern[str]:
    word = word.strip()
    if word not in _PATTERNS:
        if TAMIL.search(word):
            # Tamil drops the final virama before a suffix (சாம்பார் -> சாம்பாரில்), so match the stem; very short
            # words keep it, or ஆப் (app) would match ஆபத்து (danger).
            stem = word[:-1] if word.endswith(VIRAMA) and len(word) > 3 else word
            _PATTERNS[word] = re.compile(re.escape(stem))
        else:
            tail = r"(?![a-z])" if word in WHOLE_WORDS else ""
            _PATTERNS[word] = re.compile(r"(?<![a-z])" + re.escape(word) + tail)
    return _PATTERNS[word]


def first(text: str, words: dict[str, str] | list[str]) -> tuple[int, str] | None:
    """Earliest match as (position, term), or None. `text` must already be lower-cased."""
    best: tuple[int, str] | None = None
    for w in words:
        m = pattern(w).search(text)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), w)
    return best


def count(text: str, words: list[str] | dict[str, str]) -> int:
    return sum(1 for w in words if pattern(w).search(text))


# --- HIGH urgency (label policy: "High") ------------------------------------------------------------------------

FOREIGN_OBJECT = {  # "a foreign object"
    "glass piece": "glass",
    "piece of glass": "glass",
    "glass in": "glass",
    "broken glass": "glass",
    "shard": "glass",
    "கண்ணாடித் துண்டு": "glass",
    "கண்ணாடி துண்டு": "glass",
    "கண்ணாடித்துண்டு": "glass",
    "kannadi piece": "glass",
    "kannadi thundu": "glass",
    "plastic piece": "a piece of plastic",
    "piece of plastic": "a piece of plastic",
    "plastic in": "plastic",
    "பிளாஸ்டிக் துண்டு": "a piece of plastic",
    "hair in": "a hair",
    "a hair": "a hair",
    "strand of hair": "a hair",
    "hair strand": "a hair",
    "தலைமுடி": "a hair",
    "முடி இருந்த": "a hair",
    "mudi irundh": "a hair",
    "mudi irunth": "a hair",
    "insect": "an insect",
    "பூச்சி": "an insect",
    "poochi": "an insect",
    "cockroach": "a cockroach",
    "கரப்பான்": "a cockroach",
    "karappan": "a cockroach",
    "worm": "a worm",
    "புழு": "a worm",
    "puzhu": "a worm",
    "lizard": "a lizard",
    "பல்லி": "a lizard",
    "housefly": "a fly",
    "a fly in": "a fly",
    "dead fly": "a fly",
    "stone in": "a stone",
    "small stone": "a stone",
    "கல் இருந்த": "a stone",
    "steel wool": "steel wool",
    "steel wire": "a piece of wire",
    "wire piece": "a piece of wire",
    "piece of wire": "a piece of wire",
    "கம்பி": "a piece of wire",
    "kambi": "a piece of wire",
    "metal piece": "a piece of metal",
    "piece of metal": "a piece of metal",
    "bandage": "a bandage",
    "band-aid": "a bandage",
    "foreign object": "a foreign object",
    "foreign body": "a foreign object",
}
ILLNESS = {  # "illness or an allergic reaction after eating"
    "vomit": "vomiting",
    "threw up": "vomiting",
    "throwing up": "vomiting",
    "வாந்தி": "vomiting",
    "vaanthi": "vomiting",
    "vanthi": "vomiting",
    "food poison": "food poisoning",
    "diarrh": "diarrhoea",
    "loose motion": "diarrhoea",
    "வயிற்றுப்போக்கு": "diarrhoea",
    "stomach upset": "a stomach upset",
    "upset stomach": "a stomach upset",
    "stomach has been upset": "a stomach upset", "stomach is upset": "a stomach upset",
    "stomach was upset": "a stomach upset", "stomach problem": "a stomach upset",
    "stomach pain": "stomach pain",
    "stomach ache": "stomach pain",
    "stomachache": "stomach pain",
    "வயிற்று வலி": "stomach pain",
    "வயிறு சரியில்லை": "a stomach upset",
    "வயிற்று": "a stomach upset",
    "vayiru sari illa": "a stomach upset",
    "vayiru vali": "stomach pain",
    "vayitru vali": "stomach pain",
    "allerg": "an allergic reaction",
    "hives": "an allergic reaction",
    "rash": "an allergic reaction",
    "ஒவ்வாமை": "an allergic reaction",
    "fever": "a fever",
    "காய்ச்சல்": "a fever",
    "kaichal": "a fever",
    "hospital": "a hospital visit",
    "மருத்துவமனை": "a hospital visit",
    "nausea": "nausea",
    "nauseous": "nausea",
    "unwell": "feeling unwell",
    "fell sick": "feeling unwell",
    "got sick": "feeling unwell",
    "sick": "feeling unwell",
    "உடல்நலம்": "feeling unwell",
}
RAW_OR_SPOILED = {  # "spoiled or raw food"
    "raw": "raw",
    "undercooked": "undercooked",
    "under cooked": "undercooked",
    "half cooked": "undercooked",
    "half-cooked": "undercooked",
    "not cooked": "undercooked",
    "uncooked": "undercooked",
    "pink inside": "undercooked",
    "was pink": "undercooked",
    "பச்சையாக": "raw",
    "வேகவில்லை": "undercooked",
    "வேகாத": "undercooked",
    "pachaiya": "raw",
    "pachaya": "raw",
    "vegala": "undercooked",
    "vegave illa": "undercooked",
    "spoiled": "spoiled",
    "spoilt": "spoiled",
    "rotten": "spoiled",
    "gone off": "spoiled",
    "smelled off": "spoiled",
    "smelt off": "spoiled",
    "smells off": "spoiled",
    "smelling off": "spoiled",
    "foul smell": "spoiled",
    "bad smell": "spoiled",
    "stinking": "spoiled",
    "fungus": "mouldy",
    "mould": "mouldy",
    "moldy": "mouldy",
    "expired": "expired",
    "gone sour": "spoiled",
    "turned sour": "spoiled",
    "கெட்டுப்போ": "spoiled",
    "கெட்டுப் போ": "spoiled",
    "புளித்து": "spoiled",
    "நாற்ற": "spoiled",
    "கெட்ட வாசனை": "spoiled",
    "பூஞ்சை": "mouldy",
    "kettu poch": "spoiled",
    "kettu pona": "spoiled",
    "kettupoch": "spoiled",
    "pulichu poch": "spoiled",
    "pulichi poch": "spoiled",
    "smell adich": "spoiled",
    "naaththam": "spoiled",
}
HYGIENE = {  # "a hygiene failure that affects food"; phrases complete "Customer reported ..."
    "without gloves": "staff handling food without gloves",
    "no gloves": "staff handling food without gloves",
    "bare hands": "staff handling food with bare hands",
    "bare-handed": "staff handling food with bare hands",
    "dirty hands": "staff handling food with dirty hands",
    "unhygienic": "unhygienic food handling",
    "unhygenic": "unhygienic food handling",
    "dirty kitchen": "a dirty kitchen",
    "filthy kitchen": "a dirty kitchen",
    "rat in": "a rat near the food",
    "rats in": "rats near the food",
    "கையுறை இல்லாமல்": "staff handling food without gloves",
    "அசுத்தமான": "unhygienic food handling",
    "glove illama": "staff handling food without gloves",
    "gloves illama": "staff handling food without gloves",
}
TAMPERED = {  # "tampered packaging": a seal or sticker broken, or the parcel opened by someone
    "tamper": "the parcel looked tampered with",
}
SEAL_OBJECTS = ["seal", "sticker", "staple", "சீல்", "ஸ்டிக்கர்"]
SEAL_BROKEN = [
    "torn",
    "broken",
    "open",
    "removed",
    "tampered",
    "missing",
    "கிழி",
    "உடை",
    "திற",
    "odanj",
    "odainj",
    "kizhinj",
    "kizhinch",
]
OPENED_BY_SOMEONE = (["someone", "somebody", "yaaro", "யாரோ"], ["open", "திற"])
PARCEL_OPENED = [
    "already opened",
    "was opened",
    "came open",
    "parcel open",
    "package open",
    "packet open",
    "திறக்கப்பட்டிருந்த",
    "ஏற்கனவே திற",
]
NOT_RECEIVED = {  # "an order not received"
    "never came": "the order never arrived",
    "never arrived": "the order never arrived",
    "never reached": "the order never arrived",
    "nothing reached": "the order never arrived",
    "nothing ever reached": "the order never arrived",
    "not received": "the order never arrived",
    "didn't receive": "the order never arrived",
    "did not receive": "the order never arrived",
    "never delivered": "the order never arrived",
    "not delivered": "the order never arrived",
    "didn't arrive": "the order never arrived",
    "did not arrive": "the order never arrived",
    "வரவே இல்லை": "the order never arrived",
    "வந்து சேரவில்லை": "the order never arrived",
    "varave illa": "the order never arrived",
    "vandhave illa": "the order never arrived",
    "vanthave illa": "the order never arrived",
}
# A missing side item is medium, not high ("The raita was missing"): these markers veto NOT_RECEIVED.
SIDE_ITEM = [
    "only the",
    "just the",
    "mattum",
    "மட்டும்",
    "drink",
    "juice",
    "raita",
    "chutney",
    "papad",
    "pickle",
    "dessert",
    "water bottle",
    "coke",
    "side dish",
    "பானம்",
    "ரைத்தா",
    "சட்னி",
    "ஜூஸ்",
    "அப்பளம்",
    "ஊறுகாய்",
]
# "varave illa" ("never came") about an OTP, a call or a waiter is not an undelivered order.
NOT_ORDER_SUBJECT = ["otp", "sms", "message", "call", "waiter", "server", "staff", "reply", "notification", "email",
                     "refund", "ஓடிபி", "அழைப்பு"]
WRONG_ORDER = {"wrong order": "received the wrong order", "wrong item": "received the wrong item",
               "wrong food": "received the wrong food", "wrong dish": "received the wrong dish",
               "தவறான ஆர்டர்": "received the wrong order", "தவறான உணவு": "received the wrong food"}
CANCELLED = ["cancel", "ரத்து"]
MAIN_ITEM = [
    "main dish",
    "main course",
    "main item",
    "half the food",
    "half the order",
    "half of the order",
    "பாதி உணவு",
    "பாதி ஆர்டர்",
]
MISSING = ["missing", "not there", "never came", "காணவில்லை", "varave illa", "vandhave illa", "illa"]
VEGETARIAN = [
    "vegetarian",
    "pure veg",
    "veg order",
    "ordered veg",
    "veg biryani",
    "veg thali",
    "veg meals",
    "jain",
    "சைவ",
    "saivam",
    "don't eat egg",
    "do not eat egg",
    "சாப்பிடுவதில்லை",
]
MEAT = {
    "chicken": "chicken",
    "mutton": "mutton",
    "meat": "meat",
    "egg": "egg",
    "fish": "fish",
    "non-veg": "meat",
    "nonveg": "meat",
    "prawn": "prawns",
    "beef": "beef",
    "pork": "pork",
    "அசைவ": "meat",
    "கோழி": "chicken",
    "சிக்கன்": "chicken",
    "மட்டன்": "mutton",
    "முட்டை": "egg",
    "இறைச்சி": "meat",
    "மீன்": "fish",
}
RECEIVED_CUE = [
    "received",
    "got ",
    "came",
    "sent",
    "instead",
    "found",
    "there was",
    "but",
    "aana",
    "ஆனால்",
    "வந்தது",
    "anupp",
    "vandhuch",
    "vanthuch",
    "delivered",
]
ABUSE = {  # "abuse, threats, discrimination or physical contact"
    "abuse": "abusive behaviour",
    "abusive": "abusive behaviour",
    "harass": "harassment",
    "threat": "threats",
    "shouted at": "being shouted at",
    "shouting at": "being shouted at",
    "yelled at": "being shouted at",
    "shouted abuse": "abusive behaviour",
    "misbehav": "misbehaviour",
    "insult": "insults",
    "humiliat": "humiliation",
    "caste": "caste-based abuse",
    "jaathi": "caste-based abuse",
    "jathi": "caste-based abuse",
    "ஜாதி": "caste-based abuse",
    "சாதி": "caste-based abuse",
    "racist": "discriminatory remarks",
    "pushed me": "being pushed",
    "pushed my": "being pushed",
    "shoved": "being pushed",
    "slapped": "physical assault",
    "hit me": "physical assault",
    "hit us": "physical assault",
    "grabbed": "physical contact",
    "touched me": "physical contact",
    "thalli vitt": "being pushed",
    "தள்ளிவிட்ட": "being pushed",
    "தள்ளி விட்ட": "being pushed",
    "adikka": "a threat of violence",
    "adichaar": "physical assault",
    "adichaanga": "physical assault",
    "அடித்தா": "physical assault",
    "thittin": "verbal abuse",
    "thittun": "verbal abuse",
    "thitti": "verbal abuse",
    "mirattun": "threats",
    "mirattin": "threats",
    "kathunaar": "being shouted at",
    "kathunaru": "being shouted at",
    "kathunanga": "being shouted at",
    "kaththunanga": "being shouted at",
    "avamana": "humiliation",
    "kevalama pesi": "verbal abuse",
    "kevalama thitt": "verbal abuse",
    "திட்டின": "verbal abuse",
    "திட்டுன": "verbal abuse",
    "திட்டி": "verbal abuse",
    "மிரட்ட": "threats",
    "மிரட்டின": "threats",
    "அவமான": "humiliation",
    "கத்தினா": "being shouted at",
    "கத்தின": "being shouted at",
    "கேவலமாகப் பே": "verbal abuse",
    "கேவலமாக பே": "verbal abuse",
    "demanded extra": "a delivery partner demanding extra money",
    "demanding extra": "a delivery partner demanding extra money",
    "demanded money": "a delivery partner demanding extra money",
}
ESCALATION = {  # "an explicit refund demand, or a threat of legal or regulatory escalation"
    "refund": "a refund",
    "money back": "a refund",
    "chargeback": "a chargeback",
    "consumer forum": "a consumer forum complaint",
    "consumer court": "a consumer court complaint",
    "legal action": "legal action",
    "legal": "legal action",
    "lawyer": "legal action",
    "fssai": "a food safety complaint",
    "food safety department": "a food safety complaint",
    "police": "a police complaint",
    "filing a complaint": "a formal complaint",
    "file a complaint": "a formal complaint",
    "lodge a complaint": "a formal complaint",
    "complaint against": "a formal complaint",
    "புகார் அளி": "a formal complaint",
    "புகார் செய்வேன்": "a formal complaint",
    "complaint kuduppen": "a formal complaint",
    "நுகர்வோர்": "a consumer court complaint",
    "நீதிமன்ற": "a consumer court complaint",
    "உணவு பாதுகாப்பு": "a food safety complaint",
    "திருப்பித் தா": "a refund",
    "திருப்பி தா": "a refund",
    "பணத்தைத் திருப்பி": "a refund",
    "காவல்": "a police complaint",
    "court": "a consumer court complaint",
    "panam thirupi": "a refund",
    "kaasu thirupi": "a refund",
}
ESCALATION_VETO = ["food court"]
SICK_VETO = ["sick of", "sick and tired"]
DELIVERY_PERSON = [
    "rider",
    "delivery boy",
    "delivery guy",
    "delivery man",
    "delivery partner",
    "delivery person",
    "delivery executive",
    "delivery anna",
    "driver",
    "ரைடர்",
    "டெலிவரி",
]


@dataclass(frozen=True)
class Signal:
    """A HIGH-urgency finding: the policy group, the topic it implies and the English phrase for the summary."""

    group: str
    category: str
    phrase: str


def _veto(text: str, words: list[str]) -> bool:
    return any(w in text for w in words)


def high_signal(text: str) -> Signal | None:
    """The HIGH-urgency signal in a review, or None. `text` is the raw review; matching is case-insensitive."""
    t = f" {text.lower()} "
    hit = first(t, FOREIGN_OBJECT)
    if hit:
        return Signal("safety", "food_quality", FOREIGN_OBJECT[hit[1]])
    hit = first(t, ILLNESS)
    if hit and not (hit[1] == "sick" and _veto(t, SICK_VETO)):
        return Signal("illness", "food_quality", ILLNESS[hit[1]])
    hit = first(t, RAW_OR_SPOILED)
    if hit:
        return Signal("spoiled", "food_quality", RAW_OR_SPOILED[hit[1]])
    hit = first(t, HYGIENE)
    if not hit and first(t, ["dirty", "அழுக்கு", "azhukku"]) and first(t, ["kitchen", "சமையலறை"]):
        hit = (0, "dirty kitchen")
    if hit:
        return Signal("hygiene", "food_quality", HYGIENE[hit[1]])
    if (
        first(t, TAMPERED)
        or (first(t, SEAL_OBJECTS) and first(t, SEAL_BROKEN))
        or (first(t, OPENED_BY_SOMEONE[0]) and first(t, OPENED_BY_SOMEONE[1]))
        or first(t, PARCEL_OPENED)
    ):
        return Signal("tampered", "packaging", "the parcel had been opened or its seal was broken")
    meat = first(t, MEAT)
    if meat and first(t, VEGETARIAN) and first(t, RECEIVED_CUE):
        return Signal("wrong_order", "delivery", f"received {MEAT[meat[1]]} in a vegetarian order")
    if first(t, MAIN_ITEM) and first(t, MISSING):
        return Signal("wrong_order", "delivery", "the main part of the order was missing")
    if first(t, NOT_RECEIVED) and not first(t, SIDE_ITEM) and not first(t, NOT_ORDER_SUBJECT):
        return Signal("wrong_order", "delivery", "the order never arrived")
    if first(t, DELIVERY_PERSON) and first(t, CANCELLED):
        return Signal("wrong_order", "delivery", "the delivery partner cancelled the order on the way")
    hit = first(t, WRONG_ORDER)
    if hit:
        return Signal("wrong_order", "delivery", WRONG_ORDER[hit[1]])
    if first(t, DELIVERY_PERSON) and first(t, EXTRA_MONEY) and first(t, DEMANDED):
        # Policy: a rider holding the order back for extra money is extortion (abuse), not a price complaint.
        return Signal("abuse", "delivery", "a demand for extra money to hand over the order")
    hit = first(t, ABUSE)
    if hit:
        category = "delivery" if first(t, DELIVERY_PERSON) else "staff"
        return Signal("abuse", category, ABUSE[hit[1]])
    hit = first(t, ESCALATION)
    if hit and not _veto(t, ESCALATION_VETO):
        # The topic is what the escalation is about; the classifier fills it in (a bare refund demand is price).
        food_safety = any(ESCALATION[w] == "a food safety complaint" and pattern(w).search(t) for w in ESCALATION)
        category = "food_quality" if food_safety else ""
        return Signal("escalation", category, ESCALATION[hit[1]])
    return None


# --- Taste preferences (label policy: "Low: praise, taste preferences, minor inconveniences") --------------------

TASTE_PREFERENCE = [
    "too sweet",
    "too spicy",
    "too salty",
    "too much salt",
    "too much sugar",
    "too oily",
    "oily",
    "bland",
    "less salt",
    "more salt",
    "not spicy enough",
    "too sour",
    "mushy",
    "less sugar",
    "காரமாக",
    "காரம்",
    "உப்பு அதிக",
    "உப்பு கம்மி",
    "இனிப்பு அதிக",
    "எண்ணெய்",
    "குழைந்து",
    "ennai romba",
    "kaaram",
    "uppu",
    "kammi",
]

# Extortion: extra money + a demand verb, with a delivery person in the review.
EXTRA_MONEY = ["extra 1", "extra 2", "extra 3", "extra 4", "extra 5", "extra 6", "extra 7", "extra 8", "extra 9",
               "extra money", "extra cash", "extra kaasu", "extra rupees", "கூடுதல் பணம்", "கூடுதலாகப் பணம்"]
DEMANDED = ["demanded", "asked for", "asking for", "kekuraan", "kekuraar", "kettaan", "kettaru", "kettaar", "ketkiraar",
            "kekkuraan", "கேட்டார்", "கேட்கிறார்", "கேட்டான்"]

# Too strong to be a preference: the customer could not eat it (label policy: an actionable complaint is medium).
INEDIBLE = ["couldn't eat", "could not eat", "can't eat", "cannot eat", "inedible", "saapdave mudiyala",
            "saapida mudiyala", "சாப்பிட முடியவில்லை"]
# An actionable complaint keeps a mixed (neutral) review at medium urgency: a billing error, a missing item, a leak.
ACTIONABLE = ["extra charge", "overcharg", "charged twice", "missing", "leak", "spill", "rude", "wrong",
              "காணவில்லை", "வரவில்லை", "கூடுதல்", "சிந்தி", "கசிவு", "extra"]

# --- Negation and hedges (label policy: negation is resolved; "not bad at all" is positive) ---------------------

NEGATED_NEGATIVE = [
    "not bad",
    "nothing wrong",
    "no complaints",
    "no complaint",
    "not disappointed",
    "never late",
    "never disappoint",
    "leak-proof",
    "leakproof",
    "leak proof",
    "mosam illa",
    "mosamilla",
    "மோசமில்லை",
    "மோசம் இல்லை",
    "கெட்டது என்று சொல்ல மாட்டேன்",
    "kettadhu illa",
]
NEUTRAL_HEDGE = [
    "average",
    "okay",
    "ok",
    "so-so",
    "nothing special",
    "nothing memorable",
    "paravalla",
    "paravaillai",
    "பரவாயில்லை",
    "சுமார்",
    "sumaar",
    "sumar",
]
# "Delivery charge" is about price, not delivery; these compounds count for price.
PRICE_COMPOUNDS = ["delivery charge", "delivery fee", "free delivery", "packing charge", "packaging charge",
                   "small order fee", "small cart fee", "service charge", "convenience fee"]
SUGGESTION = ["improve", "could be better", "should be better", "work on"]
CONTRAST = [" but ", " aana ", "ஆனால்", "ஆனா ", " however", " though", " although"]

# --- Dishes and objects named in summaries (romanised to plain English) ----------------------------------------

DISHES = {
    "biryani": "biryani",
    "பிரியாணி": "biryani",
    "dosa": "dosa",
    "dosai": "dosa",
    "தோசை": "dosa",
    "idli": "idli",
    "இட்லி": "idli",
    "sambar": "sambar",
    "சாம்பார்": "sambar",
    "parotta": "parotta",
    "பரோட்டா": "parotta",
    "curd rice": "curd rice",
    "thayir saadham": "curd rice",
    "thayir sadam": "curd rice",
    "தயிர் சாதம்": "curd rice",
    "rasam": "rasam",
    "ரசம்": "rasam",
    "fish curry": "fish curry",
    "fish fry": "fish fry",
    "மீன்": "fish",
    "fish": "fish",
    "chicken": "chicken",
    "கோழி": "chicken",
    "சிக்கன்": "chicken",
    "mutton": "mutton",
    "மட்டன்": "mutton",
    "paneer": "paneer",
    "vada": "vada",
    "vadai": "vada",
    "வடை": "vada",
    "noodles": "noodles",
    "நூடுல்ஸ்": "noodles",
    "fried rice": "fried rice",
    "payasam": "payasam",
    "பாயசம்": "payasam",
    "ice cream": "ice cream",
    "ஐஸ்கிரீம்": "ice cream",
    "coffee": "coffee",
    "காபி": "coffee",
    "tea": "tea",
    "chutney": "chutney",
    "சட்னி": "chutney",
    "raita": "raita",
    "ரைத்தா": "raita",
    "thali": "thali",
    "meals": "meals",
    "kootu": "kootu",
    "குழம்பு": "gravy",
    "kuzhambu": "gravy",
    "gravy": "gravy",
    "curry": "curry",
    "lassi": "lassi",
    "pongal": "pongal",
    "பொங்கல்": "pongal",
    "upma": "upma",
    "poori": "poori",
}


def dish(text: str) -> str | None:
    hit = first(f" {text.lower()} ", DISHES)
    return DISHES[hit[1]] if hit else None
