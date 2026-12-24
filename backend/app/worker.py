"""Resumable analysis worker: `python -m app.worker`.

Safe to stop at any time (Ctrl+C or container stop): on a stop signal the worker sends no new reviews to the model,
saves the ones already in flight, and hands unstarted rows back at once. If the process is killed outright, rows in
flight keep their lease and are resumed by the next worker after it expires.
Also sends due weekly report emails (when enabled) and purges data past the retention window once an hour.
"""

import logging
import signal
import threading
import time

from app import db as dbmod
from app.config import Settings, get_settings
from app.email import configuration_problems
from app.services.processing import process_once
from app.services.report_jobs import process_report_once
from app.services.retention import purge_expired
from app.services.schedules import process_email_once

log = logging.getLogger("unar.worker")
PURGE_EVERY_SECONDS = 3600


def email_status(settings: Settings) -> str:
    """One line for the worker log: provider, scheduled sending and readiness (setting names only, no values)."""
    problems = configuration_problems(settings)
    scheduled = "on" if settings.scheduled_email_enabled else "off"
    if settings.email_provider == "disabled":
        return "provider=disabled (no email is sent" + (
            "; UNAR_SCHEDULED_EMAIL_ENABLED has no effect)" if settings.scheduled_email_enabled else ")")
    state = "ready" if not problems else "not ready: " + "; ".join(problems)
    return f"provider={settings.email_provider} scheduled={scheduled} {state}"


def run(stop: threading.Event) -> None:
    settings = get_settings()
    factory = dbmod.session_factory()
    last_purge = 0.0
    log.info("worker started (provider=%s, batch=%s, concurrency=%s)", settings.ai_provider, settings.ai_batch_size,
             settings.ai_max_concurrency)
    log.info("email: %s", email_status(settings))
    while not stop.is_set():
        try:
            if time.monotonic() - last_purge > PURGE_EVERY_SECONDS:
                with factory() as db:
                    result = purge_expired(db, settings.retention_days)
                log.info("retention purge: %s", result)
                last_purge = time.monotonic()
            # Report insights first: a user is waiting on the page; review batches are resumable background work.
            if (not process_report_once(factory, settings) and not process_once(factory, settings, stop=stop)
                    and not process_email_once(factory, settings)):
                stop.wait(settings.worker_poll_seconds)
        except Exception:
            log.exception("worker iteration failed; retrying")
            stop.wait(max(settings.worker_poll_seconds, 2.0))


def start_thread() -> tuple[threading.Thread, threading.Event]:
    stop = threading.Event()
    thread = threading.Thread(target=run, args=(stop,), daemon=True, name="unar-inline-worker")
    thread.start()
    return thread, stop


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    run(stop)


if __name__ == "__main__":
    main()
