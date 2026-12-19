"""Search provider adapters (Tavily Search API as replaceable default).

``FixtureSearchProvider`` exists only for the explicitly enabled demo/test mode.
Every result it returns is flagged ``is_demo`` and labelled "Demo data" in the UI
and exports. Live mode never substitutes fixtures.
"""

from __future__ import annotations

import json
import ssl
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from django.conf import settings

from apps.agents.providers.base import (
    CallContext,
    PaidCallsDisabled,
    ProviderAuthError,
    ProviderBadResponse,
    ProviderError,
    ProviderNotConfigured,
    ProviderRateLimited,
    ProviderServerError,
    ProviderTimeout,
    ProviderUnavailable,
    call_with_retries,
)

FIXTURE_PATH = Path(__file__).with_name("fixtures") / "search_fixtures.json"


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str
    publisher: str
    published: str = ""
    rank: int = 0
    query: str = ""
    is_demo: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def hostname(url: str) -> str:
    try:
        host = urlparse(url).hostname or ""
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


class UnavailableSearchProvider:
    name = "none"

    def __init__(self, error: ProviderError):
        self._error = error

    def is_available(self) -> bool:
        return False

    def status(self) -> dict[str, Any]:
        return {"provider": self.name, "available": False, "reason": self._error.code, "message": str(self._error)}

    def search(self, query: str, *, ctx: CallContext, count: int = 8) -> list[SearchResult]:
        raise self._error


_COUNTRY_NAMES = {
    "IN": "india",
    "US": "united states",
    "GB": "united kingdom",
    "UK": "united kingdom",
    "CA": "canada",
    "AU": "australia",
    "SG": "singapore",
    "AE": "united arab emirates",
}


class TavilySearchProvider:
    name = "tavily"

    def __init__(self, *, api_key: str, endpoint: str, country: str = "IN", transport: httpx.BaseTransport | None = None):
        self._api_key = api_key
        self.endpoint = endpoint
        self.country = country
        self._transport = transport

    def is_available(self) -> bool:
        return bool(self._api_key)

    def status(self) -> dict[str, Any]:
        return {"provider": self.name, "available": self.is_available(), "endpoint": self.endpoint, "country": self.country}

    def _post(self, query: str, count: int, ctx: CallContext) -> dict[str, Any]:
        ctx.reserve("search")
        started = time.perf_counter()
        payload: dict[str, Any] = {
            "query": query,
            "max_results": max(1, min(count, 20)),
            "search_depth": "basic",
            "topic": "general",
        }
        country_name = _COUNTRY_NAMES.get((self.country or "").upper())
        if country_name:
            payload["country"] = country_name
        try:
            verify = ssl.create_default_context() if self._transport is None else True
            with httpx.Client(timeout=ctx.timeout, transport=self._transport, verify=verify) as client:
                response = client.post(
                    self.endpoint,
                    json=payload,
                    headers={
                        "Accept": "application/json",
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {self._api_key}",
                    },
                )
        except httpx.TimeoutException as exc:
            ctx.record(kind="search", provider=self.name, success=False, error_code="timeout", duration_ms=int((time.perf_counter() - started) * 1000))
            raise ProviderTimeout(provider=self.name) from exc
        except httpx.HTTPError as exc:
            ctx.record(kind="search", provider=self.name, success=False, error_code="unavailable", duration_ms=int((time.perf_counter() - started) * 1000))
            raise ProviderUnavailable(provider=self.name, detail=type(exc).__name__) from exc
        duration_ms = int((time.perf_counter() - started) * 1000)
        status = response.status_code
        if status in (401, 403):
            ctx.record(kind="search", provider=self.name, success=False, error_code="auth_error", duration_ms=duration_ms)
            raise ProviderAuthError(provider=self.name)
        if status == 429:
            ctx.record(kind="search", provider=self.name, success=False, error_code="rate_limited", duration_ms=duration_ms)
            raise ProviderRateLimited(provider=self.name)
        if status >= 500:
            ctx.record(kind="search", provider=self.name, success=False, error_code="server_error", duration_ms=duration_ms)
            raise ProviderServerError(provider=self.name, detail=str(status))
        if status >= 400:
            ctx.record(kind="search", provider=self.name, success=False, error_code="bad_request", duration_ms=duration_ms)
            raise ProviderBadResponse(f"Search request rejected (HTTP {status}).", provider=self.name)
        try:
            data = response.json()
        except ValueError as exc:
            ctx.record(kind="search", provider=self.name, success=False, error_code="bad_response", duration_ms=duration_ms)
            raise ProviderBadResponse(provider=self.name) from exc
        ctx.record(kind="search", provider=self.name, success=True, duration_ms=duration_ms)
        return data

    def search(self, query: str, *, ctx: CallContext, count: int = 8) -> list[SearchResult]:
        if not self.is_available():
            raise ProviderNotConfigured(provider=self.name)
        data = call_with_retries(lambda: self._post(query, count, ctx), ctx)
        results = []
        for index, item in enumerate(data.get("results") or []):
            url = str(item.get("url") or "")
            title = str(item.get("title") or "").strip()
            if not url.startswith(("http://", "https://")) or not title:
                continue
            publisher = hostname(url)
            results.append(
                SearchResult(
                    title=title[:400],
                    url=url[:1000],
                    snippet=str(item.get("content") or "")[:1200],
                    publisher=publisher[:200],
                    published=str(item.get("published_date") or "")[:60],
                    rank=index + 1,
                    query=query,
                )
            )
        return results


