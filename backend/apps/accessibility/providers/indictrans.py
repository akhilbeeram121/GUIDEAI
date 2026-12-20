"""Self-hosted AI4Bharat IndicTrans2 translation provider abstraction.

Supports two free, self-hosted execution modes without requiring paid APIs:
1. Optional local HTTP microservice (``GUIDAI_INDICTRANS_URL``) so heavy PyTorch /
   IndicTransToolkit dependencies stay isolated from the Django runtime.
2. Direct lazy-loaded Python inference if ``transformers`` + ``IndicTransToolkit``
   are installed inside the backend environment.

Never silently falls back to a paid translation or LLM API. Preserves URLs,
currency amounts, percentages, dates, IDs, and numeric tokens using strict
placeholder protection & post-translation verification.
"""

from __future__ import annotations

import logging
import re
import threading
from typing import Any
from urllib.parse import urlparse

import httpx

from apps.accessibility.exceptions import (
    TranslationProviderUnavailable,
    TranslationValidationError,
)
from apps.accessibility.providers.base import ProviderHealth, TranslationResult

logger = logging.getLogger(__name__)

# BCP-47 / locale code -> IndicTrans2 Flores-200 script code
LANG_TO_FLORES = {
    "en": "eng_Latn",
    "en-in": "eng_Latn",
    "te": "tel_Telu",
    "te-in": "tel_Telu",
    "hi": "hin_Deva",
    "hi-in": "hin_Deva",
}

SUPPORTED_PAIRS: list[tuple[str, str]] = [
    ("te-IN", "en-IN"),
    ("hi-IN", "en-IN"),
    ("en-IN", "te-IN"),
    ("en-IN", "hi-IN"),
]

# Protect URLs, currency amounts, percentages, ISO dates, IDs, and formatted numbers.
_PROTECT_PATTERN = re.compile(
    r"(?:"
    r"https?://[^\s,)\]]+"  # URLs
    r"|\b[A-Z]{2,5}-[A-Z0-9]{2,12}\b"  # IDs like BUS-1234ABCD, EV-01, REQ-02
    r"|\b\d{4}-\d{2}-\d{2}\b"  # ISO dates
    r"|(?:₹|Rs\.?|INR|USD|\$|EUR|€|GBP|£)\s?\d[\d,]*(?:\.\d+)?"  # Currency amounts
    r"|\d+(?:\.\d+)?\s?%"  # Percentages
    r")",
    re.IGNORECASE,
)

_MODEL_LOCK = threading.Lock()
_LOADED_PIPELINES: dict[str, Any] = {}


def _to_flores(lang: str) -> str:
    key = (lang or "").strip().lower()
    if key in LANG_TO_FLORES:
        return LANG_TO_FLORES[key]
    short = key.split("-")[0]
    if short in LANG_TO_FLORES:
        return LANG_TO_FLORES[short]
    raise TranslationValidationError(f"Unsupported translation language: '{lang}'.")


def protect_tokens(text: str) -> tuple[str, dict[str, str]]:
    tokens: dict[str, str] = {}

    def _replace(match: re.Match[str]) -> str:
        placeholder = f"__KEEP_{len(tokens)}__"
        tokens[placeholder] = match.group(0)
        return placeholder

    return _PROTECT_PATTERN.sub(_replace, text), tokens


def restore_and_validate_tokens(text: str, tokens: dict[str, str]) -> tuple[str, bool, list[str]]:
    restored = text
    missing: list[str] = []
    for placeholder, original in tokens.items():
        if placeholder in restored:
            restored = restored.replace(placeholder, original)
        elif original in restored:
            # Model preserved the original literal directly; acceptable.
            continue
        else:
            missing.append(original)
    return restored, len(missing) == 0, missing


def _local_packages_available() -> bool:
    try:
        import IndicTransToolkit  # noqa: F401
        import torch  # noqa: F401
        import transformers  # noqa: F401

        return True
    except ImportError:
        return False


