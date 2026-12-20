from __future__ import annotations

import io
import uuid
import wave

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from apps.accessibility.exceptions import (
    TranslationProviderUnavailable,
    VoiceProviderUnavailable,
    VoiceTimeoutError,
)
from apps.accessibility.providers import set_test_providers
from apps.accessibility.providers.base import (
    ProviderHealth,
    SpeechSynthesisResult,
    TranscriptionResult,
    TranslationResult,
    VoiceInfo,
)
from apps.accessibility.providers.indictrans import (
    protect_tokens,
    restore_and_validate_tokens,
)
from apps.accessibility.services import (
    extract_report_section_text,
    normalize_text_for_speech,
    split_text_for_tts,
)
from apps.accounts.models import User
from apps.businesses.models import Workspace
from apps.reports.models import BusinessReport


def _make_wav_bytes(duration_seconds: float = 0.2, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * int(sample_rate * duration_seconds))
    return buf.getvalue()


class FakeSTT:
    name = "voicestudio"

    def __init__(self, *, text="I want to start a bakery in Kakinada", language="te", error=None):
        self.text = text
        self.language = language
        self.error = error

    def health(self):
        if self.error:
            return ProviderHealth(provider=self.name, available=False, detail=str(self.error))
        return ProviderHealth(provider=self.name, available=True, detail="Connected", device="cuda", engine="omnivoice", version="0.6.1")

    def transcribe(self, **kwargs):
        if self.error:
            raise self.error
        return TranscriptionResult(
            text=self.text,
            language=self.language,
            provider=self.name,
            model="whisper-1",
            duration_seconds=1.2,
        )


class FakeTTS:
    name = "voicestudio"

    def __init__(self, *, audio=b"ID3FAKEAUDIO", error=None):
        self.audio = audio
        self.error = error
        self.calls = 0

    def health(self):
        if self.error:
            return ProviderHealth(provider=self.name, available=False, detail=str(self.error))
        return ProviderHealth(provider=self.name, available=True, detail="Connected", device="cuda", engine="omnivoice", version="0.6.1")

    def list_voices(self):
        if self.error:
            raise self.error
        return [VoiceInfo(voice_id="alloy", name="Alloy", voice_type="openai_alias")]

    def synthesize(self, **kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return SpeechSynthesisResult(
            audio_bytes=self.audio,
            content_type="audio/mpeg",
            provider=self.name,
            model="tts-1",
            voice=kwargs.get("voice", "default"),
            language=kwargs.get("language", "en-IN"),
        )


class FakeTranslator:
    name = "indictrans2"

    def __init__(self, *, error=None, drop_tokens=False):
        self.error = error
        self.drop_tokens = drop_tokens

    def health(self):
        if self.error:
            return ProviderHealth(provider=self.name, available=False, detail=str(self.error))
        return ProviderHealth(provider=self.name, available=True, detail="Ready", engine="indictrans2-http")

    def supported_pairs(self):
        return [("te-IN", "en-IN"), ("hi-IN", "en-IN"), ("en-IN", "te-IN"), ("en-IN", "hi-IN")]

    def translate(self, *, text, source_language, target_language):
        if self.error:
            raise self.error
        if self.drop_tokens:
            return TranslationResult(
                translated_text="Dropped all tokens",
                source_language=source_language,
                target_language=target_language,
                provider=self.name,
                model="indictrans2-test",
                preserved_tokens_ok=False,
                missing_tokens=["₹1,50,000"],
            )
        return TranslationResult(
            translated_text=f"[{target_language}] {text}",
            source_language=source_language,
            target_language=target_language,
            provider=self.name,
            model="indictrans2-test",
            preserved_tokens_ok=True,
        )


@pytest.fixture(autouse=True)
def reset_providers():
    yield
    set_test_providers(stt=None, tts=None, translation=None)


@pytest.fixture
def owner_client():
    from rest_framework.test import APIClient

    client = APIClient()
    user = User.objects.create_user(email="voice@example.com", password="Password123!")
    client.force_authenticate(user=user)
    ws = Workspace.objects.create(owner=user, name="Kakinada Bakery", currency="INR", locale="en-IN")
    from apps.businesses.models import BusinessProfile

    BusinessProfile.objects.get_or_create(workspace=ws)
    return client, user, ws


@pytest.fixture
def sample_report(owner_client):
    _, _, ws = owner_client
    return BusinessReport.objects.create(
        workspace=ws,
        version=1,
        status=BusinessReport.Status.COMPLETE,
        title="Kakinada Bakery Analysis",
        sections={
            "market": {
                "findings": [
                    {
                        "statement": "Demand grew 15% in 2026 with average spend ₹250.",
                        "label": "Verified fact",
                        "evidence_ids": ["EV-101"],
                        "url": "https://example.gov.in/report",
                    }
                ]
            },
            "financials": {
                "products": [
                    {"name": "Bread Loaf", "explanations": ["Break-even at 120 units per month."]}
                ]
            },
            "requirements": {
                "requirements": [
                    {"name": "FSSAI Registration", "status": "mandatory_verified", "status_label": "Mandatory", "official_url": "https://fssai.gov.in"}
                ]
            },
        },
        warnings=["Confirm rent estimate with landlord."],
        assumptions=["Operating 26 days per month."],
    )


@pytest.mark.django_db
def test_token_protection_preserves_financials_urls_and_ids():
    text = "Budget ₹1,50,000, growth 12.5%, ref REQ-01 on 2026-12-19 at https://fssai.gov.in/rules"
    protected, mapping = protect_tokens(text)
    assert "₹1,50,000" not in protected
    assert "https://fssai.gov.in/rules" not in protected
    restored, ok, missing = restore_and_validate_tokens(protected, mapping)
    assert ok is True
    assert missing == []
    assert restored == text


@pytest.mark.django_db
def test_token_protection_flags_missing_token():
    _, mapping = protect_tokens("Cost ₹50,000 and margin 20%")
    _, ok, missing = restore_and_validate_tokens("Translated text missing numbers", mapping)
    assert ok is False
    assert "₹50,000" in missing


@pytest.mark.django_db
def test_speech_normalization_and_chunking():
    assert "one lakh fifty thousand rupees" in normalize_text_for_speech("Budget ₹1,50,000 at 15%", "en-IN")
    assert "15 percent" in normalize_text_for_speech("Budget ₹1,50,000 at 15%", "en-IN")
    assert "రూపాయలు" in normalize_text_for_speech("₹500", "te-IN")
    assert "रुपये" in normalize_text_for_speech("₹500", "hi-IN")
    chunks = split_text_for_tts("Sentence one. " * 200, max_chars=200)
    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)


