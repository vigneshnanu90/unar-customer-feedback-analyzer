"""FastAPI application factory (integration entry point)."""

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.errors import install_error_handlers
from app.routers import api, health, intelligence

log = logging.getLogger("unar.http")

DESCRIPTION = """Unar (உணர்) — multilingual customer feedback analytics.

All `/api/v1` routes require the `unar_session` cookie from `POST /api/v1/sessions` and are scoped to that
session's workspace. AI results produced by the fixture provider are labelled `mode: demo`."""


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    stop = thread = None
    if settings.inline_worker:
        from app.worker import start_thread

        thread, stop = start_thread()
        log.info("inline worker started")
    yield
    if stop is not None and thread is not None:
        # Reviews already sent to the model are saved; unstarted ones are released. Do not hold shutdown longer than
        # one model attempt: anything still running keeps its lease and is resumed after it expires.
        stop.set()
        await asyncio.to_thread(thread.join, settings.ai_timeout_seconds + 5)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Unar API", version="1.0.0", description=DESCRIPTION, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware, allow_origins=[settings.frontend_origin], allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type", "Idempotency-Key",
                                                                        "X-Request-ID"],
        expose_headers=["X-Request-ID", "Content-Disposition"],
    )

    @app.middleware("http")
    async def request_id(request: Request, call_next):
        rid = request.headers.get("X-Request-ID", "")[:64] or uuid.uuid4().hex
        request.state.request_id = rid
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        route = request.scope.get("route")
        # Log only method, route template, status and timing — never bodies, review text or cookies.
        log.info("%s %s %s %.0fms rid=%s", request.method, getattr(route, "path", "?"), response.status_code,
                 (time.perf_counter() - started) * 1000, rid)
        return response

    install_error_handlers(app)
    app.include_router(health.router)
    app.include_router(api.router)
    app.include_router(intelligence.router)
    return app


app = create_app()