class FixtureSearchProvider:
    """Demo-only provider returning clearly labelled fixture results (PRD §30 local fixture mode)."""

    name = "fixture"

    def __init__(self, *, fail: bool = False):
        self.fail = fail
        self._fixtures = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    def is_available(self) -> bool:
        return True

    def status(self) -> dict[str, Any]:
        return {"provider": self.name, "available": True, "demo": True, "simulated_failure": self.fail}

    def search(self, query: str, *, ctx: CallContext, count: int = 8) -> list[SearchResult]:
        ctx.reserve("search")
        if self.fail:
            ctx.record(kind="search", provider=self.name, success=False, error_code="unavailable", duration_ms=0)
            raise ProviderUnavailable("Simulated search outage (demo mode).", provider=self.name)
        ctx.record(kind="search", provider=self.name, success=True, duration_ms=0)
        lowered = query.lower()
        bucket = "general"
        for key in ("market", "competitors"):
            spec = self._fixtures["buckets"][key]
            if any(word in lowered for word in spec["match"]):
                bucket = key
                break
        items = self._fixtures["buckets"].get(bucket, self._fixtures["buckets"]["general"])["results"]
        results = []
        for index, item in enumerate(items[:count]):
            results.append(
                SearchResult(
                    title=f"[Demo] {item['title']}",
                    url=item["url"],
                    snippet=item["snippet"],
                    publisher=item.get("publisher", "Demo fixture"),
                    published=item.get("published", ""),
                    rank=index + 1,
                    query=query,
                    is_demo=True,
                )
            )
        return results


_TEST_OVERRIDE: Any = None


def set_test_search_provider(provider: Any) -> None:
    global _TEST_OVERRIDE
    _TEST_OVERRIDE = provider


def get_search_provider(*, simulate_failure: bool = False) -> Any:
    if _TEST_OVERRIDE is not None:
        return _TEST_OVERRIDE
    cfg = settings.GUIDAI["SEARCH"]
    provider = cfg["PROVIDER"]
    if provider == "fixture":
        if not settings.GUIDAI["DEMO_MODE"]:
            return UnavailableSearchProvider(
                ProviderNotConfigured("Fixture search is only allowed when GUIDAI_DEMO_MODE=true.", provider="fixture")
            )
        return FixtureSearchProvider(fail=simulate_failure)
    if provider == "tavily":
        if not cfg["TAVILY_API_KEY"]:
            return UnavailableSearchProvider(ProviderNotConfigured("GUIDAI_TAVILY_API_KEY is not set.", provider="tavily"))
        if not settings.GUIDAI["ENABLE_PAID_CALLS"]:
            return UnavailableSearchProvider(PaidCallsDisabled(provider="tavily"))
        return TavilySearchProvider(api_key=cfg["TAVILY_API_KEY"], endpoint=cfg["TAVILY_ENDPOINT"], country=cfg["COUNTRY"])
    return UnavailableSearchProvider(ProviderNotConfigured("No search provider is configured (GUIDAI_SEARCH_PROVIDER=none).", provider="none"))