@pytest.mark.django_db
def test_health_and_languages_endpoints(owner_client):
    client, _, _ = owner_client
    set_test_providers(stt=FakeSTT(), tts=FakeTTS(), translation=FakeTranslator())

    res = client.get("/api/accessibility/health/")
    assert res.status_code == 200
    assert res.json()["data"]["stt"]["available"] is True
    assert res.json()["data"]["tts"]["available"] is True
    assert res.json()["data"]["translation"]["available"] is True

    langs = client.get("/api/accessibility/languages/")
    assert langs.status_code == 200
    codes = [item["code"] for item in langs.json()["data"]["languages"]]
    assert set(codes) >= {"en-IN", "te-IN", "hi-IN"}


@pytest.mark.django_db
def test_voices_and_unauthenticated_rejected(owner_client):
    # Separate unauthenticated client
    from rest_framework.test import APIClient

    anon = APIClient()
    assert anon.get("/api/accessibility/health/").status_code == 401

    client, _, _ = owner_client
    set_test_providers(tts=FakeTTS())
    res = client.get("/api/accessibility/voices/")
    assert res.status_code == 200
    assert res.json()["data"]["voices"][0]["id"] == "alloy"


@pytest.mark.django_db
def test_speak_caches_privately_per_workspace(owner_client):
    client, _, ws = owner_client
    tts = FakeTTS(audio=b"FAKE_MP3_BYTES")
    set_test_providers(tts=tts)

    payload = {"text": "Hello entrepreneur", "language": "en-IN", "voice": "alloy", "business_id": str(ws.id)}
    r1 = client.post("/api/accessibility/speak/", payload, format="json")
    assert r1.status_code == 200
    assert r1.content == b"FAKE_MP3_BYTES"
    assert r1["X-GuidAI-Cache-Hit"] == "false"
    assert tts.calls == 1

    r2 = client.post("/api/accessibility/speak/", payload, format="json")
    assert r2.status_code == 200
    assert r2.content == b"FAKE_MP3_BYTES"
    assert r2["X-GuidAI-Cache-Hit"] == "true"
    assert tts.calls == 1  # Served from workspace cache


