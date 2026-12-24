"""Aspect-based sentiment: validation of model-proposed aspects and the deterministic demo extractor.

An aspect is kept only when its evidence is a real quote from the review. Matching is Unicode-aware: both texts are
NFC-normalised (Tamil vowel signs can arrive composed or decomposed), case-folded, and their whitespace and quote
marks unified, so a quote copied faithfully is never rejected for invisible differences and an invented one never
passes. Invalid aspects are dropped; they never fail the review's primary classification.
"""

import re
import unicodedata

from app.ai.schemas import Aspect

# Bump when the aspect contract or extraction changes. Stored per review in review_results.aspect_version.
ASPECT_VERSION = 1
MAX_ASPECTS = 6
MAX_EVIDENCE = 200

_SPACE = re.compile(r"\s+")
_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00a0": " "})
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"), None)  # zero-width (ZWJ/ZWNJ) and BOM


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(_QUOTES).translate(_INVISIBLE)
    return _SPACE.sub(" ", text).strip().casefold()


def evidence_in_text(evidence: str, text: str) -> bool:
    needle = normalize(evidence).strip(" .,!?;:-\"'")
    return len(needle) >= 2 and needle in normalize(text)


def validate_aspects(aspects: list[Aspect], review_text: str) -> list[Aspect]:
    """Keep aspects whose evidence is quoted from the review; one per category (first wins); at most six."""
    kept: dict[str, Aspect] = {}
    for aspect in aspects:
        evidence = aspect.evidence.strip()
        if aspect.category in kept or not evidence_in_text(evidence, review_text):
            continue
        kept[aspect.category] = aspect.model_copy(update={"evidence": evidence})
        if len(kept) == MAX_ASPECTS:
            break
    return list(kept.values())


# ---- Deterministic demo extractor -------------------------------------------------------------------------------

# Clause boundaries: sentence punctuation, and contrastive or additive conjunctions in English, Tanglish and Tamil.
_BOUNDARY = re.compile(
    r"[.!?;\n]+|,\s*|\s+(?:but|however|though|although|aana|aanaa)\s+|\s*ஆனால்\s*|\s*ஆனா\s*",
    re.IGNORECASE,
)


_LEADING = re.compile(r"^(?:but|however|though|although|aana|aanaa|and|also|ஆனால்|ஆனா)\s+", re.IGNORECASE)
# Aspect-level sentiment words on top of the classifier's lexicon (kept separate so the primary classification and
# its evaluation baseline are unchanged).
ASPECT_POSITIVE = ["quick", "fast", "neat", "hot", "warm", "crispy", "clean", "polite", "helpful", "easy",
                   "smooth", "sealed", "well packed", "reasonable", "fair price", "சூடாக", "விரைவாக", "சீக்கிரம்"]
ASPECT_NEGATIVE = ["leaked", "leaking", "spilled", "spilt", "spill", "damaged", "broken", "torn", "slow",
                   "soggy", "costly", "overpriced", "hang", "stuck", "dirty", "ஒழுகி", "சேதம்", "மெதுவாக"]


def clauses(text: str) -> list[str]:
    """Split into clauses that are verbatim slices of the text (so each one is valid evidence)."""
    out, start = [], 0
    for match in _BOUNDARY.finditer(text):
        out.append(text[start:match.start()])
        start = match.end()
    out.append(text[start:])
    stripped = (_LEADING.sub("", c.strip(" \t-–—\"'")) for c in out)
    return [c for c in stripped if len(c) >= 3]


def _trim(clause: str) -> str:
    if len(clause) <= MAX_EVIDENCE:
        return clause
    cut = clause[:MAX_EVIDENCE]
    return cut[: cut.rfind(" ")] if " " in cut else cut


def fixture_aspects(text: str, rating: int) -> list[Aspect]:
    """Demo provider: one aspect per clause that names a category, sentiment from that clause's own words."""
    from app.ai.fixture import KEYWORDS, NEGATIVE, POSITIVE, PRIORITY, _delay, _has  # local: fixture imports this

    found: dict[str, Aspect] = {}
    for clause in clauses(text):
        lowered = f" {clause.lower()} "
        scores = {cat: _has(lowered, words) for cat, words in KEYWORDS.items()}
        best = max(PRIORITY, key=lambda c: (scores[c], -PRIORITY.index(c)))
        if scores[best] == 0 or best in found:
            continue
        pos = _has(lowered, POSITIVE) + _has(lowered, ASPECT_POSITIVE)
        neg = _has(lowered, NEGATIVE) + _has(lowered, ASPECT_NEGATIVE) + (1 if _delay(lowered) else 0)
        if neg > pos:
            sentiment = "negative"
        elif pos > neg:
            sentiment = "positive"
        else:
            sentiment = "positive" if rating >= 4 else "negative" if rating <= 2 else "neutral"
        found[best] = Aspect(category=best, sentiment=sentiment, evidence=_trim(clause))  # type: ignore[arg-type]
    return list(found.values())[:MAX_ASPECTS]
