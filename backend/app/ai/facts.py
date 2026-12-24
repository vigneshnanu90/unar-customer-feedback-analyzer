"""What a review states about contamination, food state and refunds, read clause by clause, and the summaries
that contradict it.

Deterministic and deliberately conservative: it recognises a small vocabulary in English, Tamil script and
Tanglish, and it only judges a summary on facts it can read in the review. A summary is rejected when it states
the opposite of what the review says, never because a word is unfamiliar. It is a safety net, not a proof that a
summary is faithful; complex meaning is left to human review (`docs/human-review.md`).
"""

import re
from dataclasses import dataclass

from app.ai.signals import REFUND_MENTION, TAMIL, first, refund_status

# Tamil letters, vowel signs and the virama: a Tamil word ends where none of these follows.
TA_END = r"(?![\u0B80-\u0BFF])"

# Foreign objects. Latin forms match whole words; Tamil forms list the case endings they may take, so முடி (hair)
# never matches முடியாது (cannot) and கல் (stone) never matches கல்யாணம் (wedding).
OBJECTS: dict[str, tuple[str, str]] = {  # class: (review pattern, summary pattern)
    "plastic": (r"(?<![a-z])plastic(?![a-z])|பிளாஸ்டிக்(?:கு|கை|கும்)?" + TA_END,
                r"\bplastic\b"),
    "glass": (r"(?<![a-z])(?:glass|kannadi)(?![a-z])|கண்ணாடி(?:த்)?(?:\s*துண்டு(?:கள்)?)?(?:யும்|யை)?" + TA_END,
              r"\bglass\b|\bshards?\b"),
    "hair": (r"(?<![a-z])(?:hairs?|mudi)(?![a-z])|(?:தலை)?முடி(?:கள்|யும்|யை)?" + TA_END,
             r"\bhairs?\b"),
    "stone": (r"(?<![a-z])(?:stones?|pebbles?|kal(?!\s*dosa))(?![a-z])|(?:கல்|கல்லு|கற்கள்|கல்லும்)" + TA_END,
              r"\bstones?\b|\bpebbles?\b"),
    "insect": (r"(?<![a-z])(?:insects?|bugs?|cockroach(?:es)?|worms?|poochi|karappan|puzhu)(?![a-z])"
               r"|(?:பூச்சி|கரப்பான்|புழு)(?:கள்|யும்|யை)?" + TA_END,
               r"\binsects?\b|\bbugs?\b|\bcockroach(?:es)?\b|\bworms?\b|\bflies\b"),
    "metal": (r"(?<![a-z])(?:metal|wire|kambi|steel wool)(?![a-z])|(?:உலோக(?:ம்|த்)|கம்பி|இரும்பு)" + TA_END,
              r"\bmetal\b|\bwire\b|\bsteel wool\b"),
}
_REVIEW_OBJECT = {k: re.compile(v[0]) for k, v in OBJECTS.items()}
_SUMMARY_OBJECT = {k: re.compile(v[1]) for k, v in OBJECTS.items()}

# Clauses end at punctuation and at contrast words; English "and" also separates facts in a summary.
REVIEW_CLAUSE = re.compile(r"[.;!?,]|(?<![a-z])(?:but|however|although|though|whereas|aana|anaa)(?![a-z])|ஆனால்|ஆனா(?=\s)")
SUMMARY_CLAUSE = re.compile(r"[.;!?,]|\b(?:but|however|although|though|whereas|while|and|yet)\b")

# A review clause denies an object with an English negator before it, or a Tamil or Tanglish one after it.
NEG_BEFORE = re.compile(r"(?<![a-z'])(?:no|not|never|without|zero|nothing|nor|free of|free from|wasn'?t|weren'?t|"
                        r"isn'?t|aren'?t|didn'?t|did not|don'?t|doesn'?t|hasn'?t|haven'?t|hadn'?t|none)(?![a-z])")
