"""Provider-independent LLM adapter with structured (JSON) outputs.

The default implementation speaks the OpenAI-compatible Chat Completions API
(PRD §30). Outputs are validated against Pydantic schemas; invalid JSON is
retried once with validation feedback, then fails gracefully (PRD §24).
"""

from __future__ import annotations

import json
import re
import ssl
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
from django.conf import settings
from pydantic import BaseModel, ValidationError

from apps.agents.providers.base import (
    BudgetExhausted,
    CallContext,
    LLMOutputInvalid,
    PaidCallsDisabled,
    ProviderAuthError,
    ProviderBadResponse,
    ProviderError,
    ProviderNotConfigured,
    ProviderRateLimited,
    ProviderServerError,
    ProviderTimeout,
    ProviderUnavailable,
    QuotaExceeded,
    call_with_retries,
)


@dataclass
class LLMResult:
    data: BaseModel
    provider: str
    model: str
    raw: str
    usage: dict[str, int] = field(default_factory=dict)
    validation_retries: int = 0


class LLMProvider(Protocol):
    name: str
    model: str

    def is_available(self) -> bool: ...

    def status(self) -> dict[str, Any]: ...

    def complete_json(self, *, system: str, user: str, schema: type[BaseModel], schema_name: str, ctx: CallContext) -> LLMResult: ...


def extract_json(text: str) -> str:
    """Return the JSON object contained in a model response (strips code fences/prose)."""
    if text is None:
        raise ValueError("empty response")
    cleaned = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    if cleaned.startswith("{") and cleaned.endswith("}"):
        return cleaned
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object found")
    return cleaned[start : end + 1]


class UnavailableLLMProvider:
    """Represents a missing or disabled LLM configuration. Never fabricates output."""

    model = ""

    def __init__(self, name: str, error: ProviderError):
        self.name = name
        self._error = error

    def is_available(self) -> bool:
        return False

    def status(self) -> dict[str, Any]:
        return {"provider": self.name, "available": False, "reason": self._error.code, "message": str(self._error)}

    def complete_json(self, **_: Any) -> LLMResult:
        raise self._error


