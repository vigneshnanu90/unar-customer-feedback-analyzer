"""Ask Unar: questions about the workspace's feedback, answered from a fixed set of read-only analytics.

How it stays safe
- A deterministic parser maps the question to one of INTENTS and a few slots (week, platform, category, language,
  sentiment, search text). There is no free-form query: the model never writes SQL, code or URLs, never sees the
  database, files or environment, and cannot change anything. Unsupported questions get suggestions instead.
- Every number is computed here with pandas from the caller's own deduplicated pool (workspace-scoped).
- The model (the live provider when configured, else the demo fixture) only words the answer: its text may not
  contain digits and must cite fact IDs; the figures are shown beside it from the facts. If wording fails, the
  deterministic answer is still returned.
- Questions are not stored. Conversations live only in the browser tab.
"""

import re
import threading
import time
import unicodedata
from collections import deque
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import pandas as pd
from langchain_core.runnables import RunnableLambda
from sqlalchemy.orm import Session

from app.ai.guards import check_cited, check_digit_free
from app.ai.prompts import ask_prompt
from app.ai.providers import LiveAIDisabled, model_for
from app.ai.runtime import run_bounded
from app.ai.schemas import CATEGORIES, LANGUAGES, AskWording
from app.config import get_settings
from app.errors import ApiError
from app.services.aspect_summary import aspect_summary
from app.services.comparison import build_comparison, today_in_india
from app.services.feedback import URGENCY_RANK, list_pool_reviews
from app.services.metrics import between, week_start_for
from app.services.pool import load_pool
from app.services.processing import provider_for_modes
from app.services.reviews import ReviewFilters

INTENTS = ("sentiment_summary", "top_complaints", "top_praises", "urgency_summary", "category_breakdown",
           "platform_comparison", "week_comparison", "aspect_summary", "review_search", "language_breakdown")
MAX_QUESTION = 300
ASKS_PER_MINUTE = 20
CATEGORY_LABEL = {"food_quality": "Food quality", "delivery": "Delivery", "price": "Price", "staff": "Staff",
                  "packaging": "Packaging", "app": "App"}
SUGGESTIONS = ["What are the top complaints this week?", "How did this week compare with last week?",
               "Which reviews are urgent?", "What do customers praise?", "Compare Swiggy and Zomato",
               "Show reviews mentioning packaging", "How is sentiment for Tamil reviews?"]

# Keyword lists match on word starts (case-insensitive, Unicode-normalised). Tamil and Tanglish words included.
RULES: list[tuple[str, list[str]]] = [
    ("review_search", ["show reviews", "show me reviews", "find reviews", "search", "list reviews",
                       "reviews mentioning", "reviews about", "reviews with", "reviews that mention", "containing",
                       "mentioning", "காட்டு", "தேடு"]),
    ("week_comparison", ["compare week", "compared with last week", "compared to last week", "vs last week",
                         "versus last week", "week over week", "week-over-week", "this week vs", "than last week",
                         "since last week", "from last week", "improve", "got worse", "getting worse", "trend",
                         "changed", "change from", "ஒப்பி", "மாற்றம்", "munna vaaram", "pona vaaram"]),
    ("urgency_summary", ["urgent", "urgency", "high priority", "escalat", "critical", "need a reply",
                         "needs a reply", "reply today", "அவசர", "avasaram"]),
    ("aspect_summary", ["aspect", "aspects", "mixed review", "more than one topic", "multi-aspect"]),
    ("top_complaints", ["complain", "complaint", "problem", "issue", "worst", "negative feedback", "unhappy",
                        "what went wrong", "புகார்", "பிரச்சனை", "prachanai", "kurai", "pugar"]),
    ("top_praises", ["praise", "compliment", "like most", "liked", "love", "positive feedback", "best thing",
                     "happy about", "went well", "பாராட்", "பிடித்த", "pidichadhu"]),
    ("platform_comparison", ["platform", "platforms", "which app", "google vs", "zomato vs", "swiggy vs",
                             "amazon vs", "compare google", "compare zomato", "compare swiggy", "compare amazon"]),
    ("language_breakdown", ["language", "languages", "how many tamil", "how many tanglish", "how many english",
                            "மொழி"]),
    ("category_breakdown", ["category", "categories", "topic", "topics", "department", "breakdown", "by area"]),
    ("sentiment_summary", ["sentiment", "mood", "how are we doing", "how did we do", "overall", "positive",
                           "negative", "feel about", "satisf", "rating", "மனநிலை", "எப்படி"]),
]
PLATFORMS = {"google": "Google", "zomato": "Zomato", "swiggy": "Swiggy", "amazon": "Amazon"}
CATEGORY_WORDS = {
    "delivery": ["delivery", "deliveries", "rider", "late", "டெலிவரி"],
    "packaging": ["packaging", "packing", "package", "container", "leak", "spill", "பேக்கிங்"],
    "food_quality": ["food quality", "taste", "food", "quality", "சுவை", "உணவு", "saapadu"],
    "price": ["price", "pricing", "bill", "charge", "expensive", "cost", "விலை"],
    "staff": ["staff", "waiter", "service", "rude", "ஊழியர்"],
    "app": ["app ", "the app", "payment", "coupon", "checkout", "செயலி"],
}
LANGUAGE_WORDS = {"Tamil": ["tamil", "தமிழ்"], "Tanglish": ["tanglish"], "English": ["english", "ஆங்கில"]}
SENTIMENT_WORDS = {"negative": ["negative", "bad reviews", "unhappy"], "positive": ["positive", "good reviews",
                                                                                     "happy customers"]}
DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DAY_MONTH = re.compile(r"\b(\d{1,2})\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b")
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                      "dec"), start=1)}
QUOTED = re.compile(r"[\"“'‘]([^\"”'’]{2,60})[\"”'’]")
AFTER = re.compile(r"(?:mentioning|mention|about|containing|with the word|with|for|saying)\s+(.{2,60}?)\s*\??$")
STOP = {"this week", "last week", "the previous week", "reviews", "customers", "the"}


@dataclass
class Parsed:
    intent: str | None
    week: str = "latest"  # latest | this | last | all | date
    week_date: date | None = None
    platforms: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    sentiment: str | None = None
    search: str | None = None


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def _has(text: str, phrase: str) -> bool:
    if re.search(r"[\u0B80-\u0BFF]", phrase):
        return phrase in text
    return re.search(r"(?<![a-z])" + re.escape(phrase.strip()), text) is not None


def parse(question: str, today: date | None = None) -> Parsed:
    q = _norm(question)
    intent = next((name for name, words in RULES if any(_has(q, w) for w in words)), None)
    comparing = any(_has(q, w) for w in ("compar", "vs", "versus", "ஒப்பி"))
    if comparing and intent != "review_search":
        if sum(_has(q, k) for k in PLATFORMS) >= 2 or _has(q, "platform"):
            intent = "platform_comparison"
        elif _has(q, "week") or _has(q, "வாரம்") or _has(q, "vaaram"):
            intent = "week_comparison"
    p = Parsed(intent)
    if any(_has(q, w) for w in ("this week", "இந்த வாரம்", "intha vaaram")):
        p.week = "this"
    elif any(_has(q, w) for w in ("last week", "previous week", "past week", "போன வாரம்", "pona vaaram")):
        p.week = "last"
    elif any(_has(q, w) for w in ("all time", "all reviews", "ever", "everything", "overall period")):
        p.week = "all"
    found = DATE.search(q)
    dm = DAY_MONTH.search(q)
    try:
        if found:
            p.week, p.week_date = "date", date(int(found[1]), int(found[2]), int(found[3]))
        elif dm:
            ref = today or today_in_india()
            asked = date(ref.year, MONTHS[dm[2][:3]], int(dm[1]))
            if asked > ref:  # "28 Dec" asked in January means the December just gone, not a future date
                asked = date(ref.year - 1, asked.month, asked.day)
            p.week, p.week_date = "date", asked
    except ValueError:
        pass
    p.platforms = [v for k, v in PLATFORMS.items() if _has(q, k)]
    p.categories = [c for c, words in CATEGORY_WORDS.items() if any(_has(q + " ", w) for w in words)]
    p.languages = [lang for lang, words in LANGUAGE_WORDS.items() if any(_has(q, w) for w in words)]
    p.sentiment = next((s for s, words in SENTIMENT_WORDS.items() if any(_has(q, w) for w in words)), None)
    if intent == "review_search":
        m = QUOTED.search(question) or AFTER.search(q)
        term = (m.group(1) if m else "").strip(" ?.!")
        p.search = term if term and term not in STOP else None
        if p.search and any(p.search in words for words in CATEGORY_WORDS.values()):
            p.categories = p.categories or [c for c, w in CATEGORY_WORDS.items() if p.search in w]
    if p.intent is None and (p.platforms or p.languages or p.categories) and any(
            _has(q, w) for w in ("how is", "how are", "how was", "doing", "going", "எப்படி", "eppadi")):
        p.intent = "sentiment_summary"  # "how is Swiggy doing?"
    if intent == "platform_comparison" and len(p.platforms) == 1 and not any(_has(q, w) for w in ("vs", "compare")):
        p.intent = "sentiment_summary"  # "how is Swiggy doing?" is a sentiment question filtered to Swiggy
    return p


