"""Multilingual suggested replies: generated on request, cached, edited separately, never posted.

- One draft per (review, language). `generated_text` is the model's (or the demo fixture's) text; `edited_text` is
  the person's edit. Regenerating replaces `generated_text` only: an edit is never overwritten by the system.
- Generation is cached by a fingerprint of everything the reply depends on: the review text, rating, platform and
  classification, the language, the provider (with its model) and the reply prompt version. Asking again for the
  same draft returns the cached text without calling the model.
- Only one generation per draft runs at a time: a request claims the draft with a conditional update (or the unique
  insert); a second simultaneous request gets 409 `reply_in_progress`. A claim older than CLAIM_SECONDS is stale
  and may be taken over, so a crashed request never blocks a draft for good.
- Unar never publishes a reply anywhere. Drafts are for a person to copy, edit and post themselves.
"""

import hashlib
import json
from datetime import timedelta
from typing import Any

from langchain_core.runnables import RunnableLambda
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.guards import check_reply
from app.ai.prompts import LANGUAGE_INSTRUCTIONS, REPLY_PROMPT_VERSION, escape_review_text, reply_prompt
from app.ai.providers import LiveAIDisabled, Provider, model_for
from app.ai.runtime import run_bounded
from app.ai.schemas import REPLY_LANGUAGES, ReplyDraftOutput
from app.auth import Principal
from app.config import Settings, get_settings
from app.errors import ApiError
from app.models import ReplyDraft, ReviewResult, as_utc, utcnow
from app.services.processing import provider_for
from app.services.reviews import get_review

CLAIM_SECONDS = 120
MAX_GENERATIONS_PER_MINUTE = 30  # drafts started per workspace per minute: bounds cost and abuse
REGENERATE_COOLDOWN_SECONDS = 10  # per draft, so one draft cannot be regenerated in a tight loop
MAX_EDIT_CHARS = 2000


def resolve_language(row: ReviewResult, requested: str) -> str:
    if requested == "original":
        return row.language if row.language in REPLY_LANGUAGES else "English"
    if requested not in REPLY_LANGUAGES:
        raise ApiError(422, "validation_error", "Unsupported reply language.",
                       [{"row": None, "field": "language", "code": "invalid", "message": requested}])
    return requested


def fingerprint(row: ReviewResult, language: str, provider_name: str) -> str:
    payload = [row.review_text, row.rating, row.platform, row.sentiment, row.category, row.urgency, row.language,
               language, provider_name, REPLY_PROMPT_VERSION]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()


def draft_out(draft: ReplyDraft | None, language: str, current_fp: str | None) -> dict[str, Any]:
    if draft is None:
        return {"language": language, "status": "not_generated", "generated_text": None, "edited_text": None,
                "text": None, "is_edited": False, "stale": False, "provider": None, "mode": None,
                "generated_at": None, "edited_at": None, "last_error": None}
    stale = bool(draft.generated_text) and current_fp is not None and draft.fingerprint != current_fp
    return {
        "language": language, "status": draft.status, "generated_text": draft.generated_text,
        "edited_text": draft.edited_text, "text": draft.edited_text or draft.generated_text,
        "is_edited": draft.edited_text is not None, "stale": stale, "provider": draft.provider, "mode": draft.mode,
        "generated_at": as_utc(draft.generated_at), "edited_at": as_utc(draft.edited_at),
        "last_error": draft.last_error,
    }


def _drafts(db: Session, row: ReviewResult) -> dict[str, ReplyDraft]:
    found = db.scalars(select(ReplyDraft).where(ReplyDraft.review_result_id == row.id,
                                                ReplyDraft.workspace_id == row.workspace_id)
                       .execution_options(populate_existing=True)).all()
    return {d.language: d for d in found}


def list_drafts(db: Session, principal: Principal, review_pk: str) -> dict[str, Any]:
    row, analysis = get_review(db, principal, review_pk)
    provider = provider_for(analysis)
    drafts = _drafts(db, row)
    items = [draft_out(drafts.get(lang), lang, fingerprint(row, lang, provider.name) if provider else None)
             for lang in REPLY_LANGUAGES]
    return {"review_id": row.id, "original_language": row.language, "items": items,
            "ai_available": provider is not None, "mode": provider.mode if provider else None}


def _rate_limited(db: Session, workspace_id: str) -> bool:
    since = utcnow() - timedelta(minutes=1)
    recent = db.scalar(select(func.count()).select_from(ReplyDraft).where(
        ReplyDraft.workspace_id == workspace_id, ReplyDraft.started_at >= since)) or 0
    return recent >= MAX_GENERATIONS_PER_MINUTE