class OpenAICompatibleProvider:
    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        response_format: str = "json_object",
        temperature: float = 0.2,
        max_tokens: int = 1800,
        transport: httpx.BaseTransport | None = None,
    ):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.model = model
        self.response_format = response_format
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._transport = transport

    def is_available(self) -> bool:
        return bool(self._api_key and self.model and self.base_url)

    def status(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "available": self.is_available(),
            "model": self.model,
            "base_url": self.base_url,
            "response_format": self.response_format,
        }

    def _response_format(self, schema: type[BaseModel], schema_name: str) -> dict[str, Any] | None:
        if self.response_format == "json_schema":
            return {
                "type": "json_schema",
                "json_schema": {"name": schema_name[:64], "schema": schema.model_json_schema(), "strict": False},
            }
        if self.response_format == "json_object":
            return {"type": "json_object"}
        return None

    def _post(self, payload: dict[str, Any], ctx: CallContext) -> dict[str, Any]:
        ctx.reserve("llm")
        started = time.perf_counter()
        error_code = ""
        try:
            verify = ssl.create_default_context() if self._transport is None else True
            with httpx.Client(timeout=ctx.timeout, transport=self._transport, verify=verify) as client:
                response = client.post(
                    f"{self.base_url}/chat/completions",
                    json=payload,
                    headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
                )
        except httpx.TimeoutException as exc:
            error_code = "timeout"
            raise ProviderTimeout(provider=self.name) from exc
        except httpx.HTTPError as exc:
            error_code = "unavailable"
            raise ProviderUnavailable(provider=self.name, detail=type(exc).__name__) from exc
        finally:
            if error_code:
                ctx.record(kind="llm", provider=self.name, model=self.model, success=False, error_code=error_code,
                           duration_ms=int((time.perf_counter() - started) * 1000))
        duration_ms = int((time.perf_counter() - started) * 1000)
        if response.status_code in (401, 403):
            ctx.record(kind="llm", provider=self.name, model=self.model, success=False, error_code="auth_error", duration_ms=duration_ms)
            raise ProviderAuthError(provider=self.name)
        if response.status_code == 429:
            ctx.record(kind="llm", provider=self.name, model=self.model, success=False, error_code="rate_limited", duration_ms=duration_ms)
            raise ProviderRateLimited(provider=self.name)
        if response.status_code >= 500:
            ctx.record(kind="llm", provider=self.name, model=self.model, success=False, error_code="server_error", duration_ms=duration_ms)
            raise ProviderServerError(provider=self.name, detail=str(response.status_code))
        if response.status_code >= 400:
            ctx.record(kind="llm", provider=self.name, model=self.model, success=False, error_code="bad_request", duration_ms=duration_ms)
            raise ProviderBadResponse(f"Provider rejected the request (HTTP {response.status_code}).", provider=self.name)
        try:
            data = response.json()
        except ValueError as exc:
            ctx.record(kind="llm", provider=self.name, model=self.model, success=False, error_code="bad_response", duration_ms=duration_ms)
            raise ProviderBadResponse(provider=self.name) from exc
        usage = data.get("usage") or {}
        ctx.record(
            kind="llm",
            provider=self.name,
            model=self.model,
            success=True,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            duration_ms=duration_ms,
        )
        return data

    def complete_json(self, *, system: str, user: str, schema: type[BaseModel], schema_name: str, ctx: CallContext) -> LLMResult:
        if not self.is_available():
            raise ProviderNotConfigured(provider=self.name)
        messages: list[dict[str, str]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        last_error = ""
        for validation_attempt in range(2):
            payload: dict[str, Any] = {
                "model": self.model,
                "messages": messages,
                "temperature": self.temperature,
                "max_tokens": self.max_tokens,
            }
            response_format = self._response_format(schema, schema_name)
            if response_format:
                payload["response_format"] = response_format
            data = call_with_retries(lambda body=payload: self._post(body, ctx), ctx)
            try:
                content = data["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as exc:
                raise ProviderBadResponse(provider=self.name) from exc
            try:
                parsed = schema.model_validate_json(extract_json(content))
                usage = data.get("usage") or {}
                return LLMResult(
                    data=parsed,
                    provider=self.name,
                    model=self.model,
                    raw=content,
                    usage={k: int(v) for k, v in usage.items() if isinstance(v, (int, float))},
                    validation_retries=validation_attempt,
                )
            except (ValueError, ValidationError) as exc:
                last_error = str(exc)[:1500]
                messages = messages + [
                    {"role": "assistant", "content": content if isinstance(content, str) else json.dumps(content)},
                    {
                        "role": "user",
                        "content": "Your previous reply did not match the required JSON schema. Validation errors:\n"
                        f"{last_error}\nReturn only corrected JSON that matches the schema.",
                    },
                ]
        raise LLMOutputInvalid(provider=self.name, detail=last_error)


class FallbackLLMProvider:
    """Try providers in order; move to the next one on provider errors (PRD Phase 2 fallback)."""

    def __init__(self, providers: list[Any]):
        self.providers = providers
        self.name = "+".join(p.name for p in providers)
        self.model = providers[0].model if providers else ""

    def is_available(self) -> bool:
        return any(p.is_available() for p in self.providers)

    def status(self) -> dict[str, Any]:
        return {"provider": "fallback", "available": self.is_available(), "chain": [p.status() for p in self.providers]}

    def complete_json(self, *, system: str, user: str, schema: type[BaseModel], schema_name: str, ctx: CallContext) -> LLMResult:
        errors: list[ProviderError] = []
        for provider in self.providers:
            if not provider.is_available():
                continue
            try:
                return provider.complete_json(system=system, user=user, schema=schema, schema_name=schema_name, ctx=ctx)
            except (BudgetExhausted, QuotaExceeded):
                raise
            except ProviderError as exc:
                errors.append(exc)
                continue
        if errors:
            raise errors[-1]
        raise ProviderNotConfigured(provider=self.name)


_TEST_OVERRIDE: Any = None


def set_test_llm_provider(provider: Any) -> None:
    """Test hook: replace the configured provider (tests and evaluation fixtures only)."""
    global _TEST_OVERRIDE
    _TEST_OVERRIDE = provider


def _build_single(prefix: str) -> Any:
    cfg = settings.GUIDAI["LLM"]
    provider_key = cfg["PROVIDER"] if prefix == "" else cfg["FALLBACK_PROVIDER"]
    base_url = cfg["BASE_URL"] if prefix == "" else cfg["FALLBACK_BASE_URL"]
    api_key = cfg["API_KEY"] if prefix == "" else cfg["FALLBACK_API_KEY"]
    model = cfg["MODEL"] if prefix == "" else cfg["FALLBACK_MODEL"]
    name = "primary" if prefix == "" else "fallback"
    if provider_key in ("", "none"):
        return None
    if provider_key != "openai_compatible":
        return UnavailableLLMProvider(name, ProviderNotConfigured(f"Unsupported LLM provider '{provider_key}'.", provider=name))
    if not api_key or not model:
        return UnavailableLLMProvider(
            name, ProviderNotConfigured("LLM API key or model is missing in the environment.", provider=name)
        )
    return OpenAICompatibleProvider(
        name=f"openai_compatible:{name}",
        base_url=base_url or "https://api.openai.com/v1",
        api_key=api_key,
        model=model,
        response_format=cfg["RESPONSE_FORMAT"],
        temperature=cfg["TEMPERATURE"],
        max_tokens=cfg["MAX_TOKENS"],
    )


def get_llm_provider() -> Any:
    if _TEST_OVERRIDE is not None:
        return _TEST_OVERRIDE
    primary = _build_single("")
    if primary is None:
        return UnavailableLLMProvider("none", ProviderNotConfigured("No LLM provider is configured (GUIDAI_LLM_PROVIDER=none).", provider="none"))
    if not settings.GUIDAI["ENABLE_PAID_CALLS"]:
        return UnavailableLLMProvider(primary.name, PaidCallsDisabled(provider=primary.name))
    fallback = _build_single("fallback")
    if fallback is not None:
        return FallbackLLMProvider([primary, fallback])
    return primary
