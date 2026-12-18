"""Test-only provider doubles. They are never used by the application at runtime."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from apps.agents.providers.base import CallContext, ProviderError, ProviderUnavailable
from apps.agents.providers.llm import LLMResult
from apps.agents.providers.search import SearchResult


class FakeSearch:
    """Returns canned results per query keyword; can simulate outages."""

    name = "fake_search"

    def __init__(self, results: dict[str, list[dict[str, str]]] | None = None, *, fail: bool = False, error: ProviderError | None = None):
        self.results = results or {}
        self.fail = fail
        self.error = error
        self.queries: list[str] = []

    def is_available(self) -> bool:
        return True

    def status(self) -> dict[str, Any]:
        return {"provider": self.name, "available": True}

    def search(self, query: str, *, ctx: CallContext, count: int = 8) -> list[SearchResult]:
        ctx.reserve("search")
        self.queries.append(query)
        if self.fail:
            raise self.error or ProviderUnavailable("Simulated outage", provider=self.name)
        lowered = query.lower()
        for key, items in self.results.items():
            if key in lowered:
                return [
                    SearchResult(title=i["title"], url=i["url"], snippet=i.get("snippet", ""), publisher=i.get("publisher", "example"), rank=n + 1, query=query)
                    for n, i in enumerate(items[:count])
                ]
        return []


class ScriptedLLM:
    """Returns scripted JSON payloads (or raises) in order; records prompts."""

    name = "scripted_llm"
    model = "scripted-model"

    def __init__(self, responses: list[Any] | None = None, *, handler: Callable[[str, str, type[BaseModel]], Any] | None = None):
        self.responses = list(responses or [])
        self.handler = handler
        self.calls: list[dict[str, Any]] = []

    def is_available(self) -> bool:
        return True

    def status(self) -> dict[str, Any]:
        return {"provider": self.name, "available": True, "model": self.model}

    def complete_json(self, *, system: str, user: str, schema: type[BaseModel], schema_name: str, ctx: CallContext) -> LLMResult:
        ctx.reserve("llm")
        self.calls.append({"schema": schema_name, "system": system, "user": user})
        if self.handler is not None:
            payload = self.handler(schema_name, user, schema)
        else:
            if not self.responses:
                raise ProviderUnavailable("No scripted response left", provider=self.name)
            payload = self.responses.pop(0)
        if isinstance(payload, Exception):
            raise payload
        data = schema.model_validate(payload)
        return LLMResult(data=data, provider=self.name, model=self.model, raw=json.dumps(payload))


BAKERY_SEARCH = {
    "market demand": [
        {"title": "Bakery demand rising in Andhra Pradesh cities", "url": "https://news.example.com/ap-bakery-demand", "snippet": "Demand for fresh bread and cakes is growing in Vijayawada and other cities.", "publisher": "news.example.com"},
        {"title": "Consumers prefer fresh puffs for breakfast", "url": "https://research.example.org/puffs", "snippet": "A survey shows office workers prefer puffs bought near offices.", "publisher": "research.example.org"},
    ],
    "customer demand": [
        {"title": "Bread consumption trends India", "url": "https://stats.example.org/bread", "snippet": "Packaged bread consumption in India has increased.", "publisher": "stats.example.org"},
    ],
    "challenges": [
        {"title": "Rising flour prices hit small bakeries", "url": "https://news.example.com/flour", "snippet": "Flour and butter prices increased this year, a challenge for small bakeries.", "publisher": "news.example.com"},
    ],
    "bakeries in": [
        {"title": "Sunrise Bakery - Fresh bread in Vijayawada", "url": "https://sunrise-bakery.example.com", "snippet": "Sunrise Bakery in Vijayawada sells plain bread at ₹45 per loaf and takes WhatsApp orders.", "publisher": "sunrise-bakery.example.com"},
        {"title": "Top 10 bakeries in Vijayawada - Directory", "url": "https://www.justdial.com/Vijayawada/Bakeries", "snippet": "List of bakeries in Vijayawada.", "publisher": "justdial.com"},
    ],
    "prices menu": [
        {"title": "Cake Corner | Custom cakes Vijayawada", "url": "https://cakecorner.example.com", "snippet": "Cake Corner offers custom birthday cakes delivered through Swiggy.", "publisher": "cakecorner.example.com"},
    ],
}
