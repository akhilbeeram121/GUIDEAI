from __future__ import annotations

import copy
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.agents.providers import llm as llm_module
from apps.agents.providers import search as search_module
from apps.agents.providers.base import ProviderNotConfigured
from apps.agents.providers.llm import UnavailableLLMProvider
from apps.agents.providers.search import UnavailableSearchProvider
from apps.requirements.services import load_library


@pytest.fixture(autouse=True)
def guidai_settings(settings):
    cfg = copy.deepcopy(settings.GUIDAI)
    cfg["JOBS"]["EAGER"] = True
    cfg["DEMO_MODE"] = False
    cfg["ENABLE_PAID_CALLS"] = False
    cfg["RUN"]["TRANSIENT_RETRIES"] = 1
    settings.GUIDAI = cfg
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {k: "10000/min" for k in settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]}}
    yield settings


@pytest.fixture(autouse=True)
def default_providers():
    """By default no external providers are configured (honest unavailable state)."""
    search_module.set_test_search_provider(UnavailableSearchProvider(ProviderNotConfigured("not configured in tests", provider="none")))
    llm_module.set_test_llm_provider(UnavailableLLMProvider("none", ProviderNotConfigured("not configured in tests", provider="none")))
    yield
    search_module.set_test_search_provider(None)
    llm_module.set_test_llm_provider(None)


@pytest.fixture(autouse=True)
def _clear_cache():
    from django.core.cache import cache

    cache.clear()
    yield


@pytest.fixture
def library(db):
    load_library()


@pytest.fixture
def user(db) -> User:
    return User.objects.create_user(email="owner@example.com", password="Str0ng!pass-123", full_name="Owner One")


@pytest.fixture
def other_user(db) -> User:
    return User.objects.create_user(email="other@example.com", password="Str0ng!pass-456", full_name="Owner Two")


@pytest.fixture
def client(user) -> APIClient:
    api = APIClient()
    api.force_login(user)
    return api


@pytest.fixture
def other_client(other_user) -> APIClient:
    api = APIClient()
    api.force_login(other_user)
    return api


def data(response) -> Any:
    body = response.json()
    assert "request_id" in body and "status" in body, body
    return body["data"]


def create_business(client: APIClient, name: str = "Sweet Crust Bakery", **extra) -> dict[str, Any]:
    response = client.post("/api/businesses/", {"name": name, "currency": "INR", "timezone": "Asia/Kolkata", **extra}, format="json")
    assert response.status_code == 201, response.json()
    return data(response)


def onboarding(client: APIClient, business_id: str) -> dict[str, Any]:
    return data(client.get(f"/api/businesses/{business_id}/onboarding/"))


def say(client: APIClient, conversation_id: str, content: str = "", **extra) -> dict[str, Any]:
    payload = {"content": content, **extra}
    response = client.post(f"/api/conversations/{conversation_id}/messages/", payload, format="json")
    assert response.status_code == 201, response.json()
    return data(response)


BAKERY_FIRST_ANSWER = (
    "I want to start a bakery in Vijayawada, Andhra Pradesh selling bread, cakes and puffs. "
    "I have access to a shop and two chefs, and a budget of ₹2,00,000."
)


def bakery_onboarded(client: APIClient, *, confirm: bool = True) -> dict[str, Any]:
    business = create_business(client)
    conv = onboarding(client, business["id"])["conversation"]["id"]
    say(client, conv, BAKERY_FIRST_ANSWER)
    say(client, conv, "We are preparing to open next month. I want to check costs and licences before launch.")
    say(client, conv, "Families, students and office workers nearby. Walk-in shop sales and WhatsApp orders.")
    say(client, conv, "", answer={"field": "business_models", "value": ["B2C"]})
    say(client, conv, "", action="unknown")  # revenue model or next follow-up
    state = onboarding(client, business["id"])
    guard = 0
    while state["next_question"] and guard < 12:
        say(client, conv, "", action="unknown")
        state = onboarding(client, business["id"])
        guard += 1
    if confirm:
        response = client.post(f"/api/businesses/{business['id']}/profile/confirm/", format="json")
        assert response.status_code == 201, response.json()
    return {"business": business, "conversation_id": conv}


def add_assumption(client: APIClient, business_id: str, category: str, label: str, amount: str, product: str = "Bread", unit: str = "per loaf"):
    response = client.post(
        f"/api/businesses/{business_id}/assumptions/",
        {"category": category, "label": label, "amount": amount, "product": product, "unit": unit, "source_type": "user_provided"},
        format="json",
    )
    assert response.status_code == 201, response.json()
    return data(response)