NEG_AFTER = re.compile(r"(?<![a-z])(?:illa|illai|illainga|illave|illaye|illa\s*nga|kidaiyathu|kidayathu|kedaiyathu|"
                       r"kedayathu|kidaiyadhu|kedaiyadhu|varala|kedaikala|kidaikala|onnum illa|edhuvum illa|"
                       r"not there|not found|none)(?![a-z])"
                       r"|இல்லை|இல்ல(?![\u0B80-\u0BFF])|இல்லவே|கிடையாது|காணப்படவில்லை|இருக்கவில்லை|வரவில்லை|"
                       r"கிடைக்கவில்லை|எதுவும்\s*இல்லை|வில்லை")
# "Cannot say there is no plastic", "I was afraid there might be plastic": neither a denial nor a report.
UNCERTAIN = re.compile(r"(?<![a-z])(?:can'?t say|cannot say|not sure|unsure|maybe|might|may have|whether|irukumo|"
                       r"irukkumo|irundhicho|solla mudiyadhu|solla mudiyaadhu|solla mudiyathu)(?![a-z])"
                       r"|என்று\s*சொல்ல\s*முடியாது|இருக்குமோ|தெரியவில்லை")
# Worry words make a clause uncertain only when it does not also say the object was found.
WORRY = re.compile(r"(?<![a-z])(?:bayandhen|bayanthen|bayama|worried|afraid|feared|doubt|sandhegam)(?![a-z])"
                   r"|பயந்த|சந்தேக")
FOUND = re.compile(r"(?<![a-z])(?:found|find|got|irundh\w*|irunth\w*|iruku|irukku|kedandh\w*|had|was in|were in)"
                   r"(?![a-z])|இருந்த|கிடந்த|இருக்கிறது")
PAST = re.compile(r"(?<![a-z])(?:last time|last order|last month|last week|previous(?:ly)?|earlier|pona thadava|"
                  r"pona dhadava|pona vaati|pona time|pona maasam|pona vaaram|munnadi)(?![a-z])"
                  r"|கடந்த\s*(?:முறை|மாதம்|வாரம்)|போன\s*(?:முறை|மாதம்|வாரம்)|முன்பு")
CURRENT = re.compile(r"(?<![a-z])(?:this time|indha time|intha time|indha thadava|intha thadava|indha vaati|now|ippo|"
                     r"today)(?![a-z])|இந்த\s*முறை|இப்போது|இன்று")
OTHER_PARTY = re.compile(r"(?<![a-z])(?:friend'?s?|someone else'?s?|another customer'?s?|nanban(?:oda)?|"
                         r"nanbanoda|avanga order|avan order)(?![a-z])|நண்ப")
# Words that may stand around a bare negation ("indha time illa", "but none this time").
FILLER = re.compile(r"(?<![a-z])(?:there|was|were|is|any|ah|eh|nga|it|thaan|dhaan|at all|this time|indha time|"
                    r"intha time|now|ippo|in the food|food la|in it)(?![a-z])|இந்த\s*முறை|இப்போது|அதுவும்")

STATUSES = ("affirmed", "denied", "uncertain", "past", "other")


@dataclass(frozen=True)
class Mention:
    cls: str
    status: str  # one of STATUSES


def _clauses(text: str, splitter: re.Pattern[str]) -> list[str]:
    return [c.strip() for c in splitter.split(text) if c and c.strip()]


def _denied(clause: str, start: int, end: int) -> bool:
    before = " ".join(clause[:start].split()[-3:])
    return bool(NEG_BEFORE.search(before) or NEG_AFTER.search(clause[end:]))


def _bare_negation(clause: str) -> bool:
    """A clause that is only a negation, perhaps with a time word: "indha time illa", "but none this time"."""
    rest = FILLER.sub(" ", NEG_AFTER.sub(" ", NEG_BEFORE.sub(" ", clause)))
    return bool(NEG_AFTER.search(clause) or NEG_BEFORE.search(clause)) and not re.search(r"\w", rest)