# ---- rate limit (per process; only matters when a live model words answers) -------------------------------------

_calls: dict[str, deque[float]] = {}
_lock = threading.Lock()


def _check_rate(workspace_id: str) -> None:
    now = time.monotonic()
    with _lock:
        window = _calls.setdefault(workspace_id, deque())
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= ASKS_PER_MINUTE:
            raise ApiError(429, "rate_limited", "Too many questions in a minute. Try again shortly.")
        window.append(now)


# ---- execution ----------------------------------------------------------------------------------------------

def _pct(n: int, d: int) -> float | None:
    return round(n * 100.0 / d, 1) if d else None


def _fact(fid: str, label: str, value: float | int | None, display: str, say: str = "") -> dict[str, Any]:
    return {"id": fid, "label": label, "value": value, "display": display, "say": say}


def _has_reviews(frame: pd.DataFrame, start: date) -> bool:
    return bool(((frame["review_date"] >= start) & (frame["review_date"] <= start + timedelta(days=6))).any())


def _window(p: Parsed, frame: pd.DataFrame) -> tuple[date | None, date | None, str]:
    """The Monday–Sunday week (India time) a question is about. "This week" and "last week" are calendar weeks
    counted from today; when the calendar week has no reviews (an old upload or the demo data), the answer uses
    the nearest week that has them and the period label says so, never silently another week."""
    if p.week == "all" or frame.empty:
        return None, None, "all reviews"
    latest = week_start_for(max(frame["review_date"].dropna()))
    this_week = week_start_for(today_in_india())
    label = ""
    if p.week == "date" and p.week_date:
        start = week_start_for(p.week_date)
    elif p.week == "this":
        start = this_week
        if not _has_reviews(frame, start):
            start, label = latest, f"latest week with reviews, {latest:%d %b %Y} (none yet this week)"
    elif p.week == "last":
        start = this_week - timedelta(days=7)
        if not _has_reviews(frame, start) and latest < start:
            start = latest - timedelta(days=7)
            label = f"week of {start:%d %b %Y}, the week before the latest week with reviews (none last week)"
    else:
        start = latest
    return start, start + timedelta(days=6), label or f"week of {start:%d %b %Y}"


def _scoped(frame: pd.DataFrame, p: Parsed) -> pd.DataFrame:
    if p.platforms and p.intent != "platform_comparison":
        frame = frame[frame["platform"].isin(p.platforms)]
    if p.languages and p.intent != "language_breakdown":
        frame = frame[frame["language"].isin(p.languages)]
    if p.categories and p.intent not in ("category_breakdown", "top_complaints", "top_praises", "aspect_summary"):
        frame = frame[frame["category"].isin(p.categories)]
    return frame


