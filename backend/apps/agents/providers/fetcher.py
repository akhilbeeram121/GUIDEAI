"""Allow-listed public page fetcher and text extractor (PRD §28.2–28.3).

* Only approved domains are fetched; every redirect hop is re-checked.
* Page content is treated as data. Embedded instructions are never executed;
  the extracted text is passed to the model only as quoted source material.
"""

from __future__ import annotations

import re
import ssl
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx
from django.conf import settings

from apps.agents.providers.base import CallContext, ProviderBadResponse, ProviderError, ProviderTimeout, ProviderUnavailable


class DomainNotAllowed(ProviderError):
    code = "domain_not_allowed"
    user_message = "The page is outside the approved source domains."


@dataclass
class FetchedPage:
    url: str
    final_url: str
    status_code: int
    title: str
    text: str


def is_allowed(url: str, allowed: list[str] | None = None) -> bool:
    allowed = allowed if allowed is not None else settings.GUIDAI["FETCH"]["ALLOWED_DOMAINS"]
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    return any(host == domain or host.endswith("." + domain) for domain in allowed)


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "iframe", "template"}
    BLOCK = {"p", "div", "li", "br", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "td"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title = ""
        self._skip_depth = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip_depth += 1
        if tag == "title":
            self._in_title = True
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip_depth:
            self._skip_depth -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._skip_depth:
            return
        if self._in_title:
            self.title += data
            return
        self.parts.append(data)


def html_to_text(html: str) -> tuple[str, str]:
    parser = _TextExtractor()
    parser.feed(html)
    text = "".join(parser.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return parser.title.strip(), text.strip()


def fetch_page(url: str, *, ctx: CallContext, transport: httpx.BaseTransport | None = None) -> FetchedPage:
    cfg = settings.GUIDAI["FETCH"]
    if not is_allowed(url):
        raise DomainNotAllowed(provider="fetcher", detail=url)
    ctx.reserve("fetch")
    current = url
    started = time.perf_counter()
    verify = ssl.create_default_context() if transport is None else True
    with httpx.Client(timeout=ctx.timeout, follow_redirects=False, transport=transport, verify=verify,
                      headers={"User-Agent": "GuidAI-SourceCheck/1.0 (+owner-verification)"}) as client:
        for _ in range(cfg["MAX_REDIRECTS"] + 1):
            try:
                response = client.get(current)
            except httpx.TimeoutException as exc:
                ctx.record(kind="fetch", provider="fetcher", success=False, error_code="timeout", duration_ms=int((time.perf_counter() - started) * 1000))
                raise ProviderTimeout(provider="fetcher") from exc
            except httpx.HTTPError as exc:
                ctx.record(kind="fetch", provider="fetcher", success=False, error_code="unavailable", duration_ms=int((time.perf_counter() - started) * 1000))
                raise ProviderUnavailable(provider="fetcher", detail=type(exc).__name__) from exc
            if response.is_redirect:
                location = response.headers.get("location", "")
                nxt = urljoin(current, location)
                if not is_allowed(nxt):
                    raise DomainNotAllowed("Redirect to a non-approved domain was blocked.", provider="fetcher", detail=nxt)
                current = nxt
                continue
            break
        else:
            raise ProviderBadResponse("Too many redirects.", provider="fetcher")
    duration_ms = int((time.perf_counter() - started) * 1000)
    ctx.record(kind="fetch", provider="fetcher", success=response.status_code < 400, duration_ms=duration_ms,
               error_code="" if response.status_code < 400 else f"http_{response.status_code}")
    content_type = response.headers.get("content-type", "")
    body = response.content[: cfg["MAX_BYTES"]]
    if "html" in content_type or "text/plain" in content_type or not content_type:
        title, text = html_to_text(body.decode(response.encoding or "utf-8", errors="replace"))
    else:
        title, text = "", ""
    return FetchedPage(url=url, final_url=current, status_code=response.status_code, title=title, text=text[:20000])
