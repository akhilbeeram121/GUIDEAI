"""Typed exceptions for the accessibility & voice subsystem."""

from __future__ import annotations


class AccessibilityError(Exception):
    code = "accessibility_error"
    http_status = 500

    def __init__(self, message: str, *, code: str | None = None, http_status: int | None = None):
        super().__init__(message)
        if code:
            self.code = code
        if http_status:
            self.http_status = http_status


class VoiceDisabledError(AccessibilityError):
    code = "voice_disabled"
    http_status = 503


class VoiceProviderUnavailable(AccessibilityError):
    code = "voice_provider_unavailable"
    http_status = 503


class VoiceTimeoutError(AccessibilityError):
    code = "voice_timeout"
    http_status = 504


class AudioValidationError(AccessibilityError):
    code = "invalid_audio"
    http_status = 400


class ResourceBusyError(AccessibilityError):
    code = "voice_busy"
    http_status = 429


class TranslationProviderUnavailable(AccessibilityError):
    code = "translation_unavailable"
    http_status = 503


class TranslationValidationError(AccessibilityError):
    code = "translation_validation_failed"
    http_status = 422
