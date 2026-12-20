from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from apps.accessibility.exceptions import TranslationProviderUnavailable
from apps.accessibility.providers import set_test_providers
from apps.accessibility.providers.base import (
    ProviderHealth,
    SpeechSynthesisResult,
    TranslationResult,
)
from apps.accessibility.summary_service import validate_summary_grounding
from apps.accounts.models import User
from apps.agents.providers.llm import LLMResult, set_test_llm_provider
from apps.businesses.models import BusinessProfile, Workspace
from apps.reports.models import BusinessReport


class FakeLLM:
    name = "fake_llm"
    model = "fake-gemini"

    def __init__(self, *, text: str, available: bool = True):
        self.text = text
        self.available = available
        self.calls = 0

    def is_available(self) -> bool:
        return self.available

    def complete_json(self, *, system, user, schema, schema_name, ctx):
        self.calls += 1
        data = schema.model_validate({"summary": self.text})
        return LLMResult(data=data, provider=self.name, model=self.model, raw="{}")


class FakeTranslator:
    name = "indictrans2"

    def __init__(self, *, error=None):
        self.error = error
        self.calls = 0

    def health(self):
        return ProviderHealth(provider=self.name, available=self.error is None)

    def translate(self, *, text, source_language, target_language):
        self.calls += 1
        if self.error:
            raise self.error
        return TranslationResult(
            translated_text=f"[{target_language}] {text}",
            source_language=source_language,
            target_language=target_language,
            provider=self.name,
            model="indictrans2-test",
            preserved_tokens_ok=True,
        )


class FakeTTS:
    name = "voicestudio"

    def __init__(self):
        self.calls = 0
        self.last_text = ""

    def health(self):
        return ProviderHealth(provider=self.name, available=True)

    def synthesize(self, *, text, voice="default", language=None, speed=1.0, response_format="mp3"):
        self.calls += 1
        self.last_text = text
        return SpeechSynthesisResult(
            audio_bytes=b"SUMMARY_AUDIO_BYTES",
            content_type="audio/mpeg",
            provider=self.name,
            model="tts-1",
            voice=voice,
            language=language or "en-IN",
        )


@pytest.fixture(autouse=True)
def reset_all_providers():
    yield
    set_test_llm_provider(None)
    set_test_providers(stt=None, tts=None, translation=None)


@pytest.fixture
def summary_setup():
    user = User.objects.create_user(email="summary@example.com", password="Password123!")
    ws = Workspace.objects.create(owner=user, name="Kakinada Bakery", currency="INR", locale="en-IN")
    BusinessProfile.objects.get_or_create(workspace=ws)
    report = BusinessReport.objects.create(
        workspace=ws,
        version=1,
        status=BusinessReport.Status.COMPLETE,
        title="Kakinada Bakery Feasibility Report",
        sections={
            "market": {
                "findings": [
                    {"statement": "Local bakery demand grew 15% in 2026 with average spend ₹250."}
                ]
            },
            "financials": {
                "products": [
                    {"name": "Bread Loaf", "explanations": ["Estimated investment ₹1,50,000 with break-even at 120 units."]}
                ]
            },
            "requirements": {
                "requirements": [
                    {"name": "FSSAI Registration", "status_label": "Mandatory"}
                ]
            },
        },
        warnings=["Confirm rent estimate with landlord before signing."],
        assumptions=["Operating 26 days per month."],
    )
    client = APIClient()
    client.force_authenticate(user=user)
    return client, user, ws, report


def test_grounding_validator_accepts_source_figures_and_rejects_hallucinations():
    source = '{"investment": 150000, "growth": "15%", "spend": "₹250"}'
    ok, missing = validate_summary_grounding(
        "You need ₹1,50,000 to start. Demand grew 15% with average spend ₹250.", source
    )
    assert ok is True
    assert missing == []

    bad_ok, bad_tokens = validate_summary_grounding(
        "You will earn ₹9,99,000 profit with 85% margin.", source
    )
    assert bad_ok is False
    assert "₹9,99,000" in bad_tokens
    assert "85%" in bad_tokens


