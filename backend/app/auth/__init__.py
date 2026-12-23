"""Anonymous workspace sessions. The raw token lives only in an httpOnly cookie; the DB stores its SHA-256."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import ApiError
from app.models import Workspace, WorkspaceSession, utcnow

COOKIE = "unar_session"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Principal:
    workspace_id: str
    session_id: str


def create_session(db: Session, response: Response) -> tuple[Workspace, WorkspaceSession]:
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    workspace = Workspace(name="Demo workspace")
    db.add(workspace)
    db.flush()
    session = WorkspaceSession(
        workspace_id=workspace.id,
        token_hash=hash_token(token),
        expires_at=utcnow() + timedelta(days=settings.session_days),
    )
    db.add(session)
    db.commit()
    response.set_cookie(
        COOKIE, token, httponly=True, samesite="lax", secure=settings.cookie_secure,
        max_age=settings.session_days * 86400, path="/",
    )
    return workspace, session


def current_principal(request: Request, db: Session = Depends(get_db)) -> Principal:
    """Resolve the caller's workspace. Missing, unknown, revoked or expired sessions are rejected."""
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 200:
        raise ApiError(401, "unauthenticated", "Start a session first.")
    row = db.scalar(select(WorkspaceSession).where(WorkspaceSession.token_hash == hash_token(token)))
    now = utcnow()
    if row is None or row.revoked_at is not None:
        raise ApiError(401, "unauthenticated", "Your session is not valid. Start a new session.")
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=now.tzinfo)
    if expires < now:
        raise ApiError(401, "unauthenticated", "Your session has expired. Start a new session.")
    return Principal(workspace_id=row.workspace_id, session_id=row.id)