@pytest.mark.django_db
def test_transcribe_preserves_original_and_translation_distinctly(owner_client):
    client, _, ws = owner_client
    set_test_providers(
        stt=FakeSTT(text="నేను బేకరీ ప్రారంభించాలనుకుంటున్నాను", language="te"),
        translation=FakeTranslator(),
    )
    upload = SimpleUploadedFile("sample.wav", _make_wav_bytes(), content_type="audio/wav")
    res = client.post(
        "/api/accessibility/transcribe/",
        {"audio": upload, "language": "te-IN", "business_id": str(ws.id), "translate_to_english": "true"},
        format="multipart",
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["original_transcript"] == "నేను బేకరీ ప్రారంభించాలనుకుంటున్నాను"
    assert data["english_translation"].startswith("[en-IN]")
    assert data["original_transcript"] != data["english_translation"]


@pytest.mark.django_db
def test_transcribe_rejects_invalid_extension_and_empty_audio(owner_client):
    client, _, _ = owner_client
    set_test_providers(stt=FakeSTT())

    bad = SimpleUploadedFile("malware.exe", b"MZ123", content_type="application/octet-stream")
    r_bad = client.post("/api/accessibility/transcribe/", {"audio": bad}, format="multipart")
    assert r_bad.status_code == 400

    empty = SimpleUploadedFile("empty.wav", b"", content_type="audio/wav")
    r_empty = client.post("/api/accessibility/transcribe/", {"audio": empty}, format="multipart")
    assert r_empty.status_code == 400


@pytest.mark.django_db
def test_provider_errors_return_graceful_status(owner_client):
    client, _, _ = owner_client
    set_test_providers(
        stt=FakeSTT(error=VoiceTimeoutError("Timed out")),
        tts=FakeTTS(error=VoiceProviderUnavailable("Offline")),
        translation=FakeTranslator(error=TranslationProviderUnavailable("Not installed")),
    )
    upload = SimpleUploadedFile("ok.wav", _make_wav_bytes(), content_type="audio/wav")
    assert client.post("/api/accessibility/transcribe/", {"audio": upload}, format="multipart").status_code == 504
    assert client.post("/api/accessibility/speak/", {"text": "Hi"}, format="json").status_code == 503
    assert (
        client.post(
            "/api/accessibility/translate/",
            {"text": "Hello", "source_language": "en-IN", "target_language": "te-IN"},
            format="json",
        ).status_code
        == 503
    )


@pytest.mark.django_db
def test_report_translate_never_overwrites_original_and_enforces_ownership(owner_client, sample_report):
    client, _, _ = owner_client
    set_test_providers(translation=FakeTranslator())

    original_title = sample_report.title
    res = client.post(
        f"/api/reports/{sample_report.id}/translate/",
        {"target_language": "te-IN"},
        format="json",
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["title"].startswith("[te-IN]")
    # URLs and evidence_ids must remain intact
    finding = data["sections"]["market"]["findings"][0]
    assert finding["evidence_ids"] == ["EV-101"]
    assert finding["url"] == "https://example.gov.in/report"

    # Original report is completely unchanged
    sample_report.refresh_from_db()
    assert sample_report.title == original_title

    # Another user gets 404
    from rest_framework.test import APIClient

    other_user = User.objects.create_user(email="other@example.com", password="Password123!")
    other_client = APIClient()
    other_client.force_authenticate(user=other_user)
    assert (
        other_client.post(
            f"/api/reports/{sample_report.id}/translate/",
            {"target_language": "hi-IN"},
            format="json",
        ).status_code
        == 404
    )
    assert (
        other_client.post(
            f"/api/reports/{sample_report.id}/narrate/",
            {"section": "summary"},
            format="json",
        ).status_code
        == 404
    )


@pytest.mark.django_db
def test_report_narrate_and_section_extraction(owner_client, sample_report):
    client, _, _ = owner_client
    set_test_providers(tts=FakeTTS(audio=b"REPORT_AUDIO"))

    text = extract_report_section_text(sample_report, "requirements")
    assert "FSSAI Registration" in text

    res = client.post(
        f"/api/reports/{sample_report.id}/narrate/",
        {"section": "summary", "language": "en-IN"},
        format="json",
    )
    assert res.status_code == 200
    assert res.content == b"REPORT_AUDIO"
    assert res["X-GuidAI-Section"] == "summary"


@pytest.mark.django_db
@override_settings(
    GUIDAI={
        "DEMO_MODE": False,
        "ENABLE_PAID_CALLS": False,
        "DEV_TOOLS": False,
        "ACCESSIBILITY": {
            "VOICE_ENABLED": False,
            "VOICE_PROVIDER": "voicestudio",
            "VOICESTUDIO_BASE_URL": "http://127.0.0.1:3900/v1",
            "VOICESTUDIO_API_KEY": "local",
            "VOICESTUDIO_TTS_MODEL": "tts-1",
            "VOICESTUDIO_STT_MODEL": "whisper-1",
            "VOICESTUDIO_TIMEOUT": 120.0,
            "TRANSLATION_PROVIDER": "indictrans2",
            "INDICTRANS_URL": "",
            "TRANSLATION_TIMEOUT": 60.0,
            "TRANSLATION_DEVICE": "cpu",
            "DEFAULT_LANGUAGE": "en-IN",
            "SUPPORTED_LANGUAGES": ["en-IN", "te-IN", "hi-IN"],
            "AUDIO_MAX_SIZE_MB": 20,
            "AUDIO_MAX_DURATION_SECONDS": 120,
        },
    }
)
def test_voice_disabled_returns_503(owner_client):
    client, _, _ = owner_client
    res = client.post("/api/accessibility/speak/", {"text": "Hello"}, format="json")
    assert res.status_code == 503
    assert res.json()["errors"][0]["code"] == "voice_disabled"


@pytest.mark.django_db
def test_workspace_locale_persists_on_patch(owner_client):
    client, _, ws = owner_client
    res = client.patch(f"/api/businesses/{ws.id}/", {"locale": "te-IN"}, format="json")
    assert res.status_code == 200
    assert res.json()["data"]["locale"] == "te-IN"
    ws.refresh_from_db()
    assert ws.locale == "te-IN"


def test_indian_financial_speech_normalization():
    assert "one lakh fifty thousand rupees" in normalize_text_for_speech("Budget ₹1,50,000", "en-IN")
    assert "ఒక లక్ష యాభై వేల రూపాయలు" in normalize_text_for_speech("బడ్జెట్ ₹1,50,000", "te-IN")
    assert "एक लाख पचास हज़ार रुपये" in normalize_text_for_speech("बजट ₹1,50,000", "hi-IN")


@pytest.mark.django_db
def test_speak_auto_translate_uses_translated_text_and_never_falls_back(owner_client):
    client, _, _ = owner_client
    captured = {}

    class CapturingTTS(FakeTTS):
        def synthesize(self, **kwargs):
            captured["text"] = kwargs.get("text")
            captured["language"] = kwargs.get("language")
            return super().synthesize(**kwargs)

    set_test_providers(tts=CapturingTTS(audio=b"TE_AUDIO"), translation=FakeTranslator())
    res = client.post(
        "/api/accessibility/speak/",
        {"text": "Your custom bakery forecast is ready.", "language": "te-IN", "auto_translate": True},
        format="json",
    )
    assert res.status_code == 200
    assert res["X-GuidAI-Translated"] == "true"
    assert res["X-GuidAI-Language"] == "te-IN"
    assert captured["text"].startswith("[te-IN]")
    assert captured["language"] == "te-IN"

    # Fixed onboarding prompts use the instant pretranslated dictionary
    res_pre = client.post(
        "/api/accessibility/speak/",
        {"text": "What business do you want to start?", "language": "te-IN", "auto_translate": True},
        format="json",
    )
    assert res_pre.status_code == 200
    assert captured["text"] == "మీరు ఏ వ్యాపారాన్ని ప్రారంభించాలనుకుంటున్నారు?"

    # When translation is unavailable, must return 503 instead of silently speaking English
    set_test_providers(tts=CapturingTTS(), translation=FakeTranslator(error=TranslationProviderUnavailable("Offline")))
    res_err = client.post(
        "/api/accessibility/speak/",
        {"text": "Hello owner", "language": "hi-IN", "auto_translate": True},
        format="json",
    )
    assert res_err.status_code == 503


@pytest.mark.django_db
def test_report_narrate_auto_translates_when_missing_cached_translation(owner_client, sample_report):
    client, _, _ = owner_client
    captured = {}

    class CapturingTTS(FakeTTS):
        def synthesize(self, **kwargs):
            captured["text"] = kwargs.get("text")
            return super().synthesize(**kwargs)

    set_test_providers(tts=CapturingTTS(audio=b"AUTO_TE_REPORT"), translation=FakeTranslator())
    res = client.post(
        f"/api/reports/{sample_report.id}/narrate/",
        {"section": "summary", "language": "te-IN"},
        format="json",
    )
    assert res.status_code == 200
    assert res["X-GuidAI-Translated"] == "true"
    assert captured["text"].startswith("[te-IN]")

    # If translation fails, must NOT silently speak English
    set_test_providers(tts=CapturingTTS(), translation=FakeTranslator(error=TranslationProviderUnavailable("Offline")))
    res_fail = client.post(
        f"/api/reports/{sample_report.id}/narrate/",
        {"section": "market", "language": "hi-IN"},
        format="json",
    )
    assert res_fail.status_code == 503
