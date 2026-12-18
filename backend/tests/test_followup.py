"""FR-014 conversation continuity and §27.3 step 2 (finance-only routing from chat)."""

from apps.agents.intents import classify_intent
from apps.agents.models import AgentExecution
from apps.conversations.models import Conversation
from tests.conftest import add_assumption, bakery_onboarded, data


def new_chat(client, business_id):
    response = client.post("/api/conversations/", {"business_id": business_id}, format="json")
    assert response.status_code == 201
    return data(response)["id"]


def ask(client, conversation_id, text):
    response = client.post(f"/api/conversations/{conversation_id}/messages/", {"content": text}, format="json")
    assert response.status_code == 201, response.json()
    return data(response)["assistant_message"]


def test_intent_routing_matrix():
    cases = {
        "I want to start a bakery.": "general",
        "Is there demand for cakes near me?": "market",
        "Compare nearby bakeries.": "competitors",
        "Can I profit at this price?": "finance",
        "Which licences may apply?": "requirements",
        "Make my next 30-day plan.": "roadmap",
        "Sales fell last month.": "diagnosis",
        "What should I do this week?": "progress",
    }
    for text, expected in cases.items():
        assert classify_intent(text)["primary"] == expected, text


def test_contribution_per_loaf_runs_finance_only(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    chat = new_chat(client, business_id)
    reply = ask(client, chat, "At ₹40 selling price and ₹20 variable cost, what is my contribution per loaf?")
    assert "₹20" in reply["content"] and "50.0% contribution margin" in reply["content"]
    metadata = reply["metadata"]
    assert metadata["routing"]["intent"] == "finance"
    assert metadata["routing"]["executed_modules"] == ["business_understanding", "financial_feasibility"]
    assert metadata["computed"]["loaf"]["contribution_per_unit"] == "20.00"
    # No research, licensing or planning call ran.
    assert not AgentExecution.objects.filter(workspace_id=business_id).exclude(agent_key="financial_feasibility").exists()

    reply = ask(client, chat, "If I sell 50 loaves and fixed costs are ₹805 in the same day?")
    computed = reply["metadata"]["computed"]["loaf"]
    assert computed["revenue"] == "2000.00"
    assert computed["total_contribution"] == "1000.00"
    assert computed["operating_profit"] == "195.00"
    assert computed["break_even_units"] == "41"


def test_zero_contribution_and_missing_cost_via_chat(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    chat = new_chat(client, business_id)
    ask(client, chat, "At ₹40 selling price and ₹20 variable cost, what is my contribution per loaf?")
    reply = ask(client, chat, "What if the variable cost is ₹40 with 50 loaves and fixed costs of ₹805 per day?")
    assert "no finite break-even" in reply["content"].lower()
    fresh = new_chat(client, business_id)
    missing = ask(client, fresh, "Can I profit at this price?")
    assert missing["metadata"].get("needs_input") is True
    assert "selling price" in missing["content"].lower()


def test_followups_use_saved_context_and_persist(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    client.post(f"/api/businesses/{business_id}/analysis-runs/", {"goals": ["requirements", "roadmap"]}, format="json")
    chat = new_chat(client, business_id)
    week = ask(client, chat, "What should I do this week?")
    assert "day 1" in week["content"].lower()
    assert week["metadata"]["citations"] and all(c["type"] == "task" for c in week["metadata"]["citations"])
    licences = ask(client, chat, "Which licences may apply?")
    assert "FSSAI" in licences["content"]
    assert any(c.get("url", "").startswith("https://") for c in licences["metadata"]["citations"])
    conversation = data(client.get(f"/api/conversations/{chat}/"))
    assert len(conversation["messages"]) == 4
    listing = data(client.get(f"/api/businesses/{business_id}/conversations/?kind=followup"))
    assert listing[0]["id"] == chat


def test_diagnosis_asks_for_breakdown_before_advice(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    chat = new_chat(client, business_id)
    reply = ask(client, chat, "Bread sells but cakes do not sell. Should I reduce prices?")
    assert reply["metadata"]["routing"]["intent"] == "diagnosis"
    assert reply["metadata"]["needs_input"] is True
    assert "produce" in reply["content"] and "wasted" in reply["content"]


def test_profile_update_from_chat_keeps_confirmed_version(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    chat = new_chat(client, business_id)
    reply = ask(client, chat, "Actually my budget is ₹1,80,000 now")
    assert "180000" in str(reply["metadata"]["profile_changes"])
    workspace = data(client.get(f"/api/businesses/{business_id}/"))
    assert workspace["profile"]["facts"]["budget.amount"]["value"] == "180000"
    assert workspace["profile"]["state"]["has_unconfirmed_changes"] is True
    assert workspace["profile"]["state"]["latest_version"]["revision"] == 1


def test_conversations_are_isolated(client, other_client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    chat = new_chat(client, business_id)
    assert other_client.get(f"/api/conversations/{chat}/").status_code == 404
    assert other_client.post(f"/api/conversations/{chat}/messages/", {"content": "hi"}, format="json").status_code == 404
    assert other_client.post("/api/conversations/", {"business_id": business_id}, format="json").status_code == 404
    assert Conversation.objects.filter(id=chat).exists()


def test_missing_volume_question_does_not_repeat_the_unit(client, library):
    # Found by the browser test: figures saved from chat (product "loaf") produced "How many loaves of loaf…".
    business_id = bakery_onboarded(client)["business"]["id"]
    add_assumption(client, business_id, "price", "Selling price — loaf", "40", product="loaf", unit="per loaf")
    add_assumption(client, business_id, "variable_cost", "Variable cost — loaf", "20", product="loaf", unit="per loaf")
    reply = ask(client, new_chat(client, business_id), "Can I profit at this price?")
    assert "contributes ₹20.00" in reply["content"]
    assert "loaves of loaf" not in reply["content"]
    assert "How many loaves do you expect to sell per month?" in reply["content"]
