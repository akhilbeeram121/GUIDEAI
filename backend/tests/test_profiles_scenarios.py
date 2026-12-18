"""PRD §26.2 minimum test profiles run end-to-end through the API (fixture search, no LLM)."""

import pytest

from apps.agents.providers import search as search_module
from tests.conftest import create_business, data, onboarding, say
from tests.fakes import BAKERY_SEARCH, FakeSearch

ALL = ["market", "competitors", "financials", "requirements", "roadmap"]


def onboard(client, name, messages):
    business = create_business(client, name=name)
    conv = onboarding(client, business["id"])["conversation"]["id"]
    for message in messages:
        say(client, conv, message)
    state = onboarding(client, business["id"])
    guard = 0
    while state["next_question"] and guard < 20:
        say(client, conv, "", action="unknown")
        state = onboarding(client, business["id"])
        guard += 1
    assert state["next_question"] is None
    confirm = client.post(f"/api/businesses/{business['id']}/profile/confirm/")
    assert confirm.status_code == 201, confirm.json()
    return business["id"], state["facts"]


def analyse(client, business_id, goals=ALL):
    run = data(client.post(f"/api/businesses/{business_id}/analysis-runs/", {"goals": goals}, format="json"))
    run = data(client.get(f"/api/analysis-runs/{run['id']}/"))
    return run, {m["agent_key"]: m for m in run["modules"]}


@pytest.fixture(autouse=True)
def search():
    search_module.set_test_search_provider(FakeSearch(BAKERY_SEARCH))


def test_profile_prelaunch_bakery(client, library):
    business_id, facts = onboard(client, "Sweet Crust Bakery", [
        "I want to start a bakery in Vijayawada, Andhra Pradesh selling bread, cakes and puffs. I have access to a shop and two chefs, and a budget of ₹2,00,000.",
        "Preparing to open next month; I want to check costs and licences.",
        "Families and office workers nearby; walk-in shop and WhatsApp orders.",
    ])
    assert facts["premises.status"]["value"] == "available"
    run, mods = analyse(client, business_id)
    reqs = {r["key"]: r["status"] for r in mods["business_requirements"]["output"]["data"]["requirements"]}
    assert reqs["fssai-registration-licence"] == "mandatory_verified"
    assert mods["market_research"]["status"] == "completed"
    assert mods["financial_feasibility"]["status"] == "needs_input"  # no costs entered yet → asks, does not guess
    questions = [q["question"] for q in mods["financial_feasibility"]["missing_inputs"]]
    assert any("selling price" in q for q in questions)
    roadmap = mods["strategy_roadmap"]["output"]["data"]
    assert any("Calculate the cost per unit" in t["title"] for t in roadmap["tasks"])
    assert run["status"] == "partial"


def test_profile_home_handmade(client, library):
    business_id, facts = onboard(client, "Wick & Wax", ["I make handmade candles and soaps at home and sell them on Instagram. Just me, budget ₹25,000."])
    assert facts["premises.status"]["value"] == "home_based"
    assert facts["location.city"]["status"] == "unknown"
    run, mods = analyse(client, business_id, ["market", "competitors", "requirements", "roadmap"])
    assert mods["competitor_intelligence"]["status"] == "needs_input"
    assert mods["business_requirements"]["status"] == "needs_input"
    assert mods["market_research"]["status"] in {"completed", "partial"}
    assert run["status"] == "partial"


def test_profile_existing_service_declining(client, library):
    business_id, facts = onboard(client, "Glow Salon", ["We have been running a beauty salon in Guntur, Andhra Pradesh for 3 years. Sales dropped in the last two months; monthly sales were ₹1,20,000. We have 4 staff."])
    assert facts["performance.sales_trend"]["value"] == "declining"
    run, mods = analyse(client, business_id, ["requirements", "roadmap"])
    reqs = {r["key"]: r["status"] for r in mods["business_requirements"]["output"]["data"]["requirements"]}
    assert "fssai-registration-licence" not in reqs
    assert reqs["esic-coverage"] == "not_applicable"
    titles = [t["title"] for t in mods["strategy_roadmap"]["output"]["data"]["tasks"]]
    assert "Record sales by product for the last three months" in titles
    chat = data(client.post("/api/conversations/", {"business_id": business_id}, format="json"))["id"]
    reply = data(client.post(f"/api/conversations/{chat}/messages/", {"content": "Sales fell last month."}, format="json"))["assistant_message"]
    assert reply["metadata"]["routing"]["intent"] == "diagnosis"


def test_profile_online_d2c(client, library):
    business_id, facts = onboard(client, "Glow Naturals", ["I run an online D2C skincare brand selling soaps and lotions on Amazon and my own website to working women. We are based in Bengaluru, Karnataka."])
    assert "D2C" in facts["business_models"]["value"]
    assert set(facts["sales_channels"]["value"]) >= {"marketplace", "own_website"}
    run, mods = analyse(client, business_id, ["requirements"])
    data_ = mods["business_requirements"]["output"]["data"]
    reqs = {r["key"]: r for r in data_["requirements"]}
    assert reqs["legal-metrology-packaged"]["status"] == "conditional"
    assert any("online" in c.lower() for c in reqs["gst-registration"]["conditions"])
    assert any("Karnataka are outside" in n for n in data_["coverage"]["notes"])


def test_profile_incomplete_no_invention(client, library):
    business_id, facts = onboard(client, "Food Idea", ["I want to start something with food."])
    known = {k for k, v in facts.items() if v["status"] == "known" and k != "description"}
    assert known <= {"activity.primary", "activity.detail"}
    run, mods = analyse(client, business_id, ["financials", "requirements", "competitors"])
    assert mods["financial_feasibility"]["status"] == "needs_input"
    assert mods["business_requirements"]["status"] == "needs_input"
    assert mods["competitor_intelligence"]["status"] == "needs_input"
    assert run["status"] == "needs_input"
    report = data(client.get(f"/api/businesses/{business_id}/reports/latest/"))
    assert report["status"] == "needs_input"