def _counts(series: pd.Series, keys: tuple[str, ...]) -> dict[str, int]:
    vc = series.value_counts()
    return {k: int(vc.get(k, 0)) for k in keys}


def execute(db: Session, workspace_id: str, p: Parsed, analysis_id: str | None) -> dict[str, Any]:
    pool = load_pool(db, workspace_id, analysis_id)
    start, end, period = _window(p, pool.frame)
    frame = _scoped(between(pool.frame, start, end), p)
    done = frame[frame["state"] == "done"]
    n = len(done)
    facts: list[dict[str, Any]] = []
    answer = ""
    review_filters: dict[str, Any] = {}
    intent = p.intent

    if n == 0 and intent != "week_comparison":
        return {"status": "no_data", "period": period, "facts": [], "answer": f"No analysed reviews for {period}.",
                "filters": {}, "modes": pool.modes, "start": start}

    if intent == "sentiment_summary":
        c = _counts(done["sentiment"], ("positive", "neutral", "negative"))
        mean = round(float(frame["rating"].mean()), 2) if len(frame) else None
        for k in ("positive", "neutral", "negative"):
            facts.append(_fact(f"sentiment:{k}", f"{k.title()} reviews", c[k], f"{c[k]} ({_pct(c[k], n)}%)",
                               f"{k.title()} reviews are part of the picture."))
        facts.append(_fact("mean_rating", "Average rating", mean, f"{mean:.2f} / 5" if mean is not None else "–",
                           "The average star rating is shown beside this answer."))
        top = max(("positive", "neutral", "negative"), key=lambda k: c[k])
        facts.sort(key=lambda f: f["id"] != f"sentiment:{top}")
        facts[0]["say"] = f"Most reviews in this period are {top}."
        answer = (f"Of {n} analysed reviews ({period}), {_pct(c['positive'], n)}% are positive, "
                  f"{_pct(c['neutral'], n)}% neutral and {_pct(c['negative'], n)}% negative; average rating "
                  f"{mean if mean is not None else '–'} of 5.")
        review_filters = {"sentiment": [p.sentiment]} if p.sentiment else {}

    elif intent in ("top_complaints", "top_praises"):
        sentiment = "negative" if intent == "top_complaints" else "positive"
        part = done[done["sentiment"] == sentiment]
        if p.categories:
            part = part[part["category"].isin(p.categories)]
        c = part["category"].value_counts()
        ranked = sorted(((k, int(v)) for k, v in c.items()), key=lambda kv: (-kv[1], CATEGORIES.index(kv[0])))[:3]
        word = "complaints" if sentiment == "negative" else "praise"
        for rank, (cat, count) in enumerate(ranked, start=1):
            facts.append(_fact(f"{word}:{cat}", f"{CATEGORY_LABEL[cat]} {word}", count,
                               f"{count} reviews ({_pct(count, n)}% of analysed)",
                               f"{CATEGORY_LABEL[cat]} is the {('top', 'second', 'third')[rank - 1]} theme of "
                               f"{word}."))
        if not ranked:
            answer = f"No {sentiment} reviews in {period}."
        else:
            answer = (f"Top {word} ({period}, {n} analysed reviews): "
                      + "; ".join(f"{CATEGORY_LABEL[k]} {v} ({_pct(v, n)}%)" for k, v in ranked) + ".")
            review_filters = {"sentiment": [sentiment], "category": [ranked[0][0]]}

    elif intent == "urgency_summary":
        high = done[done["urgency"] == "high"]
        open_ = int((high["resolution"] == "open").sum())
        facts += [_fact("high_total", "HIGH urgency reviews", len(high), f"{len(high)} ({_pct(len(high), n)}%)",
                        "Some reviews need a reply today." if len(high) else "No review needs an urgent reply."),
                  _fact("high_open", "Still open", open_, str(open_),
                        "Some urgent reviews are still open." if open_ else "Every urgent review is resolved."),
                  _fact("high_resolved", "Resolved", len(high) - open_, str(len(high) - open_))]
        cats = high["category"].value_counts()
        if len(cats):
            top = str(cats.index[0])
            count = int(cats.iloc[0])
            facts.append(_fact(f"high_category:{top}", f"Most urgent topic: {CATEGORY_LABEL[top]}", count,
                               f"{count} reviews", f"Most urgent reviews are about {top.replace('_', ' ')}."))
        answer = f"{len(high)} HIGH-urgency reviews in {period}; {open_} still open."
        review_filters = {"urgency": ["high"], "status": ["open"]}

    elif intent == "category_breakdown":
        allc = _counts(done["category"], CATEGORIES)
        negc = _counts(done.loc[done["sentiment"] == "negative", "category"], CATEGORIES)
        for cat in sorted(CATEGORIES, key=lambda k: -allc[k]):
            facts.append(_fact(f"category:{cat}", CATEGORY_LABEL[cat], allc[cat],
                               f"{allc[cat]} ({_pct(allc[cat], n)}%), {negc[cat]} negative"))
        facts[0]["say"] = f"{facts[0]['label']} is the most discussed topic."
        answer = f"{n} analysed reviews ({period}): " + "; ".join(f"{f['label']} {f['display']}" for f in facts[:3])

    elif intent == "platform_comparison":
        platforms = p.platforms or sorted(frame["platform"].dropna().unique().tolist())
        for plat in platforms:
            pf = frame[frame["platform"] == plat]
            pd_ = pf[pf["state"] == "done"]
            neg = int((pd_["sentiment"] == "negative").sum())
            mean = round(float(pf["rating"].mean()), 2) if len(pf) else None
            facts.append(_fact(f"platform:{plat}", plat, _pct(neg, len(pd_)),
                               f"{len(pf)} reviews, {_pct(neg, len(pd_)) or 0}% negative, rating "
                               f"{mean if mean is not None else '–'}"))
        rated = [f for f in facts if f["value"] is not None]
        if rated:
            worst = max(rated, key=lambda f: f["value"])
            best = min(rated, key=lambda f: f["value"])
            worst["say"] = f"{worst['label']} has the highest share of negative reviews."
            if best is not worst:
                best["say"] = f"{best['label']} has the lowest share of negative reviews."
        answer = f"By platform ({period}): " + "; ".join(f"{f['label']}: {f['display']}" for f in facts) + "."

    elif intent == "language_breakdown":
        c = _counts(done["language"], LANGUAGES)
        for lang in LANGUAGES:
            sub = done[done["language"] == lang]
            neg = int((sub["sentiment"] == "negative").sum())
            facts.append(_fact(f"language:{lang}", f"{lang} reviews", c[lang],
                               f"{c[lang]} ({_pct(c[lang], n)}%), {_pct(neg, len(sub)) or 0}% negative"))
        top = max(LANGUAGES, key=lambda k: c[k])
        next(f for f in facts if f["id"] == f"language:{top}")["say"] = f"Most reviews are written in {top}."
        answer = f"Languages ({period}, {n} analysed): " + "; ".join(f"{f['label']} {f['display']}" for f in facts)

    elif intent == "aspect_summary":
        s = aspect_summary(db, workspace_id, analysis_id=analysis_id, date_from=start, date_to=end)
        rows = sorted(s["categories"], key=lambda r: -r["negative"])
        if p.categories:
            rows = [r for r in rows if r["category"] in p.categories] or rows
        for r in rows[:4]:
            facts.append(_fact(f"aspect:{r['category']}", f"{CATEGORY_LABEL[r['category']]} mentions", r["mentions"],
                               f"{r['mentions']} mentions: {r['positive']} positive, {r['negative']} negative"))
        if rows and rows[0]["negative"]:
            facts[0]["say"] = f"{facts[0]['label'].replace(' mentions', '')} draws the most negative mentions."
        facts.append(_fact("aspect:covered", "Reviews with aspect analysis", s["covered"], str(s["covered"])))
        answer = (f"Aspects ({period}, {s['covered']} reviews with aspect analysis, {s['multi_aspect_reviews']} "
                  "mention several topics): " + "; ".join(f"{f['label']}: {f['display']}" for f in facts[:-1]))
        if rows:
            review_filters = {"aspect": [rows[0]["category"]], "aspect_sentiment": ["negative"]}

    elif intent == "week_comparison":
        # The week the question names (calendar rules in _window) against the week before it, narrowed to the
        # platforms, languages and topics the question names so both weeks hold the same kind of reviews.
        only = {"platform": p.platforms, "language": p.languages, "category": p.categories}
        dates = pool.frame["review_date"].dropna()
        current = start or week_start_for(max(dates) if len(dates) else today_in_india())
        cmp = build_comparison(db, workspace_id, mode="custom", week=current, against=current - timedelta(days=7),
                               analysis_id=analysis_id, only=only)
        review_filters = {k: v for k, v in only.items() if v}
        scope = ", ".join([*p.platforms, *p.languages, *(CATEGORY_LABEL[c] for c in p.categories)])
        period = f"{cmp['current']['label']} vs {cmp['previous']['label']}" + (f" ({scope} only)" if scope else "")
        start = cmp["current"]["week_start"]
        if cmp["current"]["uploaded"] == 0 or cmp["previous"]["uploaded"] == 0:
            return {"status": "no_data", "period": period, "facts": [], "filters": {}, "modes": pool.modes,
                    "start": start, "answer": "Both weeks need reviews to compare them."}
        for mid in ("negative_rate", "positive_rate", "mean_rating", "high_count"):
            m = next(x for x in cmp["metrics"] if x["id"] == mid)
            unit = {"pp": " pp", "stars": " stars", "reviews": ""}[m["unit"]]
            change = "–" if m["change"] is None else f"{m['change']:+}{unit}"
            facts.append(_fact(f"metric:{mid}", m["label"], m["current"], f"{m['current']} ({change})",
                               f"{m['label']} {m['assessment'].replace('_', ' ')}."))
        # One topic in scope: "most improved topic" would be meaningless, so no verdict.
        no_verdict: dict[str, Any] = {"most_improved": None, "most_deteriorated": None}
        v: dict[str, Any] = no_verdict if p.categories else cmp["category_verdict"]
        for key, label in (("most_improved", "Most improved"), ("most_deteriorated", "Most deteriorated")):
            if v[key]:
                row = next(r for r in cmp["categories"] if r["key"] == v[key])
                facts.append(_fact(f"verdict:{key}", f"{label}: {CATEGORY_LABEL[v[key]]}", row["change_pp"],
                                   f"{row['change_pp']:+.1f} pp complaint share",
                                   f"{label} topic: {CATEGORY_LABEL[v[key]].lower()}."))
        answer = (f"{period}: negative share {facts[0]['display']}, average rating {facts[2]['display']}"
                  + (f"; most improved {CATEGORY_LABEL[v['most_improved']]}" if v["most_improved"] else "")
                  + (f"; most deteriorated {CATEGORY_LABEL[v['most_deteriorated']]}" if v["most_deteriorated"] else "")
                  + ".")

    elif intent == "review_search":
        filters = ReviewFilters(q=p.search, platform=p.platforms, language=p.languages,
                                category=p.categories if not p.search else [],
                                sentiment=[p.sentiment] if p.sentiment else [])
        _, total = list_pool_reviews(db, workspace_id, filters, week_start=start, analysis_id=analysis_id,
                                     page=1, page_size=1)
        label = f'Reviews mentioning "{p.search}"' if p.search else "Matching reviews"
        facts.append(_fact("matches", label, total, str(total),
                           "Matching reviews are listed below." if total else "No review matches."))
        answer = f"{total} reviews match ({period})."
        review_filters = {k: v for k, v in (("q", p.search), ("platform", p.platforms), ("language", p.languages),
                                            ("category", filters.category), ("sentiment", filters.sentiment)) if v}

    return {"status": "answered", "period": period, "facts": facts, "answer": answer, "filters": review_filters,
            "modes": pool.modes, "start": start}