def review_mentions(review_text: str) -> list[Mention]:
    """Each foreign-object mention in the review with what the customer says about it."""
    out: list[Mention] = []
    previous: list[str] = []
    for clause in _clauses(review_text.lower(), REVIEW_CLAUSE):
        found = []
        for cls, rx in _REVIEW_OBJECT.items():
            m = rx.search(clause)
            if not m:
                continue
            found.append(cls)
            if UNCERTAIN.search(clause) or (WORRY.search(clause) and not FOUND.search(clause)):
                status = "uncertain"
            elif _denied(clause, m.start(), m.end()):
                status = "denied"
            elif OTHER_PARTY.search(clause):
                status = "other"
            elif PAST.search(clause) and not CURRENT.search(clause):
                status = "past"
            else:
                status = "affirmed"
            out.append(Mention(cls, status))
        if not found and previous and _bare_negation(clause):
            out.extend(Mention(cls, "denied") for cls in previous)  # "Plastic irukumo nu bayandhen, aana illa"
        previous = found or previous
    # A past incident is set apart only when the review contrasts it with now ("last time ..., this time ...");
    # otherwise "last week I found a cockroach" is the customer's complaint about a recent order.
    if not CURRENT.search(review_text.lower()):
        out = [Mention(m.cls, "affirmed") if m.status == "past" else m for m in out]
    return out


def review_status(review_text: str) -> dict[str, set[str]]:
    status: dict[str, set[str]] = {}
    for m in review_mentions(review_text):
        status.setdefault(m.cls, set()).add(m.status)
    return status


def current_object_reported(review_text: str, cls: str) -> bool | None:
    """True when the customer reports the object in their own current order, False when the review mentions it
    only as denied, feared, past or someone else's, None when the review does not mention it."""
    status = review_status(review_text).get(cls)
    if not status:
        return None
    return "affirmed" in status or "other" in status


# A summary's own wording for the same five states.
S_DENIED = re.compile(r"\b(?:no|not|never|without|absence|absent|lack(?:ed|ing)?|free of|free from|none|nothing|"
                      r"zero|denied|didn'?t|did not|wasn'?t|weren'?t)\b")
S_UNCERTAIN = re.compile(r"\b(?:worried|feared|afraid|concerned|unsure|not sure|could not rule out|cannot rule out|"
                         r"can'?t say|cannot say|may have|might|possibly|possible|whether|suspected|uncertain|"
                         r"doubt)\b")
S_PAST = re.compile(r"\b(?:last time|previous(?:ly)?|earlier|in the past|prior)\b")
S_DENIED_AFTER = re.compile(r"^\W*(?:was|were|is|are)?\s*(?:not|never|absent|none)\b")
S_OTHER = re.compile(r"\b(?:friend'?s?|someone else'?s?|another (?:customer|order|person)'?s?)\b")


def summary_mentions(summary: str) -> list[Mention]:
    out = []
    for clause in _clauses(summary.lower(), SUMMARY_CLAUSE):
        for cls, rx in _SUMMARY_OBJECT.items():
            m = rx.search(clause)
            if not m:
                continue
            before = " ".join(clause[:m.start()].split()[-4:])
            if S_UNCERTAIN.search(clause):
                status = "uncertain"
            elif S_DENIED.search(before) or S_DENIED_AFTER.search(clause[m.end():]):
                status = "denied"
            elif S_OTHER.search(clause):
                status = "other"
            elif S_PAST.search(clause):
                status = "past"
            else:
                status = "affirmed"
            out.append(Mention(cls, status))
    return out


# --- Food state: undercooked, missing, spoiled ------------------------------------------------------------------

UNDERCOOKED = re.compile(
    r"(?<![a-z])(?:undercooked|under cooked|half[- ]cooked|not cooked|uncooked|not properly cooked|raw inside|"
    r"pink inside|vegala|vekala|vegale|vekale|vegalai|vegave illa|vegavillai|vendhala|venthala|vendhirukala|"
    r"pachaiya|pachaya|pachai(?:ya)?\s+irund)(?![a-z])|வேகவில்லை|வேகல|வேகாத|பச்சையாக|வேகவைக்கப்படவில்லை")
