"""FR-001–FR-005: workspace, conversational briefing, adaptive clarification, extraction and review (PRD §27.3 step 1)."""

from apps.businesses.models import Workspace
from apps.conversations.models import Message
from tests.conftest import BAKERY_FIRST_ANSWER, bakery_onboarded, create_business, data, onboarding, say


def test_create_and_retrieve_workspace_with_stable_id(client):
    business = create_business(client)
    assert business["short_id"].startswith("BUS-")
    again = data(client.get(f"/api/businesses/{business['id']}/"))
    assert again["id"] == business["id"]
    assert again["profile"]["canonical"]["schema_version"] == "business_profile.v1"
    listing = data(client.get("/api/businesses/"))
    assert [b["id"] for b in listing] == [business["id"]]


def test_onboarding_starts_with_first_group_question(client):
    business = create_business(client)
    state = onboarding(client, business["id"])
    assert state["next_question"]["key"] == "group:activity_products"
    assert state["next_question"]["why"]
    assert state["progress"]["total"] == 6
    roles = [m["role"] for m in state["conversation"]["messages"]]
    assert roles == ["assistant", "assistant"]


def test_multi_fact_answer_skips_known_groups(client):
    business = create_business(client)
    conv = onboarding(client, business["id"])["conversation"]["id"]
    reply = say(client, conv, BAKERY_FIRST_ANSWER)
    facts = reply["facts"]
    assert facts["location.city"]["value"] == "Vijayawada"
    assert facts["budget.amount"]["value"] == "200000"
    # Location (group 2) is known, so GuidAI moves to stage & goal (group 3).
    assert reply["next_question"]["key"] == "group:stage_goal"
    assert "Noted" in reply["assistant_message"]["content"]
    # Unknown facts stay unknown (not invented).
    assert "stage" not in facts and "target_customers" not in facts


def test_no_question_is_repeated_and_bakery_followups_asked(client):
    result = bakery_onboarded(client, confirm=False)
    business_id = result["business"]["id"]
    workspace = Workspace.objects.get(id=business_id)
    asked = workspace.profile.onboarding_state["asked"]
    assert len(asked) == len(set(asked))
    # Appendix A: shop size, equipment, capacity, opening hours and product costs are asked for a bakery with a shop.
    for key in ("followup:premises.size_sqft", "followup:equipment", "followup:capacity", "followup:opening_hours", "followup:unit_costs"):
        assert key in asked, key
    # Budget and location were given up front, so their group questions were skipped.
    assert "group:location" not in asked and "group:budget_currency" not in asked
    assert workspace.onboarding_status == "awaiting_review"


def test_unknown_answers_remain_unknown_and_are_not_reasked(client):
    business = create_business(client)
    conv = onboarding(client, business["id"])["conversation"]["id"]
    say(client, conv, "A bakery selling bread and cakes")
    reply = say(client, conv, "Not decided yet")
    facts = reply["facts"]
    assert facts["location.city"]["status"] == "unknown"
    assert facts["location.city"]["value"] is None
    assert reply["next_question"]["key"] == "group:stage_goal"


def test_conflicting_budget_triggers_question(client):
    business = create_business(client)
    conv = onboarding(client, business["id"])["conversation"]["id"]
    say(client, conv, BAKERY_FIRST_ANSWER)
    reply = say(client, conv, "Preparing to open. My budget is 3 lakh.")
    assert reply["next_question"]["key"].startswith("conflict:")
    assert "₹" not in reply["next_question"]["options"][0]["value"]
    resolved = say(client, conv, "", answer={"value": "300000"})
    assert resolved["facts"]["budget.amount"]["value"] == "300000"
    assert not resolved["next_question"]["key"].startswith("conflict:")


def test_quick_reply_and_back_control(client):
    business = create_business(client)
    conv = onboarding(client, business["id"])["conversation"]["id"]
    say(client, conv, BAKERY_FIRST_ANSWER)
    stage = say(client, conv, "", answer={"field": "stage", "value": "pre_launch"})
    assert stage["facts"]["stage"]["value"] == "pre_launch"
    back = say(client, conv, "", action="back")
    assert back["next_question"]["correction"] is True


def test_profile_correction_overrides_and_persists_after_reload(client):
    result = bakery_onboarded(client, confirm=False)
    business_id = result["business"]["id"]
    response = client.patch(f"/api/businesses/{business_id}/", {"facts": {"budget.amount": "180000"}}, format="json")
    assert response.status_code == 200
    reloaded = data(client.get(f"/api/businesses/{business_id}/"))
    fact = reloaded["profile"]["facts"]["budget.amount"]
    assert fact["value"] == "180000"
    assert fact["source"] == "correction"
    assert reloaded["profile"]["canonical"]["budget"]["amount"] == "180000"


def test_invalid_correction_rejected(client):
    business = create_business(client)
    response = client.patch(f"/api/businesses/{business['id']}/", {"facts": {"stage": "flying"}}, format="json")
    assert response.status_code == 400
    body = response.json()
    assert body["status"] == "error" and body["errors"][0]["field"] == "facts.stage"


def test_confirm_requires_activity(client):
    business = create_business(client)
    response = client.post(f"/api/businesses/{business['id']}/profile/confirm/")
    assert response.status_code == 400


def test_confirm_creates_versions_and_keeps_history(client):
    result = bakery_onboarded(client)
    business_id = result["business"]["id"]
    versions = data(client.get(f"/api/businesses/{business_id}/profile/versions/"))
    assert [v["revision"] for v in versions] == [1]
    client.patch(f"/api/businesses/{business_id}/", {"facts": {"budget.amount": "180000"}}, format="json")
    v2 = data(client.post(f"/api/businesses/{business_id}/profile/confirm/"))
    assert v2["revision"] == 2
    assert any(c["key"] == "budget.amount" for c in v2["change_summary"])
    assert [v["revision"] for v in data(client.get(f"/api/businesses/{business_id}/profile/versions/"))] == [2, 1]


def test_messages_are_persisted(client):
    result = bakery_onboarded(client, confirm=False)
    assert Message.objects.filter(conversation_id=result["conversation_id"], role="user").count() >= 5


def test_back_requeues_the_unanswered_question(client):
    # Found by the end-to-end briefing: after going back, the question that was on screen was skipped.
    business = create_business(client)
    conv = onboarding(client, business["id"])["conversation"]["id"]
    say(client, conv, BAKERY_FIRST_ANSWER)
    say(client, conv, "We are preparing to open next month. I want to check costs and licences before launch.")
    say(client, conv, "Families, students and office workers nearby. Walk-in shop sales and WhatsApp orders.")
    say(client, conv, "About 400 square feet")
    say(client, conv, "", action="unknown")
    on_screen = say(client, conv, "About 120 loaves a day")["next_question"]["key"]
    back = say(client, conv, "", action="back")
    assert back["next_question"]["key"] == "followup:capacity" and back["next_question"]["correction"] is True
    corrected = say(client, conv, "About 150 loaves a day")
    assert corrected["facts"]["capacity"]["value"] == "150 loaves a day"
    assert corrected["next_question"]["key"] == on_screen
    asked = Workspace.objects.get(id=business["id"]).profile.onboarding_state["asked"]
    assert len(asked) == len(set(asked))
