from __future__ import annotations

import pytest

from apps.accounts.models import User
from apps.agents.providers.llm import LLMResult, set_test_llm_provider
from apps.businesses.models import BusinessProfile, Workspace
from apps.conversations.followup import FollowupService
from apps.conversations.models import Conversation


class EchoDistinctLLM:
    name = "fake_gemini"
    model = "gemini-test"

    def __init__(self):
        self.calls = 0

    def is_available(self):
        return True

    def status(self):
        return {"provider": self.name, "available": True, "model": self.model}

    def complete_json(self, *, system, user, schema, schema_name, ctx):
        self.calls += 1
        return LLMResult(
            data=schema.model_validate({"answer": f"Dynamic answer #{self.calls} for prompt."}),
            provider=self.name,
            model=self.model,
            raw="{}",
        )


@pytest.fixture(autouse=True)
def reset_llm():
    yield
    set_test_llm_provider(None)


@pytest.mark.django_db
def test_general_chat_uses_llm_even_without_confirmed_profile():
    llm = EchoDistinctLLM()
    set_test_llm_provider(llm)
    user = User.objects.create_user(email="general@example.com", password="Password123!")
    ws = Workspace.objects.create(owner=user, name="New Cafe", currency="INR", locale="en-IN")
    BusinessProfile.objects.get_or_create(workspace=ws)
    conv = Conversation.objects.create(workspace=ws, kind=Conversation.Kind.FOLLOWUP, title="Test")
    svc = FollowupService(conv, user)

    r1 = svc.respond("What is your name?")["assistant_message"]
    r2 = svc.respond("Can you help me start a cafe?")["assistant_message"]

    assert r1["content"] != r2["content"]
    assert "does not have a confirmed profile yet" not in r1["content"]
    assert r1["metadata"]["used_saved_data"] is False
    assert r1["metadata"]["fallback"] is False
    assert r1["metadata"]["llm"]["model"] == "gemini-test"
    assert llm.calls == 2