def _examples(db: Session, workspace_id: str, analysis_id: str | None, filters: dict[str, Any],
              start: date | None, week_all: bool) -> list[dict[str, Any]]:
    if not filters:
        return []
    f = ReviewFilters(**filters)
    items, _ = list_pool_reviews(db, workspace_id, f, week_start=None if week_all else start,
                                 analysis_id=analysis_id, page=1, page_size=5)
    items.sort(key=lambda i: URGENCY_RANK.get(i.urgency or "", 3))
    return [{"id": i.id, "review_id": i.review_id, "date": i.date, "platform": i.platform, "rating": i.rating,
             "sentiment": i.sentiment, "category": i.category, "urgency": i.urgency, "language": i.language,
             "excerpt": i.review_text[:240]} for i in items]


def _wording(question: str, intent: str, facts: list[dict[str, Any]], modes: list[str]) -> dict[str, Any] | None:
    provider = provider_for_modes(modes)
    if provider is None or not facts:
        return None
    import json

    known = {f["id"] for f in facts}
    safe_question = question.replace("<", "‹").replace(">", "›")

    def checked(raw: Any) -> AskWording:
        out = raw if isinstance(raw, AskWording) else AskWording.model_validate(raw)
        check_digit_free(out.answer)
        return out.model_copy(update={"fact_ids": check_cited(out.fact_ids, known)})

    try:
        chain = ask_prompt | model_for(provider, AskWording) | RunnableLambda(checked, name="ask_guardrails")
    except LiveAIDisabled:
        return None
    settings = get_settings()
    inputs = {"intent": intent, "question": safe_question,
              "facts": "\n".join(json.dumps(f, ensure_ascii=False, default=str) for f in facts)}
    outcome = run_bounded(lambda: chain.invoke(inputs), timeout=settings.ai_timeout_seconds,
                          retries=settings.ai_max_retries, backoff=settings.ai_backoff_seconds)
    if not outcome.ok or outcome.value is None:
        return None
    return {"text": outcome.value.answer, "fact_ids": outcome.value.fact_ids, "mode": provider.mode,
            "provider": provider.name}


