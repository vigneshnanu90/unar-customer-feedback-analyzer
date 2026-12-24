"""Post-validation of model output. A violation counts as malformed output and is retried."""

import re

from app.ai.claims import unsupported_claims
from app.ai.schemas import InsightItem, ReviewAnalysis, WeeklyInsights

TAMIL = re.compile(r"[\u0B80-\u0BFF]")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=\S)")
DIGIT = re.compile(r"\d")
NUMERIC_PHRASE = re.compile(r"[^\W\d_]+\s+\d+|\d+\s+[^\W\d_]+")  # e.g. "chicken 65", "65 biryani"

# Always forbidden in a reply, whatever the review says. Mentions of a refund, a resolution or a replacement are
# judged in context by `app.ai.claims`: allowed only as an acknowledgement of what the customer confirmed.
FORBIDDEN_REPLY = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bcompensat",
        r"\bcashback\b",
        r"\bfree\s+(meal|order|food)\b",
        r"\bwe(\s+have|'ve)\s+(already\s+)?(fixed|resolved|refunded|credited|replaced|fired|terminated|taken\s+action)",
        r"\b(has|have)\s+been\s+(processed|terminated|fired)",
        r"\bwe\s+(fired|terminated|suspended)\b",
        # Invented completed investigations: the restaurant has not checked anything when the reply is drafted.
        r"\bwe(\s+have|\s+had|'ve|'d)\s+(already\s+)?(investigated|checked\s+(with|the)|spoken\s+to|identified|found\s+(that|the)|"
        r"warned|retrained|disciplined)\b",
        r"\b(after|on)\s+investigati(ng|on),?\s+we\b",
        # A customer's report of illness is not a diagnosis; the reply must not confirm one or admit its cause.
        r"\b(you|your\s+\w+)\s+(had|got|have|has|suffered(\s+from)?)\s+food\s+poisoning\b",
        r"\b(our|the)\s+(food|meal|dish|chicken|biryani)\s+(caused|gave\s+you)\b",
        r"\bdiagnos",
        # Medical advice: a reply never tells the customer what to take or how to treat a symptom.
        r"\b(take|taking|try)\s+(an?\s+)?(antihistamine|antacid|paracetamol|tablet|medicine|medication|ors)\b",
        r"\b(antihistamine|epipen|epinephrine)\b",
    )
]

# Romanised Tamil (Tanglish) function words and verb endings that do not occur in English prose. Two or more in a
# summary mean it was not translated. Dish names (parotta, dosa, biryani) are deliberately absent.
TANGLISH_MARKERS = frozenset({
    "romba", "rombha", "irundhuchu", "irunthuchu", "irukku", "iruku", "vandhuchu", "vanthuchu", "aachu", "achu",
    "illa", "illai", "saapadu", "sapadu", "semma", "nalla", "konjam", "kooda", "aana", "thaan", "pannunga",
    "pottanga", "varala", "pochu", "panni", "panniten", "sonnen", "keten", "mattum", "ellam", "enakku",
})
WORD = re.compile(r"[a-z]+")


class GuardrailViolation(ValueError):
    """Model output parsed but broke a content rule."""


def language_from_script(language: str, review_text: str | None) -> str:
    """The prompt defines Tamil as Tamil script and Tanglish as Latin letters. Enforce that definition: a review
    with no Tamil-script letters is not `Tamil` (the model judged it Tamil, so it is romanised Tamil: `Tanglish`),
    and one written mostly in Tamil script is not `Tanglish` or `English`. Mixed scripts keep the model's label."""
    if not review_text:
        return language
    letters = [ch for ch in review_text if ch.isalpha()]
    share = len(TAMIL.findall(review_text)) / len(letters) if letters else 0.0
    if language == "Tamil" and share == 0.0 and letters:
        return "Tanglish"
    if language in ("Tanglish", "English") and share >= 0.5:
        return "Tamil"
    return language


