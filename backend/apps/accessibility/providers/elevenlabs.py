"""ElevenLabs Text-to-Speech provider adapter.

Verified against the live ElevenLabs API:
- GET  https://api.elevenlabs.io/v2/voices
- GET  https://api.elevenlabs.io/v1/models
- GET  https://api.elevenlabs.io/v1/user/subscription
- POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}

Uses ``xi-api-key`` authentication (never logged or exposed to the frontend).
Supports free-quota protection via subscription checking and clean error mapping.
"""

from __future__ import annotations

import logging
import time
from urllib.parse import urlparse

import httpx

from apps.accessibility.exceptions import (
    AccessibilityError,
    VoiceProviderUnavailable,
    VoiceTimeoutError,
)
from apps.accessibility.providers.base import (
    ProviderHealth,
    SpeechSynthesisResult,
    TranscriptionResult,
    VoiceInfo,
)

logger = logging.getLogger(__name__)

_DEFAULT_MODEL = "eleven_v4_turbo"
_DEFAULT_STT_MODEL = "scribe_v2"
_DEFAULT_VOICE_ID = "hpp4J3VqNfWAUOO0d1Us"  # Bella - Professional, Bright, Warm

# ElevenLabs Scribe uses ISO 639-3 language codes.
_ISO_639_3_MAP = {
    "en": "eng",
    "en-in": "eng",
    "eng": "eng",
    "te": "tel",
    "te-in": "tel",
    "tel": "tel",
    "hi": "hin",
    "hi-in": "hin",
    "hin": "hin",
}

_OUTPUT_FORMATS = {
    "mp3": ("mp3_44100_128", "audio/mpeg"),
    "wav": ("pcm_24000", "audio/pcm"),
    "opus": ("opus_48000_64", "audio/opus"),
}