def ask(db: Session, workspace_id: str, question: str, analysis_id: str | None = None) -> dict[str, Any]:
    question = " ".join(question.split())[:MAX_QUESTION]
    if len(question) < 3:
        raise ApiError(422, "validation_error", "Ask a question about your feedback.",
                       [{"row": None, "field": "question", "code": "too_short", "message": "at least 3 characters"}])
    _check_rate(workspace_id)
    p = parse(question)
    base = {"question": question, "intent": p.intent, "suggestions": SUGGESTIONS[:4],
            "slots": {"week": p.week, "week_date": p.week_date, "platforms": p.platforms, "categories": p.categories,
                      "languages": p.languages, "sentiment": p.sentiment, "search": p.search}}
    if p.intent is None:
        return {**base, "status": "unsupported", "period": None, "facts": [], "answer":
                "I can answer questions about sentiment, complaints, praise, urgent reviews, topics, aspects, "
                "platforms, languages, week-over-week changes, or find reviews. Try one of these:",
                "wording": None, "reviews": [], "drilldown": None}
    result = execute(db, workspace_id, p, analysis_id)
    wording = _wording(question, p.intent, result["facts"], result["modes"]) if result["status"] == "answered" else None
    filters = result["filters"]
    start = result.get("start")
    week_all = p.week == "all" or start is None
    drill = None
    if filters:
        drill = {k: v for k, v in filters.items() if k != "q"}  # never put review text in a URL
        if not week_all and start is not None:
            drill["week_start"] = start
    return {**base, "status": result["status"], "period": result["period"], "facts": result["facts"],
            "answer": result["answer"], "wording": wording, "drilldown": drill,
            "reviews": _examples(db, workspace_id, analysis_id, filters, start, week_all)
            if result["status"] == "answered" else []}