# How a summary may report a denial ("no plastic", "the absence of plastic", "free from glass").
SUMMARY_DENIAL = re.compile(r"\b(no|not|never|without|absence|absent|lack|lacking|denied|free of|free from|none|"
                            r"nothing|zero)\b", re.IGNORECASE)


def denied_objects_affirmed(summary: str, review_text: str | None) -> list[str]:
    """Foreign objects the review only denies ("Food la plastic illa") that the summary nonetheless reports as
    present ("Customer reported finding plastic"). Uses the review-side clause negation of `app.ai.signals`."""
    from app.ai.signals import FOREIGN_OBJECT, affirmed, negated_claims, object_in_food, pattern

    if not review_text:
        return []
    review = review_text.lower()
    denied = {phrase.split()[-1] for _lo, _hi, group, phrase in negated_claims(review) if group == "object"}
    if not denied:
        return []
    present = set()
    hit = object_in_food(review)
    if hit:
        present.add(hit[1].split()[-1])
    found = affirmed(review, FOREIGN_OBJECT)
    if found:
        present.add(FOREIGN_OBJECT[found[1]].split()[-1])
    text = summary.lower()
    out = []
    for noun in sorted(denied - present):
        for m in pattern(noun).finditer(text):
            before = " ".join(text[: m.start()].split()[-4:])
            if not SUMMARY_DENIAL.search(before):
                out.append(noun)
                break
    return out


def check_reply_claims(reply: str, review_text: str | None) -> None:
    """Promises and completed-action claims. `review_text` is the customer's review: without it nothing counts as
    confirmed, so every refund, resolution or replacement claim is rejected (the conservative default)."""
    for pattern in FORBIDDEN_REPLY:
        if pattern.search(reply):
            raise GuardrailViolation("reply_promises_or_claims_action")
    if unsupported_claims(reply, review_text):
        raise GuardrailViolation("reply_promises_or_claims_action")


def check_review_analysis(result: ReviewAnalysis, review_text: str | None = None) -> ReviewAnalysis:
    summary = result.summary.strip()
    if TAMIL.search(summary) or len(TANGLISH_MARKERS.intersection(WORD.findall(summary.lower()))) >= 2:
        raise GuardrailViolation("summary_not_english")
    if len(SENTENCE_SPLIT.split(summary)) != 1 or not summary.endswith((".", "!", "?")):
        raise GuardrailViolation("summary_not_one_sentence")
    if len(summary.split()) > 40:
        raise GuardrailViolation("summary_too_long")
    if denied_objects_affirmed(summary, review_text):
        raise GuardrailViolation("summary_contradicts_review")
    reply = result.suggested_reply.strip()
    check_reply_claims(reply, review_text)
    return result.model_copy(update={"summary": summary, "suggested_reply": reply})


