"""Deterministic demo models for the customer-intelligence chains (replies, comparison wording, Ask Unar wording).

Like `app.ai.fixture`, each one sits behind the same prompt and validation as a live model: it reads the rendered
prompt and returns the structured object, so prompt rendering and guardrails are exercised offline. Output is
labelled demo / fixture wherever it is shown.
"""

import json
import re
from typing import Any

from langchain_core.prompt_values import PromptValue
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import BaseModel

from app.ai.schemas import AskWording, ComparisonNarrativeOutput, NarrativePoint, ReplyDraftOutput

TOPIC = {
    "English": {"food_quality": "the food", "delivery": "the delivery", "price": "our pricing",
                "staff": "our staff", "packaging": "the packaging", "app": "ordering on our app"},
    "Tamil": {"food_quality": "உணவு", "delivery": "டெலிவரி", "price": "விலை", "staff": "எங்கள் ஊழியர்கள்",
              "packaging": "பேக்கிங்", "app": "எங்கள் ஆப்"},
    "Tanglish": {"food_quality": "food", "delivery": "delivery", "price": "price", "staff": "staff",
                 "packaging": "packing", "app": "app"},
}

REPLIES = {
    "English": {
        "positive": "Thank you so much for your kind words about {topic}! We are delighted you enjoyed it, and we "
                    "look forward to serving you again soon.",
        "neutral": "Thank you for sharing your feedback about {topic}. We would love to hear what would make your "
                   "next order better, so please let us know.",
        "negative": "We are sorry about your experience with {topic}, and thank you for telling us. Please share "
                    "your order details with our support team so we can look into this carefully and get back to you.",
        "high": "We are very sorry to hear this and we take it seriously. Please share your order details and "
                "contact number with our support team today so a manager can look into it and get back to you "
                "personally.",
    },
    "Tamil": {
        "positive": "{topic} பற்றிய உங்கள் அன்பான வார்த்தைகளுக்கு மிக்க நன்றி! நீங்கள் மகிழ்ந்தது எங்களுக்குப் பெரும் "
                    "மகிழ்ச்சி. மீண்டும் உங்களுக்குச் சேவை செய்ய ஆவலுடன் காத்திருக்கிறோம்.",
        "neutral": "{topic} பற்றிய உங்கள் கருத்தைப் பகிர்ந்ததற்கு நன்றி. அடுத்த முறை உங்கள் அனுபவத்தை இன்னும் "
                   "சிறப்பாக்க நாங்கள் என்ன செய்யலாம் என்று தயவுசெய்து தெரிவியுங்கள்.",
        "negative": "{topic} தொடர்பாக உங்களுக்கு ஏற்பட்ட அனுபவத்திற்கு வருந்துகிறோம், இதைத் தெரிவித்ததற்கு நன்றி. "
                    "உங்கள் ஆர்டர் விவரங்களை எங்கள் உதவிக் குழுவுடன் பகிர்ந்தால், நாங்கள் இதைக் கவனமாகப் பார்த்து "
                    "உங்களைத் தொடர்புகொள்வோம்.",
        "high": "இதைக் கேட்டு மிகவும் வருந்துகிறோம், இதை நாங்கள் தீவிரமாக எடுத்துக்கொள்கிறோம். உங்கள் ஆர்டர் "
                "விவரங்களையும் தொடர்பு எண்ணையும் இன்றே எங்கள் உதவிக் குழுவுடன் பகிருங்கள்; ஒரு மேலாளர் இதைப் "
                "பார்த்து உங்களை நேரடியாகத் தொடர்புகொள்வார்.",
    },
    "Tanglish": {
        "positive": "{topic} pathi neenga sonna anbana vaarthaigalukku romba nandri! Ungalukku pidichadhu engalukku "
                    "romba santhosham. Seekiram meendum ungalukku serve panna kaathirukkom.",
        "neutral": "{topic} pathi ungal feedback share pannadhukku nandri. Next time innum better-aa irukka naanga "
                   "enna pannalaam-nu engakitta sollunga.",
        "negative": "{topic} vishayathula ungalukku nadandhadhukku romba varuthapadrom, sonnadhukku nandri. Ungal "
                    "order details-a engal support team-kitta share pannunga, naanga idha kavanamaa paathuttu ungala "
                    "contact pannuvom.",
        "high": "Idha kettu romba varuthapadrom, idha naanga serious-aa eduthukkarom. Ungal order details matrum "
                "contact number-a inniki engal support team-kitta share pannunga, oru manager idha paathuttu ungala "
                "neradiyaa contact pannuvaanga.",
    },
}

