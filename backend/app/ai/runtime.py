"""Bounded execution: per-attempt timeout, retries with exponential backoff, error classification."""

import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Generic, TypeVar

from pydantic import ValidationError

from app.ai.guards import GuardrailViolation

T = TypeVar("T")


class AttemptTimeout(TimeoutError):
    pass


def call_with_timeout(fn: Callable[[], T], timeout: float) -> T:
    """Run fn in a daemon thread and stop waiting after `timeout` seconds."""
    out: queue.Queue[tuple[bool, object]] = queue.Queue(maxsize=1)

    def target() -> None:
        try:
            out.put((True, fn()))
        except BaseException as exc:
            out.put((False, exc))

    threading.Thread(target=target, daemon=True, name="unar-ai-attempt").start()
    try:
        ok, value = out.get(timeout=timeout)
    except queue.Empty as exc:
        raise AttemptTimeout(f"attempt exceeded {timeout}s") from exc
    if ok:
        return value  # type: ignore[return-value]
    raise value  # type: ignore[misc]


# Client-library timeouts that are not Python TimeoutErrors (OpenAI SDK, httpx, Google API core).
TIMEOUT_CLASS_NAMES = frozenset({"APITimeoutError", "TimeoutException", "ReadTimeout", "ConnectTimeout",
                                 "WriteTimeout", "PoolTimeout", "DeadlineExceeded"})


def error_code(exc: BaseException) -> str:
    if isinstance(exc, (AttemptTimeout, TimeoutError)) or any(
            c.__name__ in TIMEOUT_CLASS_NAMES for c in type(exc).__mro__):
        return "timeout"
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    text = f"{type(exc).__name__} {exc}".lower()
    if status == 429 or "429" in text or "resourceexhausted" in text or "rate limit" in text or "ratelimit" in text:
        return "rate_limited"
    if type(exc).__name__ == "CostCeilingExceeded":
        return "cost_ceiling"
    if isinstance(exc, GuardrailViolation):
        return "guardrail"
    if isinstance(exc, (ValidationError, ValueError, TypeError, KeyError)) or "outputparser" in text:
        return "malformed_output"
    return "provider_error"


@dataclass
class Outcome(Generic[T]):
    value: T | None
    error: str | None
    attempts: int
    elapsed_seconds: float = 0.0  # wall time across all attempts and backoff
    rejections: list[str] = field(default_factory=list)  # guardrail reasons of attempts that were rejected

    @property
    def ok(self) -> bool:
        return self.value is not None


def run_bounded(
    attempt: Callable[[], T],
    *,
    timeout: float,
    retries: int,
    backoff: float,
    sleep: Callable[[float], None] = time.sleep,
) -> Outcome[T]:
    """One initial attempt plus `retries` retries. Every failure kind is retried; then gives up."""
    last = "provider_error"
    started = time.monotonic()
    for n in range(retries + 1):
        try:
            return Outcome(call_with_timeout(attempt, timeout), None, n + 1, time.monotonic() - started)
        except Exception as exc:
            last = error_code(exc)
            if last == "cost_ceiling":  # deterministic and nothing was sent: retrying cannot help
                return Outcome(None, last, n + 1, time.monotonic() - started)
            if n < retries and backoff > 0:
                sleep(backoff * (2**n))
    return Outcome(None, last, retries + 1, time.monotonic() - started)
