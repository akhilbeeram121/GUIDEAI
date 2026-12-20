"""VoiceStudio local API adapter (OpenAI-compatible v1 endpoints).

Verified against VoiceStudio v0.6.1 OpenAPI schema at http://127.0.0.1:3900/openapi.json:
- GET  /health
- GET  /v1/audio/voices
- POST /v1/audio/speech        (JSON: model, input<=4096, voice, response_format, speed, language)
- POST /v1/audio/transcriptions (multipart: file, model, language, response_format)
"""

from __future__ import annotations

import logging
import threading
import time
from urllib.parse import urlparse

import httpx

from apps.accessibility.exceptions import (
    ResourceBusyError,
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

# Bounded concurrency for RTX 3050 6 GB VRAM: serialize GPU inference calls.
_GPU_SEMAPHORE = threading.BoundedSemaphore(1)
_SEMAPHORE_WAIT_SECONDS = 30.0

_CONTENT_TYPES = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "opus": "audio/opus",
    "aac": "audio/aac",
    "flac": "audio/flac",
    "pcm": "audio/pcm",
}


def _validate_base_url(base_url: str) -> str:
    parsed = urlparse(base_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise VoiceProviderUnavailable(
            "Invalid VoiceStudio base URL. Use an http:// or https:// address.",
            code="invalid_provider_url",
        )
    return base_url.rstrip("/")


def _origin(base_url: str) -> str:
    parsed = urlparse(base_url)
    return f"{parsed.scheme}://{parsed.netloc}"


class VoiceStudioProvider:
    name = "voicestudio"

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:3900/v1",
        api_key: str = "local",
        tts_model: str = "tts-1",
        stt_model: str = "whisper-1",
        timeout_seconds: float = 120.0,
        max_retries: int = 1,
        transport: httpx.BaseTransport | None = None,
    ):
        self.base_url = _validate_base_url(base_url)
        self.origin = _origin(self.base_url)
        self._api_key = api_key or "local"
        self.tts_model = tts_model or "tts-1"
        self.stt_model = stt_model or "whisper-1"
        self.timeout_seconds = float(timeout_seconds)
        self.max_retries = max(0, int(max_retries))
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def _client(self, timeout: float | None = None) -> httpx.Client:
        return httpx.Client(timeout=timeout or self.timeout_seconds, transport=self._transport)

    def _acquire_gpu(self):
        acquired = _GPU_SEMAPHORE.acquire(timeout=_SEMAPHORE_WAIT_SECONDS)
        if not acquired:
            raise ResourceBusyError(
                "VoiceStudio is currently busy processing another audio request. Please retry in a moment."
            )

    def health(self) -> ProviderHealth:
        try:
            with self._client(timeout=5.0) as client:
                response = client.get(f"{self.origin}/health", headers=self._headers())
        except httpx.TimeoutException:
            return ProviderHealth(
                provider=self.name,
                available=False,
                detail="VoiceStudio health check timed out.",
            )
        except httpx.HTTPError as exc:
            return ProviderHealth(
                provider=self.name,
                available=False,
                detail=f"Cannot reach VoiceStudio at {self.origin} ({type(exc).__name__}).",
            )
        if response.status_code != 200:
            return ProviderHealth(
                provider=self.name,
                available=False,
                detail=f"VoiceStudio reported HTTP {response.status_code} (still starting or unhealthy).",
            )
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        return ProviderHealth(
            provider=self.name,
            available=payload.get("status", "ok") == "ok",
            detail="Connected",
            device=str(payload.get("device") or ""),
            engine=str(payload.get("engine") or ""),
            version=str(payload.get("version") or ""),
            extra={"base_url": self.base_url},
        )

    def list_voices(self) -> list[VoiceInfo]:
        try:
            with self._client(timeout=10.0) as client:
                response = client.get(f"{self.base_url}/audio/voices", headers=self._headers())
        except httpx.TimeoutException as exc:
            raise VoiceTimeoutError("Timed out while fetching voices from VoiceStudio.") from exc
        except httpx.HTTPError as exc:
            raise VoiceProviderUnavailable(
                f"VoiceStudio is unavailable at {self.origin}. Start VoiceStudio and retry."
            ) from exc
        if response.status_code >= 400:
            raise VoiceProviderUnavailable(f"VoiceStudio failed to list voices (HTTP {response.status_code}).")
        data = response.json()
        raw_voices = data.get("voices") if isinstance(data, dict) else []
        voices: list[VoiceInfo] = []
        for item in raw_voices or []:
            if not isinstance(item, dict):
                continue
            vid = str(item.get("voice_id") or item.get("id") or "")
            if not vid:
                continue
            voices.append(
                VoiceInfo(
                    voice_id=vid,
                    name=str(item.get("name") or vid),
                    voice_type=str(item.get("type") or "default"),
                    language=str(item.get("language") or ""),
                    description=str(item.get("description") or ""),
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
        cleaned = (text or "").strip()
        if not cleaned:
            raise VoiceProviderUnavailable("No text provided for speech synthesis.", code="empty_text", http_status=400)
        if len(cleaned) > 4096:
            cleaned = cleaned[:4096]
        fmt = response_format if response_format in _CONTENT_TYPES else "mp3"
        clamped_speed = max(0.25, min(4.0, float(speed)))
        payload: dict[str, object] = {
            "model": self.tts_model,
            "input": cleaned,
            "voice": voice or "default",
            "response_format": fmt,
            "speed": clamped_speed,
        }
        if language:
            payload["language"] = language.split("-")[0].lower()

        self._acquire_gpu()
        try:
            last_error: Exception | None = None
            for attempt in range(self.max_retries + 1):
                try:
                    with self._client() as client:
                        response = client.post(
                            f"{self.base_url}/audio/speech",
                            json=payload,
                            headers={**self._headers(), "Content-Type": "application/json"},
                        )
                    if response.status_code >= 500 and attempt < self.max_retries:
                        time.sleep(0.5 * (attempt + 1))
                        continue
                    if response.status_code >= 400:
                        detail = response.text[:300]
                        if "out of memory" in detail.lower() or "cuda" in detail.lower():
                            raise VoiceProviderUnavailable(
                                "VoiceStudio ran out of GPU memory while generating speech. Try a shorter section or unload unused models.",
                                code="gpu_oom",
                            )
                        raise VoiceProviderUnavailable(
                            f"VoiceStudio rejected speech generation (HTTP {response.status_code})."
                        )
                    audio = response.content
                    if not audio:
                        raise VoiceProviderUnavailable("VoiceStudio returned empty audio.")
                    content_type = response.headers.get("content-type") or _CONTENT_TYPES[fmt]
                    return SpeechSynthesisResult(
                        audio_bytes=audio,
                        content_type=content_type.split(";")[0].strip(),
                        provider=self.name,
                        model=self.tts_model,
                        voice=str(payload["voice"]),
                        language=str(language or ""),
                    )
                except httpx.TimeoutException as exc:
                    last_error = VoiceTimeoutError(
                        "Speech generation timed out. Try a shorter section or wait for VoiceStudio to finish loading."
                    )
                    if attempt < self.max_retries:
                        continue
                    raise last_error from exc
                except httpx.HTTPError as exc:
                    last_error = VoiceProviderUnavailable(
                        f"VoiceStudio is unavailable at {self.origin}. Make sure the desktop app is running."
                    )
                    if attempt < self.max_retries:
                        time.sleep(0.3)
                        continue
                    raise last_error from exc
            if last_error:
                raise last_error
            raise VoiceProviderUnavailable("Speech generation failed.")
        finally:
            _GPU_SEMAPHORE.release()

    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        language: str | None = None,
        prompt: str | None = None,
    ) -> TranscriptionResult:
        if not audio_bytes:
            raise VoiceProviderUnavailable("Empty audio upload.", code="invalid_audio", http_status=400)
        form: dict[str, str] = {
            "model": self.stt_model,
            "response_format": "verbose_json",
        }
        if language and language.lower() != "auto":
            form["language"] = language.split("-")[0].lower()
        if prompt:
            form["prompt"] = prompt[:500]
        files = {"file": (filename or "recording.webm", audio_bytes, content_type or "audio/webm")}

        self._acquire_gpu()
        try:
            for attempt in range(self.max_retries + 1):
                try:
                    with self._client() as client:
                        response = client.post(
                            f"{self.base_url}/audio/transcriptions",
                            data=form,
                            files=files,
                            headers=self._headers(),
                        )
                    if response.status_code >= 500 and attempt < self.max_retries:
                        time.sleep(0.5 * (attempt + 1))
                        continue
                    if response.status_code >= 400:
                        detail = response.text[:300]
                        if "out of memory" in detail.lower() or "cuda" in detail.lower():
                            raise VoiceProviderUnavailable(
                                "VoiceStudio ran out of GPU memory while transcribing. Try a shorter recording or switch to a smaller Whisper model.",
                                code="gpu_oom",
                            )
                        raise VoiceProviderUnavailable(
                            f"VoiceStudio rejected transcription (HTTP {response.status_code})."
                        )
                    ct = (response.headers.get("content-type") or "").lower()
                    if "json" in ct:
                        data = response.json()
                        text = str(data.get("text") or "").strip()
                        detected = str(data.get("language") or language or "")
                        duration = data.get("duration")
                        segments = data.get("segments") if isinstance(data.get("segments"), list) else []
                    else:
                        text = response.text.strip()
                        detected = str(language or "")
                        duration = None
                        segments = []
                    return TranscriptionResult(
                        text=text,
                        language=detected,
                        provider=self.name,
                        model=self.stt_model,
                        duration_seconds=float(duration) if isinstance(duration, (int, float)) else None,
                        segments=segments,
                    )
                except httpx.TimeoutException as exc:
                    if attempt < self.max_retries:
                        continue
                    raise VoiceTimeoutError(
                        "Transcription timed out. Try a shorter recording or verify VoiceStudio is ready."
                    ) from exc
                except httpx.HTTPError as exc:
                    if attempt < self.max_retries:
                        time.sleep(0.3)
                        continue
                    raise VoiceProviderUnavailable(
                        f"VoiceStudio is unavailable at {self.origin}. Start VoiceStudio and retry."
                    ) from exc
            raise VoiceProviderUnavailable("Transcription failed.")
        finally:
            _GPU_SEMAPHORE.release()