_LANG = re.compile(r"Write the reply in (English|Tamil|Tanglish)")
_META = re.compile(r"Sentiment: (\w+); urgency: (\w+); topic: (\w+)")


def fixture_reply(language: str, sentiment: str, urgency: str, category: str) -> str:
    tone = "high" if urgency == "high" else sentiment if sentiment in ("positive", "neutral") else "negative"
    topic = TOPIC[language].get(category, TOPIC[language]["food_quality"])
    text = REPLIES[language][tone].format(topic=topic)
    return text[0].upper() + text[1:] if language != "Tamil" else text


def _reply(prompt: PromptValue) -> ReplyDraftOutput:
    rendered = prompt.to_string()
    lang = _LANG.search(rendered)
    meta = _META.search(rendered)
    language = lang.group(1) if lang else "English"
    sentiment, urgency, category = meta.groups() if meta else ("neutral", "low", "food_quality")
    return ReplyDraftOutput(reply=fixture_reply(language, sentiment, urgency, category))


def _json_lines(rendered: str) -> list[dict[str, Any]]:
    out = []
    for line in rendered.splitlines():
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


VERB = {("improved", "down"): "fell, an improvement", ("improved", "up"): "rose, an improvement",
        ("deteriorated", "up"): "rose, which is worse", ("deteriorated", "down"): "fell, which is worse",
        ("changed", "up"): "rose", ("changed", "down"): "fell", ("new", "up"): "appeared for the first time"}


def _narrative(prompt: PromptValue) -> ComparisonNarrativeOutput:
    rows = [r for r in _json_lines(prompt.to_string()) if r.get("assessment") in
            ("improved", "deteriorated", "changed", "new")]
    rows.sort(key=lambda r: (r.get("polarity") == "neutral", r.get("low_sample", False), -abs(r.get("magnitude", 0))))
    better = next((r for r in rows if r["assessment"] == "improved"), None)
    worse = next((r for r in rows if r["assessment"] == "deteriorated"), None)
    if better and worse:
        headline = f"{better['label']} improved while {worse['label'].lower()} got worse than the previous week."
    elif worse:
        headline = f"{worse['label']} got worse than the previous week."
    elif better:
        headline = f"{better['label']} improved compared with the previous week."
    else:
        headline = "Customer feedback was broadly steady compared with the previous week."
    points = []
    for r in rows[:4]:
        verb = VERB.get((r["assessment"], r.get("direction", "")), "changed")
        caution = " The sample is small, so treat this with caution." if r.get("low_sample") else ""
        points.append(NarrativePoint(text=f"{r['label']} {verb} compared with the previous week.{caution}",
                                     metric_ids=[r["id"]]))
    if not points:
        ids = [r["id"] for r in _json_lines(prompt.to_string())][:1] or ["reviews"]
        points = [NarrativePoint(text="No metric moved enough to call out this week.", metric_ids=ids)]
    return ComparisonNarrativeOutput(headline=headline, points=points)


def _ask(prompt: PromptValue) -> AskWording:
    facts = _json_lines(prompt.to_string())
    said = [f for f in facts if f.get("say")]
    if not said:
        return AskWording(answer="There is not enough analysed feedback to answer this yet.",
                          fact_ids=[facts[0]["id"]] if facts else ["none"])
    top = said[:2]
    return AskWording(answer=" ".join(f["say"] for f in top), fact_ids=[f["id"] for f in top])


_MODELS = {ReplyDraftOutput: _reply, ComparisonNarrativeOutput: _narrative, AskWording: _ask}


def fixture_structured_model(schema: type[BaseModel]) -> Runnable[Any, Any]:
    if schema not in _MODELS:
        raise KeyError(f"no fixture model for {schema.__name__}")
    return RunnableLambda(_MODELS[schema], name=f"unar_fixture_{schema.__name__}")