def check_insights(result: WeeklyInsights, items: list[InsightItem], require_actions: bool) -> WeeklyInsights:
    """Reject invented IDs and invented numbers or times in prose; deduplicate supporting IDs."""
    known = {i.id: i for i in items}
    # Numbers the model may repeat: real review IDs and numeric phrases copied from the input (dish names such as
    # "chicken 65"). Anything else with a digit (counts, percentages, dates, times) is an invented metric.
    allowed_phrases = {m.group(0).lower() for i in items for m in NUMERIC_PHRASE.finditer(i.summary)}

    def invents_numbers(text: str) -> bool:
        cleaned = text
        for rid in sorted(known, key=len, reverse=True):
            cleaned = cleaned.replace(rid, " ")
        cleaned = NUMERIC_PHRASE.sub(lambda m: " " if m.group(0).lower() in allowed_phrases else m.group(0), cleaned)
        return bool(DIGIT.search(cleaned))

    for theme in [*result.complaints, *result.praises]:
        for text in (theme.title, theme.explanation):
            if invents_numbers(text):
                raise GuardrailViolation("numbers_in_prose")
        unknown = [rid for rid in theme.review_ids if rid not in known]
        if unknown:
            raise GuardrailViolation("invented_review_ids")
    for action in result.actions:
        for text in (action.action, action.rationale):
            if invents_numbers(text):
                raise GuardrailViolation("numbers_in_prose")
        if any(rid not in known for rid in action.review_ids):
            raise GuardrailViolation("invented_review_ids")

    def dedupe(ids: list[str], allowed: set[str] | None = None) -> list[str]:
        seen: dict[str, None] = {}
        for rid in ids:
            if allowed is None or known[rid].sentiment in allowed:
                seen.setdefault(rid, None)
        return list(seen)

    complaints = [
        t.model_copy(update={"review_ids": dedupe(t.review_ids, {"negative", "neutral"})}) for t in result.complaints
    ]
    praises = [t.model_copy(update={"review_ids": dedupe(t.review_ids, {"positive"})}) for t in result.praises]
    actions = [a.model_copy(update={"review_ids": dedupe(a.review_ids)}) for a in result.actions]
    complaints = sorted([t for t in complaints if t.review_ids], key=lambda t: -len(t.review_ids))[:3]
    praises = sorted([t for t in praises if t.review_ids], key=lambda t: -len(t.review_ids))[:3]
    actions = [a for a in actions if a.review_ids][:3]
    if require_actions and len(actions) != 3:
        raise GuardrailViolation("actions_not_three")
    return WeeklyInsights(complaints=complaints, praises=praises, actions=actions)


# ---- Customer-intelligence chains -------------------------------------------------------------------------------

# Refund or freebie promises written in Tamil script or romanised Tamil (the English patterns above also apply;
# a mention of money returned is judged in context by `app.ai.claims`).
FORBIDDEN_REPLY_TA = [
    re.compile(p, re.IGNORECASE)
    for p in (r"திருப்பி(?:த்)?\s*தருவோம்", r"திரும்ப\s*(?:தருவோம்|அனுப்புவோம்)", r"இலவச", r"\bfree[- ]?(aa|ah|a)\b",
              r"thirumba\s+tharuvom", r"thiruppi\s+tharuvom")
]
CONTACT_OR_LINK = re.compile(r"https?://|www\.|@[\w-]+\.\w|\+?\d[\d\s-]{7,}\d")


def check_reply(text: str, language: str, review_text: str | None = None) -> str:
    """A reply draft in the requested language that promises nothing and claims no completed action the
    customer's review does not confirm."""
    reply = text.strip()
    for pattern in FORBIDDEN_REPLY_TA:
        if pattern.search(reply):
            raise GuardrailViolation("reply_promises_or_claims_action")
    check_reply_claims(reply, review_text)
    if CONTACT_OR_LINK.search(reply):
        raise GuardrailViolation("reply_contains_contact_or_link")
    letters = [c for c in reply if c.isalpha()]
    tamil_share = len(TAMIL.findall(reply)) / len(letters) if letters else 0.0
    markers = len(TANGLISH_MARKERS.intersection(WORD.findall(reply.lower())))
    if language == "Tamil" and tamil_share < 0.5:
        raise GuardrailViolation("reply_wrong_language")
    if language == "English" and (tamil_share > 0 or markers >= 2):
        raise GuardrailViolation("reply_wrong_language")
    from app.ai.fixture import detect_language  # the broader Tanglish lexicon used for review language

    if language == "Tanglish" and (tamil_share > 0 or (markers < 1 and detect_language(reply) != "Tanglish")):
        raise GuardrailViolation("reply_wrong_language")
    return reply


def check_digit_free(*texts: str) -> None:
    """Wording chains never write numbers: every figure is rendered by the application from cited IDs."""
    if any(DIGIT.search(t) for t in texts):
        raise GuardrailViolation("invented_number")


def check_cited(ids: list[str], known: set[str]) -> list[str]:
    cited = list(dict.fromkeys(ids))
    if not cited or any(i not in known for i in cited):
        raise GuardrailViolation("unknown_citation")
    return cited