# "needs more cooking" ("soru innum konjam vega vendiyadhu") counts only after a food word: "vega" alone can mean
# "fast" ("delivery vega varanum").
FOOD_WORD = (r"(?:soru|sooru|rice|saadham|sadham|chicken|mutton|meat|egg|muttai|biriyani|biryani|idli|dosa|paneer|"
             r"fish|meen|prawn|potato|dal|paruppu|parotta|chapathi|சாதம்|சோறு|கறி|சிக்கன்|மட்டன்|முட்டை|மீன்|பருப்பு)")
NEEDS_COOKING = re.compile(FOOD_WORD + r"[^,.;!?]{0,30}?(?:vega\s*(?:vendiyadhu|vendiyathu|vendum|venum|"
                           r"vendiyirukku|vachirukkanum)|வேக\s*(?:வேண்டும்|வேண்டியது|வைத்திருக்க))")
MISSING = re.compile(
    r"(?<![a-z])(?:missing|podala|podave illa|podalai|kaanom|kaanum|not included|wasn'?t included|not there|"
    r"forgot|no (?!plastic|glass|hair|stone|insect|metal)\w+ in)(?![a-z])|காணவில்லை|போடவில்லை|சேர்க்கவில்லை")
SPOILED = re.compile(
    r"(?<![a-z])(?:spoiled|spoilt|rotten|stale|gone off|gone bad|went bad|smell|smelled|smelt|stink\w*|foul|sour|"
    r"expired|fungus|mou?ld\w*|kettu|kettupoch\w*|pulichu|pulichi|naaththam|naatram|naaram|ooshi|oosi)(?![a-z])"
    r"|கெட்டு|நாற்ற|புளித்|பூஞ்சை|வாசனை|ஊசி")

# "No" or "without" says an item was missing only before a food word: "raw inside, without proper cooking" does not.
S_MISSING = re.compile(r"\b(?:missing|not included|was not added|were not added|left out|omitted|"
                       r"did not (?:include|contain)|didn'?t (?:include|contain)|"
                       r"(?:there was no|there were no|had no|with no|without|no)\s+(?:\w+\s+){0,2}?"
                       r"(?:chicken|mutton|meat|egg|fish|prawn|paneer|rice|biryani|biriyani|gravy|curry|pieces?|"
                       r"items?|dish|food|starter|side))\b")
S_SPOILED = re.compile(r"\b(?:spoiled|spoilt|rotten|stale|gone bad|went bad|gone off|expired|mou?ldy)\b")
S_UNDERCOOKED = re.compile(r"\b(?:undercooked|under-cooked|not cooked|uncooked|raw|half-cooked|half cooked|"
                           r"not (?:fully|properly|well) cooked|more cooking|cooked more|not cooked through)\b")
# Words a summary may use with "no"/"without" that do not say a food item was missing.
NOT_AN_ITEM = re.compile(r"\b(?:no|without|with no|had no|there was no|there were no)\s+"
                         r"(?:any\s+|other\s+|further\s+)?(?:plastic|glass|hair|stone|"
                         r"insect|metal|issue|issues|problem|problems|complaint|response|reply|refund|update|"
                         r"delay|spice|salt|taste|flavou?r|information|details)\b")


def food_state(review_text: str) -> set[str]:
    t = f" {review_text.lower()} "
    found = {name for name, rx in (("undercooked", UNDERCOOKED), ("missing", MISSING), ("spoiled", SPOILED))
             if rx.search(t)}
    if NEEDS_COOKING.search(t):
        found.add("undercooked")
    return found


# What someone else said ("chicken vegala nu friends sonnaanga", "my friend said it was raw") is not the customer's
# own report.
HEARSAY = re.compile(r"(?<![a-z])(?:nu|nnu)\s+(?:\w+\s+)?(?:sonn\w*|solli\w*|kett\w*)|(?<![a-z])(?:they|friends?|"
                     r"others|people|someone)\s+(?:said|say|says|told)(?![a-z])|என்று\s*சொன்ன|னு\s*சொன்ன")


