"""Accessibility provider registry with independent STT/TTS selection and test overrides."""

from __future__ import annotations

from typing import Any

from django.conf import settings

from apps.accessibility.providers.elevenlabs import ElevenLabsProvider
from apps.accessibility.providers.indictrans import IndicTrans2Provider
from apps.accessibility.providers.voicestudio import VoiceStudioProvider

_STT_OVERRIDE: Any = None
_TTS_OVERRIDE: Any = None
_TRANSLATION_OVERRIDE: Any = None


def set_test_providers(*, stt: Any = None, tts: Any = None, translation: Any = None) -> None:
    """Replace providers during automated testing only."""
    global _STT_OVERRIDE, _TTS_OVERRIDE, _TRANSLATION_OVERRIDE
    _STT_OVERRIDE = stt
    _TTS_OVERRIDE = tts
    _TRANSLATION_OVERRIDE = translation


def _voicestudio_from_settings() -> VoiceStudioProvider:
    cfg = settings.GUIDAI["ACCESSIBILITY"]
    return VoiceStudioProvider(
        base_url=cfg["VOICESTUDIO_BASE_URL"],
        api_key=cfg["VOICESTUDIO_API_KEY"],
        tts_model=cfg["VOICESTUDIO_TTS_MODEL"],
        stt_model=cfg["VOICESTUDIO_STT_MODEL"],
        timeout_seconds=cfg["VOICESTUDIO_TIMEOUT"],
    )


def _elevenlabs_from_settings() -> ElevenLabsProvider:
    cfg = settings.GUIDAI["ACCESSIBILITY"]
    return ElevenLabsProvider(
        api_key=cfg["ELEVENLABS_API_KEY"],
        base_url=cfg["ELEVENLABS_BASE_URL"],
        model_id=cfg["ELEVENLABS_MODEL_ID"],
        stt_model_id=cfg["ELEVENLABS_STT_MODEL"],
        voice_id=cfg["ELEVENLABS_VOICE_ID"],
        timeout_seconds=cfg["ELEVENLABS_TIMEOUT"],
    )


def get_stt_provider(provider_override: str | None = None) -> Any:
    if _STT_OVERRIDE is not None:
        return _STT_OVERRIDE
    cfg = settings.GUIDAI["ACCESSIBILITY"]
    selected = (provider_override or cfg.get("STT_PROVIDER") or cfg.get("VOICE_PROVIDER") or "voicestudio").lower()
    if selected == "elevenlabs":
        return _elevenlabs_from_settings()
    return _voicestudio_from_settings()


def get_stt_fallback_provider() -> Any:
    cfg = settings.GUIDAI["ACCESSIBILITY"]
    fb = (cfg.get("STT_FALLBACK_PROVIDER") or "").lower()
    if not fb or fb == cfg.get("STT_PROVIDER"):
        return None
    if fb == "voicestudio":
        return _voicestudio_from_settings()
    if fb == "elevenlabs":
        return _elevenlabs_from_settings()
    return None


def get_tts_provider(provider_override: str | None = None) -> Any:
    if _TTS_OVERRIDE is not None:
        return _TTS_OVERRIDE
    cfg = settings.GUIDAI["ACCESSIBILITY"]
    selected = (provider_override or cfg.get("TTS_PROVIDER") or cfg.get("VOICE_PROVIDER") or "voicestudio").lower()
    if selected == "elevenlabs":
        return _elevenlabs_from_settings()
    return _voicestudio_from_settings()


def get_translation_provider() -> Any:
    if _TRANSLATION_OVERRIDE is not None:
        return _TRANSLATION_OVERRIDE
    cfg = settings.GUIDAI["ACCESSIBILITY"]
    return IndicTrans2Provider(
        provider_name=cfg["TRANSLATION_PROVIDER"],
        service_url=cfg["INDICTRANS_URL"],
        timeout_seconds=cfg["TRANSLATION_TIMEOUT"],
        device=cfg["TRANSLATION_DEVICE"],
    )
