"""Abstract provider interfaces for speech-to-text, text-to-speech, and translation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ProviderHealth:
    provider: str
    available: bool
    detail: str = ""
    device: str = ""
    engine: str = ""
    version: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "available": self.available,
            "detail": self.detail,
            "device": self.device,
            "engine": self.engine,
            "version": self.version,
            **self.extra,
        }


@dataclass(frozen=True)
class VoiceInfo:
    voice_id: str
    name: str
    voice_type: str = "default"
    language: str = ""
    description: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.voice_id,
            "voice_id": self.voice_id,
            "name": self.name,
            "type": self.voice_type,
            "language": self.language,
            "description": self.description,
        }


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    language: str
    provider: str
    model: str
    duration_seconds: float | None = None
    segments: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class SpeechSynthesisResult:
    audio_bytes: bytes
    content_type: str
    provider: str
    model: str
    voice: str
    language: str


@dataclass(frozen=True)
class TranslationResult:
    translated_text: str
    source_language: str
    target_language: str
    provider: str
    model: str
    preserved_tokens_ok: bool = True
    missing_tokens: list[str] = field(default_factory=list)


class SpeechToTextProvider(Protocol):
    name: str

    def health(self) -> ProviderHealth: ...

    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        language: str | None = None,
        prompt: str | None = None,
    ) -> TranscriptionResult: ...


class TextToSpeechProvider(Protocol):
    name: str

    def health(self) -> ProviderHealth: ...

    def list_voices(self) -> list[VoiceInfo]: ...

    def synthesize(
        self,
        *,
        text: str,
        voice: str = "default",
        language: str | None = None,
        speed: float = 1.0,
        response_format: str = "mp3",
    ) -> SpeechSynthesisResult: ...


class TranslationProvider(Protocol):
    name: str

    def health(self) -> ProviderHealth: ...

    def supported_pairs(self) -> list[tuple[str, str]]: ...

    def translate(
        self,
        *,
        text: str,
        source_language: str,
        target_language: str,
    ) -> TranslationResult: ...