@pytest.mark.django_db
def test_summary_generation_caching_translation_and_narration(summary_setup):
    client, _, _, report = summary_setup
    valid_text = (
        "Kakinada Bakery is a promising local food business with an estimated investment of ₹1,50,000. "
        "Market findings indicate demand grew 15% in 2026 with an average customer spend of ₹250. "
        "Key requirements include mandatory FSSAI Registration before opening. "
        "As a next step, confirm the rent estimate with the landlord before signing any lease."
    )
    llm = FakeLLM(text=valid_text)
    translator = FakeTranslator()
    tts = FakeTTS()
    set_test_llm_provider(llm)
    set_test_providers(tts=tts, translation=translator)

    # 1. Generate in English
    r1 = client.post(f"/api/reports/{report.id}/summary/", {"language": "en-IN"}, format="json")
    assert r1.status_code == 200
    d1 = r1.json()["data"]
    assert d1["summary_cached"] is False
    assert d1["summary_text"] == valid_text
    assert llm.calls == 1

    # 2. Cached repeat in English skips LLM
    r2 = client.post(f"/api/reports/{report.id}/summary/", {"language": "en-IN"}, format="json")
    assert r2.status_code == 200
    assert r2.json()["data"]["summary_cached"] is True
    assert llm.calls == 1

    # 3. Request Telugu summary: tries direct native LLM first, falls back to IndicTrans2 when LLM returns English
    r3 = client.post(f"/api/reports/{report.id}/summary/", {"language": "te-IN"}, format="json")
    assert r3.status_code == 200
    d3 = r3.json()["data"]
    assert d3["summary_text"].startswith("[te-IN]")
    assert d3["translation_cached"] is False
    assert llm.calls == 2  # 1 for EN canonical + 1 direct TE attempt (fell back to IndicTrans2)
    first_tr_calls = translator.calls
    assert first_tr_calls >= 1

    # 4. Cached repeat in Telugu skips both LLM and translator
    r4 = client.post(f"/api/reports/{report.id}/summary/", {"language": "te-IN"}, format="json")
    assert r4.status_code == 200
    assert r4.json()["data"]["translation_cached"] is True
    assert llm.calls == 2
    assert translator.calls == first_tr_calls

    # 5. Narrate summary in Telugu reuses cached translation & caches audio
    n1 = client.post(f"/api/reports/{report.id}/summary/narrate/", {"language": "te-IN"}, format="json")
    assert n1.status_code == 200
    assert n1["X-GuidAI-Translated"] == "true"
    assert n1["X-GuidAI-Cache-Hit"] == "false"
    assert tts.calls == 1

    n2 = client.post(f"/api/reports/{report.id}/summary/narrate/", {"language": "te-IN"}, format="json")
    assert n2.status_code == 200
    assert n2["X-GuidAI-Cache-Hit"] == "true"
    assert tts.calls == 1

    # Original report is untouched
    report.refresh_from_db()
    assert report.title == "Kakinada Bakery Feasibility Report"


@pytest.mark.django_db
def test_summary_rejects_hallucinated_financial_values(summary_setup):
    client, _, _, report = summary_setup
    llm = FakeLLM(text="This bakery needs ₹9,99,000 investment and guarantees 85% monthly profit margin.")
    set_test_llm_provider(llm)
    res = client.post(f"/api/reports/{report.id}/summary/", {"language": "en-IN"}, format="json")
    assert res.status_code == 422
    assert res.json()["errors"][0]["code"] == "summary_validation_failed"
    assert llm.calls == 2  # Retried once with feedback before rejecting


@pytest.mark.django_db
def test_summary_provider_unavailable_and_ownership(summary_setup):
    client, _, _, report = summary_setup
    set_test_llm_provider(FakeLLM(text="", available=False))
    res = client.post(f"/api/reports/{report.id}/summary/", {"language": "en-IN"}, format="json")
    assert res.status_code == 503

    other = User.objects.create_user(email="stranger@example.com", password="Password123!")
    other_client = APIClient()
    other_client.force_authenticate(user=other)
    assert other_client.get(f"/api/reports/{report.id}/summary/").status_code == 404
    assert other_client.post(f"/api/reports/{report.id}/summary/", {"language": "en-IN"}, format="json").status_code == 404
    assert other_client.post(f"/api/reports/{report.id}/summary/narrate/", {"language": "en-IN"}, format="json").status_code == 404