def _validate_base_url(base_url: str) -> str:
    parsed = urlparse((base_url or "https://api.elevenlabs.io/v1").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise VoiceProviderUnavailable(
            "Invalid ElevenLabs base URL configuration.",
            code="invalid_provider_url",
        )
    return base_url.rstrip("/")


class ElevenLabsProvider:
    name = "elevenlabs"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.elevenlabs.io/v1",
        model_id: str = _DEFAULT_MODEL,
        stt_model_id: str = _DEFAULT_STT_MODEL,
        voice_id: str = _DEFAULT_VOICE_ID,
        timeout_seconds: float = 45.0,
        max_retries: int = 1,
        transport: httpx.BaseTransport | None = None,
    ):
        self._api_key = (api_key or "").strip()
        self.base_url = _validate_base_url(base_url)
        # Origin used for v2 endpoints such as /v2/voices
        parsed = urlparse(self.base_url)
        self.origin = f"{parsed.scheme}://{parsed.netloc}"
        self.model_id = (model_id or _DEFAULT_MODEL).strip()
        self.stt_model_id = (stt_model_id or _DEFAULT_STT_MODEL).strip()
        self.default_voice_id = (voice_id or _DEFAULT_VOICE_ID).strip()
        self.timeout_seconds = float(timeout_seconds)
        self.max_retries = max(0, int(max_retries))
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        return {"xi-api-key": self._api_key}

    def _client(self, timeout: float | None = None) -> httpx.Client:
        return httpx.Client(timeout=timeout or self.timeout_seconds, transport=self._transport)

    def _ensure_key(self) -> None:
        if not self._api_key or self._api_key == "YOUR_ACTUAL_API_KEY":
            raise VoiceProviderUnavailable(
                "ElevenLabs API key is missing or still set to the placeholder value.",
                code="elevenlabs_not_configured",
            )

    def health(self) -> ProviderHealth:
        if not self._api_key or self._api_key == "YOUR_ACTUAL_API_KEY":
            return ProviderHealth(
                provider=self.name,
                available=False,
                detail="ElevenLabs API key is not configured.",
                engine=self.model_id,
            )
        try:
            with self._client(timeout=6.0) as client:
                response = client.get(f"{self.base_url}/user/subscription", headers=self._headers())
        except httpx.TimeoutException:
            return ProviderHealth(provider=self.name, available=False, detail="ElevenLabs health check timed out.")
        except httpx.HTTPError as exc:
            return ProviderHealth(
                provider=self.name,
                available=False,
                detail=f"Cannot reach ElevenLabs API ({type(exc).__name__}).",
            )
        if response.status_code in (401, 403):
            if response.status_code == 401 and "json" in (response.headers.get("content-type") or ""):
                try:
                    detail = response.json().get("detail") or {}
                    if isinstance(detail, dict) and detail.get("status") == "missing_permissions":
                        return ProviderHealth(
                            provider=self.name,
                            available=True,
                            detail="ElevenLabs ready (scoped API key without user_read).",
                            engine=self.model_id,
                            extra={"is_cloud": True},
                        )
                except ValueError:
                    pass
            return ProviderHealth(
                provider=self.name,
                available=False,
                detail="ElevenLabs rejected the API key (check permissions or key validity).",
            )
        if response.status_code >= 400:
            return ProviderHealth(
                provider=self.name,
                available=False,
                detail=f"ElevenLabs reported HTTP {response.status_code}.",
            )
        data = response.json() if "json" in (response.headers.get("content-type") or "") else {}
        used = int(data.get("character_count") or 0)
        limit = int(data.get("character_limit") or 0)
        remaining = max(0, limit - used) if limit else None
        return ProviderHealth(
            provider=self.name,
            available=True,
            detail="Connected",
            device="cloud",
            engine=self.model_id,
            version="v1",
            extra={
                "tier": data.get("tier") or "",
                "characters_used": used,
                "character_limit": limit,
                "characters_remaining": remaining,
                "default_voice_id": self.default_voice_id,
                "is_cloud": True,
            },
        )

    def list_voices(self) -> list[VoiceInfo]:
        self._ensure_key()
        try:
            with self._client(timeout=10.0) as client:
                response = client.get(
                    f"{self.origin}/v2/voices",
                    params={"page_size": 30},
                    headers=self._headers(),
                )
        except httpx.TimeoutException as exc:
            raise VoiceTimeoutError("Timed out while fetching voices from ElevenLabs.") from exc
        except httpx.HTTPError as exc:
            raise VoiceProviderUnavailable(f"Cannot reach ElevenLabs API ({type(exc).__name__}).") from exc
        if response.status_code in (401, 403):
            raise VoiceProviderUnavailable("ElevenLabs rejected the API key.", code="elevenlabs_auth_error")
        if response.status_code >= 400:
            raise VoiceProviderUnavailable(f"ElevenLabs failed to list voices (HTTP {response.status_code}).")
        raw_voices = (response.json() or {}).get("voices") or []
        voices: list[VoiceInfo] = []
        for item in raw_voices:
            if not isinstance(item, dict):
                continue
            vid = str(item.get("voice_id") or "")
            if not vid:
                continue
            labels = item.get("labels") or {}
            voices.append(
                VoiceInfo(
                    voice_id=vid,
                    name=str(item.get("name") or vid),
                    voice_type=str(item.get("category") or "premade"),
                    language=str(labels.get("language") or ""),
                    description=str(item.get("description") or labels.get("use_case") or ""),
                )
            )
        return voices

    def synthesize(
        self,
        *,
        text: str,
        voice: str = "default",
        language: str | None = None,
        speed: float = 1.0,
        response_format: str = "mp3",
    ) -> SpeechSynthesisResult:
        self._ensure_key()
        cleaned = (text or "").strip()
        if not cleaned:
            raise AccessibilityError("No text provided for speech synthesis.", code="empty_text", http_status=400)
        if len(cleaned) > 4096:
            cleaned = cleaned[:4096]

        # Treat VoiceStudio alias "default" or OpenAI alias names as our configured ElevenLabs voice.
        voice_id = (
            self.default_voice_id
            if not voice or voice.lower() in {"default", "alloy", "ash", "ballad", "cedar", "coral", "echo", "fable", "marin", "nova", "onyx", "sage", "shimmer", "verse"}
            else voice.strip()
        )
        output_format, content_type = _OUTPUT_FORMATS.get(response_format, ("mp3_44100_128", "audio/mpeg"))

        payload: dict[str, object] = {
            "text": cleaned,
            "model_id": self.model_id,
        }
        if language:
            iso = language.split("-")[0].lower()
            if iso in {"en", "te", "hi"}:
                payload["language_code"] = iso
        if speed and abs(float(speed) - 1.0) > 0.01:
            payload["voice_settings"] = {"speed": max(0.7, min(1.2, float(speed)))}

        url = f"{self.base_url}/text-to-speech/{voice_id}"
        for attempt in range(self.max_retries + 1):
            try:
                with self._client() as client:
                    response = client.post(
                        url,
                        params={"output_format": output_format},
                        json=payload,
                        headers={**self._headers(), "Content-Type": "application/json", "Accept": content_type},
                    )
            except httpx.TimeoutException as exc:
                if attempt < self.max_retries:
                    continue
                raise VoiceTimeoutError("ElevenLabs speech generation timed out.") from exc
            except httpx.HTTPError as exc:
                if attempt < self.max_retries:
                    time.sleep(0.3)
                    continue
                raise VoiceProviderUnavailable(
                    f"Cannot reach ElevenLabs API ({type(exc).__name__})."
                ) from exc

            if response.status_code in (401, 403):
                raise VoiceProviderUnavailable(
                    "ElevenLabs rejected the API key. Check your key and quota permissions.",
                    code="elevenlabs_auth_error",
                )
            if response.status_code == 429:
                raise AccessibilityError(
                    "ElevenLabs rate limit or free credit quota reached. You can switch to local VoiceStudio.",
                    code="elevenlabs_quota_exceeded",
                    http_status=429,
                )
            if response.status_code >= 500 and attempt < self.max_retries:
                time.sleep(0.4 * (attempt + 1))
                continue
            if response.status_code >= 400:
                detail = response.text[:250]
                if "quota" in detail.lower() or "credit" in detail.lower():
                    raise AccessibilityError(
                        "ElevenLabs free character quota exceeded. Switch to local VoiceStudio to continue free.",
                        code="elevenlabs_quota_exceeded",
                        http_status=429,
                    )
                if "voice" in detail.lower():
                    raise VoiceProviderUnavailable(
                        f"ElevenLabs voice ID '{voice_id}' was rejected.",
                        code="elevenlabs_invalid_voice",
                    )
                raise VoiceProviderUnavailable(
                    f"ElevenLabs rejected speech generation (HTTP {response.status_code})."
                )

            audio = response.content
            if not audio:
                raise VoiceProviderUnavailable("ElevenLabs returned empty audio.")
            return SpeechSynthesisResult(
                audio_bytes=audio,
                content_type=content_type,
                provider=self.name,
                model=self.model_id,
                voice=voice_id,
                language=str(language or ""),
            )
        raise VoiceProviderUnavailable("ElevenLabs speech generation failed.")

    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        language: str | None = None,
        prompt: str | None = None,
    ) -> TranscriptionResult:
        """Transcribe audio via ElevenLabs Scribe (POST /v1/speech-to-text)."""
        self._ensure_key()
        if not audio_bytes:
            raise AccessibilityError("Empty audio upload.", code="invalid_audio", http_status=400)

        form: dict[str, str] = {"model_id": self.stt_model_id}
        if language and language.strip().lower() != "auto":
            iso3 = _ISO_639_3_MAP.get(language.strip().lower()) or _ISO_639_3_MAP.get(
                language.strip().lower().split("-")[0]
            )
            if iso3:
                form["language_code"] = iso3
        files = {"file": (filename or "recording.webm", audio_bytes, content_type or "audio/webm")}

        url = f"{self.base_url}/speech-to-text"
        for attempt in range(self.max_retries + 1):
            try:
                with self._client(timeout=max(self.timeout_seconds, 60.0)) as client:
                    response = client.post(
                        url,
                        data=form,
                        files=files,
                        headers=self._headers(),
                    )
            except httpx.TimeoutException as exc:
                if attempt < self.max_retries:
                    continue
                raise VoiceTimeoutError("ElevenLabs speech-to-text timed out.") from exc
            except httpx.HTTPError as exc:
                if attempt < self.max_retries:
                    time.sleep(0.3)
                    continue
                raise VoiceProviderUnavailable(
                    f"Cannot reach ElevenLabs speech-to-text ({type(exc).__name__})."
                ) from exc

            if response.status_code in (401, 403):
                raise VoiceProviderUnavailable(
                    "ElevenLabs rejected the API key for speech-to-text.",
                    code="elevenlabs_auth_error",
                )
            if response.status_code == 429:
                raise AccessibilityError(
                    "ElevenLabs rate limit or free quota exceeded for speech-to-text.",
                    code="elevenlabs_quota_exceeded",
                    http_status=429,
                )
            if response.status_code >= 500 and attempt < self.max_retries:
                time.sleep(0.4 * (attempt + 1))
                continue
            if response.status_code >= 400:
                raise VoiceProviderUnavailable(
                    f"ElevenLabs speech-to-text rejected the request (HTTP {response.status_code}): {response.text[:200]}"
                )

            data = response.json() if "json" in (response.headers.get("content-type") or "") else {}
            text = str(data.get("text") or "").strip()
            detected_lang = str(data.get("language_code") or language or "")
            # Normalize ISO 639-3 back to BCP-47 for consistency across GuidAI.
            reverse_map = {"eng": "en-IN", "tel": "te-IN", "hin": "hi-IN"}
            detected_lang = reverse_map.get(detected_lang.lower(), detected_lang)
            words = data.get("words") if isinstance(data.get("words"), list) else []
            duration_s: float | None = None
            if words:
                last_end = words[-1].get("end")
                if isinstance(last_end, (int, float)):
                    duration_s = float(last_end)
            return TranscriptionResult(
                text=text,
                language=detected_lang,
                provider=self.name,
                model=self.stt_model_id,
                duration_seconds=duration_s,
                segments=words,
            )
        raise VoiceProviderUnavailable("ElevenLabs speech-to-text failed.")
