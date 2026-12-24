"""Structured output contracts for both chains. review_id is never part of chain 1 output."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

Sentiment = Literal["positive", "neutral", "negative"]
Category = Literal["food_quality", "delivery", "price", "staff", "packaging", "app"]
Urgency = Literal["low", "medium", "high"]
Language = Literal["English", "Tamil", "Tanglish"]

SENTIMENTS: tuple[str, ...] = ("positive", "neutral", "negative")
CATEGORIES: tuple[str, ...] = ("food_quality", "delivery", "price", "staff", "packaging", "app")
URGENCIES: tuple[str, ...] = ("low", "medium", "high")
LANGUAGES: tuple[str, ...] = ("English", "Tamil", "Tanglish")


class Aspect(BaseModel):
    """One topic a review talks about, with its own sentiment and a verbatim quote from the review as evidence."""

    model_config = ConfigDict(extra="forbid")

    category: Category
    sentiment: Sentiment
    evidence: str = Field(min_length=2, max_length=200,
                          description="Short phrase copied exactly from the review text, in its original language")


class ReviewAnalysis(BaseModel):
    """Chain 1 output for one review."""

    model_config = ConfigDict(extra="forbid")

    sentiment: Sentiment = Field(description="Overall customer sentiment")
    category: Category = Field(description="Main topic of the review")
    urgency: Urgency = Field(
        description="high for illness, wrong order, abuse, refund escalation or safety; medium for other complaints; "
        "low otherwise"
    )
    language: Language = Field(description="Language of the review: English, Tamil (Tamil script) or Tanglish")
    summary: str = Field(min_length=8, max_length=300, description="Exactly one English sentence")
    suggested_reply: str = Field(
        min_length=20, max_length=900,
        description="Polite English reply for a human to review. No refund promises, no claims of completed action.",
    )
    # Not part of the model's output schema: set by the application when it replaced an unsafe suggested reply.
    _reply_replaced: bool = PrivateAttr(default=False)
    _corrections: dict[str, str] = PrivateAttr(default_factory=dict)

    @property
    def corrections(self) -> dict[str, str]:
        """Fields Unar's deterministic rules changed, each with the model's original value."""
        return dict(self._corrections)

    def corrected(self, field: str, value: str) -> "ReviewAnalysis":
        """A copy with `field` set to `value`, remembering the model's original value."""
        out = self.model_copy(update={field: value})
        out._corrections = {**self._corrections, field: self._corrections.get(field, getattr(self, field))}
        out._reply_replaced = self._reply_replaced
        return out

    @property
    def reply_replaced(self) -> bool:
        """True when `suggested_reply` is Unar's safe reply, not the model's own (which broke a reply rule)."""
        return self._reply_replaced
    aspects: list[Aspect] = Field(
        default_factory=list, max_length=6,
        description="Optional: every topic the review mentions (at most one per category), each with its own "
        "sentiment and a verbatim evidence phrase. The main category above stays the single primary topic.",
    )


class ReviewInput(BaseModel):
    """What the worker passes to chain 1. review_id stays outside the prompt and the output."""

    review_id: str
    platform: str
    rating: int
    review_text: str


class Theme(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=90, description="Short theme name without numbers")
    explanation: str = Field(min_length=10, max_length=400, description="One or two sentences without numbers")
    review_ids: list[str] = Field(min_length=1, max_length=200, description="Supporting IDs copied from the input")


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(min_length=10, max_length=200, description="Concrete, doable next step without numbers")
    rationale: str = Field(min_length=10, max_length=400, description="Why, grounded in the cited reviews")
    review_ids: list[str] = Field(min_length=1, max_length=200)


class WeeklyInsights(BaseModel):
    """Chain 2 output. Contains no numbers: all metrics are computed by pandas."""

    model_config = ConfigDict(extra="forbid")

    complaints: list[Theme] = Field(default_factory=list, max_length=6)
    praises: list[Theme] = Field(default_factory=list, max_length=6)
    actions: list[Action] = Field(default_factory=list, max_length=6)


class InsightItem(BaseModel):
    """Compact per-review input for chain 2."""

    id: str
    sentiment: str
    category: str
    urgency: str
    summary: str


ReplyLanguage = Literal["English", "Tamil", "Tanglish"]
REPLY_LANGUAGES: tuple[str, ...] = ("English", "Tamil", "Tanglish")


class ReplyDraftOutput(BaseModel):
    """Suggested reply in one requested language. A draft for a human: never posted automatically."""

    model_config = ConfigDict(extra="forbid")

    reply: str = Field(min_length=20, max_length=900, description="Polite reply written in the requested language")


class NarrativePoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=10, max_length=240, description="One sentence without any digits")
    metric_ids: list[str] = Field(min_length=1, max_length=4, description="IDs copied from the metric table")


class ComparisonNarrativeOutput(BaseModel):
    """Wording for a week-over-week comparison. Holds no numbers: the UI renders them from the cited metrics."""

    model_config = ConfigDict(extra="forbid")

    headline: str = Field(min_length=10, max_length=160, description="One sentence without any digits")
    points: list[NarrativePoint] = Field(min_length=1, max_length=5)


class AskWording(BaseModel):
    """Wording for an Ask Unar answer. Holds no numbers: every figure comes from the cited facts."""

    model_config = ConfigDict(extra="forbid")

    answer: str = Field(min_length=10, max_length=500, description="Two sentences at most, without any digits")
    fact_ids: list[str] = Field(min_length=1, max_length=8, description="IDs copied from the facts table")
