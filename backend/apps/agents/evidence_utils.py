"""Helpers for turning search results into evidence records and validating citations."""

from __future__ import annotations

import re
from collections.abc import Iterable

from apps.agents.base_agent import AgentContext, EvidenceItem
from apps.agents.providers.search import SearchResult, hostname

OFFICIAL_SUFFIXES = (".gov.in", ".nic.in", ".gov", ".gov.uk", ".europa.eu", ".gc.ca", ".gov.au", ".sansad.in")
DIRECTORY_DOMAINS = (
    "justdial.com", "zomato.com", "swiggy.com", "tripadvisor.", "magicpin.in", "google.", "yelp.", "sulekha.com",
    "indiamart.com", "wanderlog.com", "restaurantguru.com", "dineout", "eazydiner", "quora.com", "reddit.com",
)
DIRECTORY_TITLE_RE = re.compile(r"\b(?:top\s+\d+|best\s+\d*|list of|directory|near me|\d+\s+best)\b", re.IGNORECASE)


def source_confidence(url: str, is_demo: bool) -> str:
    if is_demo:
        return "low"
    host = hostname(url)
    if host == "sansad.in" or host.endswith(OFFICIAL_SUFFIXES):
        return "high"
    return "medium" if host.endswith((".org", ".org.in", ".edu", ".ac.in", ".res.in")) else "low"


def geographic_relevance(text: str, profile: dict) -> str:
    location = profile.get("location") or {}
    lowered = text.lower()
    city = (location.get("city") or "").lower()
    state = (location.get("state") or "").lower()
    if city and city in lowered:
        return f"{location.get('city')} (local)"
    if state and state in lowered:
        return f"{location.get('state')} (state)"
    if "india" in lowered or "indian" in lowered:
        return "India (national)"
    return "Not stated in source"


def evidence_from_results(ctx: AgentContext, results: Iterable[SearchResult], *, claim: str, seen_urls: set[str]) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    for result in results:
        if result.url in seen_urls:
            continue
        seen_urls.add(result.url)
        text = f"{result.title} {result.snippet}"
        items.append(
            EvidenceItem(
                ref=ctx.next_ref("E"),
                source_title=result.title,
                url=result.url,
                publisher=result.publisher or hostname(result.url),
                source_type="demo_fixture" if result.is_demo else "web_search",
                excerpt=result.snippet,
                accessed_at=ctx.now.isoformat(),
                claim=claim,
                published_at=result.published,
                geographic_relevance=geographic_relevance(text, ctx.profile),
                confidence=source_confidence(result.url, result.is_demo),
                limitations="Search result snippet; the full page was not reviewed." if not result.is_demo else "Demo data — fictional source for local testing.",
                query=result.query,
                is_demo=result.is_demo,
            )
        )
    return items


def is_directory(item: EvidenceItem) -> bool:
    host = hostname(item.url)
    if any(domain in host for domain in DIRECTORY_DOMAINS):
        return True
    if "/directory" in item.url:
        return True
    return bool(DIRECTORY_TITLE_RE.search(item.source_title))


def valid_refs(refs: Iterable[str], allowed: set[str]) -> list[str]:
    return [ref for ref in refs if ref in allowed]


def normalized(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def text_supported(fragment: str, source_text: str) -> bool:
    """True when every meaningful word of ``fragment`` appears in ``source_text``."""
    words = [w for w in re.findall(r"[\w₹$€£.,]+", normalized(fragment)) if len(w) > 2]
    haystack = normalized(source_text)
    return bool(words) and all(w.strip(".,") in haystack for w in words)
