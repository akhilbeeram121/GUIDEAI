from __future__ import annotations

import json

import httpx
import pytest

from apps.accessibility.exceptions import AccessibilityError, VoiceProviderUnavailable
from apps.accessibility.providers.elevenlabs import ElevenLabsProvider


def _mock_transport(handler) -> httpx.MockTransport:
    return httpx.MockTransport(handler)


def test_elevenlabs_health_reports_free_quota():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["xi-api-key"] == "sk_test_123"
        return httpx.Response(
            200,
            json={"tier": "free", "character_count": 1500, "character_limit": 10000},
        )

    provider = ElevenLabsProvider(api_key="sk_test_123", transport=_mock_transport(handler))
    health = provider.health()
    assert health.available is True
    assert health.extra["tier"] == "free"
    assert health.extra["characters_remaining"] == 8500
    assert health.extra["is_cloud"] is True


def test_elevenlabs_synthesize_sends_model_and_language_code():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, content=b"MP3BYTES", headers={"Content-Type": "audio/mpeg"})

    provider = ElevenLabsProvider(
        api_key="sk_test_123",
        model_id="eleven_v4_turbo",
        voice_id="hpp4J3VqNfWAUOO0d1Us",
        transport=_mock_transport(handler),
    )
    res = provider.synthesize(
        text="నమస్కారం! మీ బడ్జెట్ ఒక లక్ష యాభై వేల రూపాయలు.",
        voice="default",
        language="te-IN",
    )
    assert res.audio_bytes == b"MP3BYTES"
    assert res.provider == "elevenlabs"
    assert res.model == "eleven_v4_turbo"
    assert "hpp4J3VqNfWAUOO0d1Us" in captured["url"]
    assert captured["body"]["model_id"] == "eleven_v4_turbo"
    assert captured["body"]["language_code"] == "te"


def test_elevenlabs_handles_quota_and_auth_errors_cleanly():
    p_quota = ElevenLabsProvider(
        api_key="sk_test_123",
        transport=_mock_transport(lambda r: httpx.Response(429, text="quota exceeded")),
    )
    with pytest.raises(AccessibilityError) as exc_info:
        p_quota.synthesize(text="Hi")
    assert exc_info.value.http_status == 429
    assert exc_info.value.code == "elevenlabs_quota_exceeded"

    p_auth = ElevenLabsProvider(
        api_key="sk_bad",
        transport=_mock_transport(lambda r: httpx.Response(401, text="unauthorized")),
    )
    with pytest.raises(VoiceProviderUnavailable) as exc2:
        p_auth.synthesize(text="Hi")
    assert exc2.value.code == "elevenlabs_auth_error"


def test_elevenlabs_list_voices():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/voices"
        return httpx.Response(
            200,
            json={
                "voices": [
                    {
                        "voice_id": "hpp4J3VqNfWAUOO0d1Us",
                        "name": "Bella",
                        "category": "premade",
                        "labels": {"language": "en", "use_case": "informative_educational"},
                    }
                ]
            },
        )

    provider = ElevenLabsProvider(api_key="sk_test_123", transport=_mock_transport(handler))
    voices = provider.list_voices()
    assert len(voices) == 1
    assert voices[0].voice_id == "hpp4J3VqNfWAUOO0d1Us"


def test_elevenlabs_transcribe_maps_bcp47_to_iso639_3():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/speech-to-text"
        captured["body"] = request.content.decode("utf-8", errors="ignore")
        return httpx.Response(
            200,
            json={
                "language_code": "tel",
                "text": "నేను కాకినాడలో ₹5,00,000 బడ్జెట్‌తో బేకరీ ప్రారంభించాలనుకుంటున్నాను.",
                "words": [{"text": "నేను", "start": 0.0, "end": 0.4}, {"text": "బేకరీ", "start": 1.2, "end": 2.1}],
            },
        )

    provider = ElevenLabsProvider(api_key="sk_test_123", stt_model_id="scribe_v2", transport=_mock_transport(handler))
    res = provider.transcribe(audio_bytes=b"FAKEAUDIO", filename="rec.webm", content_type="audio/webm", language="te-IN")
    assert res.provider == "elevenlabs"
    assert res.model == "scribe_v2"
    assert res.language == "te-IN"
    assert res.duration_seconds == 2.1
    assert "scribe_v2" in captured["body"]
    assert "tel" in captured["body"]
    assert "కాకినాడ" in res.text


def test_elevenlabs_health_accepts_scoped_key_missing_user_read():
    provider = ElevenLabsProvider(
        api_key="sk_scoped_123",
        transport=_mock_transport(
            lambda r: httpx.Response(
                401,
                json={"detail": {"status": "missing_permissions", "message": "missing user_read"}},
            )
        ),
    )
    health = provider.health()
    assert health.available is True
    assert "scoped" in health.detail.lower()
    assert health.extra["is_cloud"] is True