def _claim(db: Session, row: ReviewResult, language: str) -> ReplyDraft:
    """Mark the draft as being generated, or raise 409 if another request is generating it right now."""
    now = utcnow()
    stale_before = now - timedelta(seconds=CLAIM_SECONDS)
    existing = _drafts(db, row).get(language)
    if existing is None:
        draft = ReplyDraft(workspace_id=row.workspace_id, review_result_id=row.id, language=language,
                           status="processing", started_at=now)
        db.add(draft)
        try:
            db.commit()
        except IntegrityError:  # a simultaneous request inserted it first
            db.rollback()
            raise ApiError(409, "reply_in_progress", "This reply is already being generated.") from None
        return draft
    result = db.execute(
        update(ReplyDraft)
        .where(ReplyDraft.id == existing.id,
               or_(ReplyDraft.status != "processing", ReplyDraft.started_at.is_(None),
                   and_(ReplyDraft.status == "processing", ReplyDraft.started_at < stale_before)))
        .values(status="processing", started_at=now, last_error=None)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    if result.rowcount != 1:  # type: ignore[attr-defined]
        raise ApiError(409, "reply_in_progress", "This reply is already being generated.")
    db.refresh(existing)
    return existing


def _generate(row: ReviewResult, language: str, provider: Provider, settings: Settings):
    inputs = {"language_instruction": LANGUAGE_INSTRUCTIONS[language], "platform": row.platform,
              "rating": row.rating, "sentiment": row.sentiment, "urgency": row.urgency, "category": row.category,
              "review_text": escape_review_text(row.review_text)}

    def checked(raw: Any) -> str:
        out = raw if isinstance(raw, ReplyDraftOutput) else ReplyDraftOutput.model_validate(raw)
        return check_reply(out.reply, language, row.review_text)

    chain = reply_prompt | model_for(provider, ReplyDraftOutput) | RunnableLambda(checked, name="reply_guardrails")
    return run_bounded(lambda: chain.invoke(inputs), timeout=settings.ai_timeout_seconds,
                       retries=settings.ai_max_retries, backoff=settings.ai_backoff_seconds)


def generate_draft(db: Session, principal: Principal, review_pk: str, requested: str, *, regenerate: bool = False,
                   settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    row, analysis = get_review(db, principal, review_pk)
    if row.state != "done":
        raise ApiError(409, "conflict", "Replies can be drafted only for analysed reviews.")
    language = resolve_language(row, requested)
    provider = provider_for(analysis)
    if provider is None:
        raise ApiError(503, "ai_unavailable", "Reply drafting is not available: the AI provider is not configured.")
    fp = fingerprint(row, language, provider.name)
    existing = _drafts(db, row).get(language)
    if (not regenerate and existing is not None and existing.status == "ready" and existing.fingerprint == fp
            and existing.generated_text):
        return draft_out(existing, language, fp)  # cached: no model call
    last = as_utc(existing.generated_at) if existing is not None else None
    if regenerate and last is not None and utcnow() - last < timedelta(seconds=REGENERATE_COOLDOWN_SECONDS):
        raise ApiError(429, "rate_limited", "This reply was just generated. Wait a few seconds before regenerating.")
    if _rate_limited(db, row.workspace_id):
        raise ApiError(429, "rate_limited", "Too many reply drafts in the last minute. Try again shortly.")

    draft = _claim(db, row, language)
    try:
        outcome = _generate(row, language, provider, settings)
    except LiveAIDisabled:
        outcome = None
    if outcome is not None and outcome.ok and outcome.value is not None:
        values: dict[str, Any] = {"status": "ready", "generated_text": outcome.value, "fingerprint": fp,
                                  "provider": provider.name, "mode": provider.mode,
                                  "prompt_version": REPLY_PROMPT_VERSION, "generated_at": utcnow(), "last_error": None}
    else:
        # Keep any earlier generated text and the human edit; only the state and error code change.
        values = {"status": "ready" if draft.generated_text else "failed",
                  "last_error": ((outcome.error if outcome else None) or "provider_error")[:32]}
    db.execute(update(ReplyDraft).where(ReplyDraft.id == draft.id).values(**values)
               .execution_options(synchronize_session=False))
    db.commit()
    db.refresh(draft)
    out = draft_out(draft, language, fp)
    if outcome is None or not outcome.ok:
        out["last_error"] = values["last_error"]
    return out


def save_edit(db: Session, principal: Principal, review_pk: str, requested: str, text: str | None) -> dict[str, Any]:
    """Store (or, with None, clear) the person's own version of a draft. Never generates or posts anything."""
    row, analysis = get_review(db, principal, review_pk)
    if row.state != "done":
        raise ApiError(409, "conflict", "Replies can be drafted only for analysed reviews.")
    language = resolve_language(row, requested)
    cleaned = None
    if text is not None:
        cleaned = "".join(ch for ch in text if ch in "\n\t" or ch.isprintable()).strip()
        if not cleaned or len(cleaned) > MAX_EDIT_CHARS:
            raise ApiError(422, "validation_error", f"A reply must be 1–{MAX_EDIT_CHARS} characters.",
                           [{"row": None, "field": "text", "code": "length", "message": str(len(cleaned))}])
    draft = _drafts(db, row).get(language)
    if draft is None:
        if cleaned is None:
            return draft_out(None, language, None)
        draft = ReplyDraft(workspace_id=row.workspace_id, review_result_id=row.id, language=language,
                           status="ready")
        db.add(draft)
    draft.edited_text = cleaned
    draft.edited_at = utcnow() if cleaned is not None else None
    db.commit()
    provider = provider_for(analysis)
    return draft_out(draft, language, fingerprint(row, language, provider.name) if provider else None)

