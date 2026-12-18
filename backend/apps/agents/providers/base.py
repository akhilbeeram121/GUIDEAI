"""Shared provider primitives: errors, call budget, timeouts and bounded retries (PRD §12.4–12.5)."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar

T = TypeVar("T")


class ProviderError(Exception):
    code = "provider_error"
    transient = False
    user_message = "The external provider returned an error."

    def __init__(self, message: str | None = None, *, provider: str = "", detail: str | None = None):
        super().__init__(message or self.user_message)
        self.provider = provider
        self.detail = detail

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": str(self), "provider": self.provider, "transient": self.transient}


class ProviderNotConfigured(ProviderError):
    code = "not_configured"
    user_message = "This provider is not configured. Add the credentials in the environment to enable it."


class PaidCallsDisabled(ProviderNotConfigured):
    code = "paid_calls_disabled"
    user_message = "Paid provider calls are disabled. Set GUIDAI_ENABLE_PAID_CALLS=true to allow them."


class ProviderTimeout(ProviderError):
    code = "timeout"
    transient = True
    user_message = "The provider did not respond within the time limit."


class ProviderRateLimited(ProviderError):
    code = "rate_limited"
    transient = True
    user_message = "The provider rate limit was reached."


class ProviderServerError(ProviderError):
    code = "server_error"
    transient = True
    user_message = "The provider had a temporary server error."


class ProviderUnavailable(ProviderError):
    code = "unavailable"
    transient = True
    user_message = "The provider is currently unavailable."


class ProviderAuthError(ProviderError):
    code = "auth_error"
    user_message = "The provider rejected the credentials."


class ProviderBadResponse(ProviderError):
    code = "bad_response"
    user_message = "The provider returned a response that could not be read."


class LLMOutputInvalid(ProviderError):
    code = "invalid_output"
    user_message = "The AI model returned output that failed validation."


class BudgetExhausted(ProviderError):
    code = "budget_exhausted"
    user_message = "The external-call budget for this run was used up."


class QuotaExceeded(ProviderError):
    code = "quota_exceeded"
    user_message = "Your daily usage limit for this provider has been reached."


class CallBudget:
    """Thread-safe cap on external calls per run (default 10, PRD §12.5)."""

    def __init__(self, max_calls: int):
        self.max_calls = max_calls
        self.used = 0
        self._lock = threading.Lock()

    def consume(self) -> None:
        with self._lock:
            if self.used >= self.max_calls:
                raise BudgetExhausted()
            self.used += 1

    @property
    def remaining(self) -> int:
        with self._lock:
            return max(0, self.max_calls - self.used)


class UsageQuota:
    """Shared, thread-safe remaining daily quota for LLM and search calls."""

    def __init__(self, llm_remaining: int | None = None, search_remaining: int | None = None):
        self.llm_remaining = llm_remaining
        self.search_remaining = search_remaining
        self._lock = threading.Lock()

    def take(self, kind: str) -> None:
        with self._lock:
            if kind == "llm" and self.llm_remaining is not None:
                if self.llm_remaining <= 0:
                    raise QuotaExceeded(provider="llm")
                self.llm_remaining -= 1
            if kind == "search" and self.search_remaining is not None:
                if self.search_remaining <= 0:
                    raise QuotaExceeded(provider="search")
                self.search_remaining -= 1


@dataclass
class CallContext:
    """Per-run call accounting shared by agents. Agents never touch the database directly.

    ``child()`` returns a context that shares the run budget and quota but records
    its own usage, so calls can be attributed to the module that made them.
    """

    budget: CallBudget
    timeout: float = 30.0
    retries: int = 1
    quota: UsageQuota = field(default_factory=UsageQuota)
    usage: list[dict[str, Any]] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def child(self) -> CallContext:
        return CallContext(budget=self.budget, timeout=self.timeout, retries=self.retries, quota=self.quota)

    def reserve(self, kind: str) -> None:
        self.quota.take(kind)
        self.budget.consume()
        with self._lock:
            self.usage.append({"kind": kind, "reserved": True})

    def record(self, **entry: Any) -> None:
        with self._lock:
            self.usage.append(entry)

    @property
    def calls_made(self) -> int:
        return sum(1 for u in self.usage if u.get("reserved"))

    @property
    def usage_records(self) -> list[dict[str, Any]]:
        return [u for u in self.usage if not u.get("reserved")]

    @property
    def calls_used(self) -> int:
        return self.budget.used


def call_with_retries(func: Callable[[], T], ctx: CallContext, *, backoff_seconds: float = 0.5) -> T:
    """Run ``func`` with bounded retries for transient errors only."""
    attempt = 0
    while True:
        try:
            return func()
        except ProviderError as exc:
            if not exc.transient or attempt >= ctx.retries:
                raise
            attempt += 1
            time.sleep(backoff_seconds * attempt)