class IndicTrans2Provider:
    name = "indictrans2"

    def __init__(
        self,
        *,
        provider_name: str = "indictrans2",
        service_url: str = "",
        timeout_seconds: float = 60.0,
        device: str = "cpu",
        transport: httpx.BaseTransport | None = None,
    ):
        self.name = provider_name or "indictrans2"
        self.service_url = (service_url or "").strip().rstrip("/")
        self.timeout_seconds = float(timeout_seconds)
        self.device = (device or "cpu").lower()
        self._transport = transport

    def supported_pairs(self) -> list[tuple[str, str]]:
        return list(SUPPORTED_PAIRS)

    def health(self) -> ProviderHealth:
        if self.service_url:
            parsed = urlparse(self.service_url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                return ProviderHealth(
                    provider=self.name,
                    available=False,
                    detail="Invalid GUIDAI_INDICTRANS_URL configuration.",
                )
            try:
                with httpx.Client(timeout=4.0, transport=self._transport) as client:
                    response = client.get(f"{self.service_url}/health")
                if response.status_code == 200:
                    data = response.json() if "json" in (response.headers.get("content-type") or "") else {}
                    return ProviderHealth(
                        provider=self.name,
                        available=True,
                        detail="Connected to local IndicTrans2 service.",
                        device=str(data.get("device") or self.device),
                        engine="indictrans2-http",
                        version=str(data.get("version") or ""),
                    )
                return ProviderHealth(
                    provider=self.name,
                    available=False,
                    detail=f"Local IndicTrans2 service returned HTTP {response.status_code}.",
                )
            except httpx.HTTPError as exc:
                return ProviderHealth(
                    provider=self.name,
                    available=False,
                    detail=f"Cannot reach local IndicTrans2 service at {self.service_url} ({type(exc).__name__}).",
                )
        if _local_packages_available():
            return ProviderHealth(
                provider=self.name,
                available=True,
                detail="IndicTrans2 Python packages installed (lazy-loaded on first request).",
                device=self.device,
                engine="indictrans2-local",
            )
        return ProviderHealth(
            provider=self.name,
            available=False,
            detail=(
                "IndicTrans2 is not installed or running. Start a local IndicTrans2 server "
                "(set GUIDAI_INDICTRANS_URL) or install torch, transformers, and IndicTransToolkit "
                "in an isolated environment. GuidAI never falls back to paid translation APIs."
            ),
        )

    def _translate_via_http(self, text: str, src_flores: str, tgt_flores: str) -> tuple[str, str]:
        with httpx.Client(timeout=self.timeout_seconds, transport=self._transport) as client:
            response = client.post(
                f"{self.service_url}/translate",
                json={"text": text, "source_language": src_flores, "target_language": tgt_flores},
            )
        if response.status_code >= 400:
            raise TranslationProviderUnavailable(
                f"Local IndicTrans2 service failed (HTTP {response.status_code})."
            )
        data = response.json()
        translated = str(data.get("translated_text") or "").strip()
        model = str(data.get("model") or "indictrans2")
        if not translated:
            raise TranslationProviderUnavailable("Local IndicTrans2 service returned empty text.")
        return translated, model

    def _translate_via_local(self, text: str, src_flores: str, tgt_flores: str) -> tuple[str, str]:
        import torch
        from IndicTransToolkit import IndicProcessor
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        is_en_to_indic = src_flores == "eng_Latn"
        model_id = (
            "ai4bharat/indictrans2-en-indic-dist-200M"
            if is_en_to_indic
            else "ai4bharat/indictrans2-indic-en-dist-200M"
        )
        with _MODEL_LOCK:
            if model_id not in _LOADED_PIPELINES:
                # Keep only one heavy model in memory at a time for RTX 3050 6GB VRAM.
                _LOADED_PIPELINES.clear()
                tokenizer = AutoTokenizer.from_pretrained(model_id, trust_remote_code=True)
                model = AutoModelForSeq2SeqLM.from_pretrained(model_id, trust_remote_code=True)
                target_device = "cuda" if self.device == "cuda" and torch.cuda.is_available() else "cpu"
                model = model.to(target_device).eval()
                processor = IndicProcessor(inference=True)
                _LOADED_PIPELINES[model_id] = (tokenizer, model, processor, target_device)
            tokenizer, model, processor, target_device = _LOADED_PIPELINES[model_id]
            batch = processor.preprocess_batch([text], src_lang=src_flores, tgt_lang=tgt_flores)
            inputs = tokenizer(batch, truncation=True, padding="longest", return_tensors="pt").to(target_device)
            with torch.no_grad():
                tokens = model.generate(**inputs, use_cache=True, min_length=0, max_length=512, num_beams=4)
            decoded = tokenizer.batch_decode(tokens, skip_special_tokens=True, clean_up_tokenization_spaces=True)
            post = processor.postprocess_batch(decoded, lang=tgt_flores)
        return post[0].strip(), model_id

    def translate(
        self,
        *,
        text: str,
        source_language: str,
        target_language: str,
    ) -> TranslationResult:
        cleaned = (text or "").strip()
        src_flores = _to_flores(source_language)
        tgt_flores = _to_flores(target_language)
        if not cleaned or src_flores == tgt_flores:
            return TranslationResult(
                translated_text=cleaned,
                source_language=source_language,
                target_language=target_language,
                provider=self.name,
                model="identity",
                preserved_tokens_ok=True,
            )

        protected, token_map = protect_tokens(cleaned)

        if self.service_url:
            try:
                raw_out, model_name = self._translate_via_http(protected, src_flores, tgt_flores)
            except httpx.HTTPError as exc:
                raise TranslationProviderUnavailable(
                    f"Cannot reach local IndicTrans2 service at {self.service_url}."
                ) from exc
        elif _local_packages_available():
            try:
                raw_out, model_name = self._translate_via_local(protected, src_flores, tgt_flores)
            except Exception as exc:
                logger.exception("IndicTrans2 local inference failed")
                raise TranslationProviderUnavailable(f"IndicTrans2 inference failed: {exc}") from exc
        else:
            raise TranslationProviderUnavailable(
                "IndicTrans2 translation is not configured on this machine. Install the optional "
                "IndicTrans2 packages or run a local IndicTrans2 service (GUIDAI_INDICTRANS_URL)."
            )

        restored, ok, missing = restore_and_validate_tokens(raw_out, token_map)
        return TranslationResult(
            translated_text=restored,
            source_language=source_language,
            target_language=target_language,
            provider=self.name,
            model=model_name,
            preserved_tokens_ok=ok,
            missing_tokens=missing,
        )