def hearsay(text: str, at: int) -> bool:
    """True when the clause around position `at` reports what someone else said."""
    lo = max((m.end() for m in REVIEW_CLAUSE.finditer(text, 0, at)), default=0)
    m = REVIEW_CLAUSE.search(text, at)
    return bool(HEARSAY.search(text[lo:m.start() if m else len(text)]))


def object_class(phrase: str) -> str | None:
    """The object class an English phrase names ("a piece of plastic" -> "plastic"), or None."""
    return next((cls for cls, rx in _SUMMARY_OBJECT.items() if rx.search(phrase.lower())), None)


TA_IN_FOOD = re.compile(r"இருந்த|இருந்துச்சு|கிடந்த|இருக்கு|இருக்கிறது|உணவில்|சாப்பாட்டில்|சாதத்தில்|ில்\s")


def tamil_object_reported(review_text: str) -> str | None:
    """An object class the customer reports, in Tamil script, as found in their own current order."""
    for clause in _clauses(review_text.lower(), REVIEW_CLAUSE):
        if not TAMIL.search(clause) or not TA_IN_FOOD.search(clause):
            continue
        for cls, rx in _REVIEW_OBJECT.items():
            m = rx.search(clause)
            if m and TAMIL.search(m.group()) and current_object_reported(review_text, cls):
                status = review_status(clause).get(cls, set())
                if "affirmed" in status:
                    return cls
    return None


# --- Refunds ---------------------------------------------------------------------------------------------------

S_REFUND = re.compile(r"\brefund")
S_REFUND_RECEIVED = re.compile(r"\b(?:receiv(?:ed|ing)|arriv(?:ed|ing)|credited|came through|"
                               r"got (?:the|their|his|her) (?:money|refund)|was refunded|has been refunded|"
                               r"quick resolution)\b")
S_REFUND_PENDING = re.compile(r"\b(?:not (?:yet )?(?:receiv(?:ed|ing)|arriv(?:ed|ing)|credited|come|reached)|"
                              r"has(?:n'?t| not) (?:yet )?(?:arrived|come|been received|been credited|reached)|"
                              r"still (?:waiting|pending)|"
                              r"pending|yet to|awaiting|not come|never (?:arrived|came))\b")


def summary_contradictions(summary: str, review_text: str | None) -> list[str]:
    """Reasons why the summary states the opposite of what the review says; empty when nothing contradicts."""
    if not review_text:
        return []
    reasons: list[str] = []
    review = review_status(review_text)
    for m in summary_mentions(summary):
        r = review.get(m.cls)
        if not r:
            continue  # not judged here: the review's wording may simply be outside this vocabulary
        if m.status == "affirmed" and not r & {"affirmed", "other"} and r & {"denied", "past"}:
            # Denied or only in the past. A review that is merely uncertain ("can't say there was no plastic")
            # may be summarised as a report or as uncertain, never as absence (below).
            reasons.append(f"{m.cls}: the review does not report it in this order")
        elif m.status == "denied" and "denied" not in r:
            reasons.append(f"{m.cls}: the review does not deny it")
    state = food_state(review_text)
    s = summary.lower()
    if "undercooked" in state and "missing" not in state and S_MISSING.search(NOT_AN_ITEM.sub(" ", s)):
        reasons.append("undercooked food reported as missing")
    if "undercooked" in state and "spoiled" not in state and S_SPOILED.search(s):
        reasons.append("undercooked food reported as spoiled")
    if S_REFUND.search(s) and first(f" {review_text.lower()} ", REFUND_MENTION):
        status = refund_status(f" {review_text.lower()} ")
        pending_words = S_REFUND_PENDING.search(s)
        received_words = S_REFUND_RECEIVED.search(S_REFUND_PENDING.sub(" ", s))
        if status == "completed" and pending_words and not received_words:
            reasons.append("a received refund reported as pending")
        elif status in ("pending", "approved", "refused", "failed") and received_words and not pending_words \
                and not re.search(r"\b(?:message|told|said|claimed|shows?|showed|partial|half|part of|only)\b", s):
            reasons.append("an outstanding refund reported as received")
    return reasons
