"""FR-011 requirements labels and official sources; Phase 2 reviewed library retrieval (RAG) and coverage gaps."""

from datetime import date, timedelta

from apps.requirements.models import RequirementLibraryEntry
from apps.requirements.rules import FactsView, evaluate
from apps.requirements.services import active_entries, search_passages
from tests.conftest import data


def view(**kwargs):
    defaults = dict(activity="food", activity_detail="bakery", state="Andhra Pradesh", city="Vijayawada", country="India", team_size=2, premises="available", channels=["physical_store"], products=["bread"])
    defaults.update(kwargs)
    return FactsView(**defaults)


def test_fssai_tiers_from_turnover():
    params = {"registration_max_turnover": 15000000, "state_max_turnover": 500000000}
    assert evaluate("fssai_food_business", view(), params).status == "mandatory_verified"
    assert evaluate("fssai_food_business", view(estimated_annual_turnover=720000), params).tier == "Registration"
    assert evaluate("fssai_food_business", view(estimated_annual_turnover=20000000), params).tier == "State licence"
    assert evaluate("fssai_food_business", view(activity="services"), params) is None


def test_gst_labels_are_conditional_not_definitive():
    params = {"goods_threshold": 4000000, "services_threshold": 2000000, "special_goods_threshold": 2000000, "special_services_threshold": 1000000,
              "special_goods_states": ["Telangana"], "special_services_states": ["Manipur"]}
    below = evaluate("gst_registration", view(estimated_annual_turnover=720000), params)
    assert below.status == "conditional" and "below" in below.reason
    above = evaluate("gst_registration", view(estimated_annual_turnover=5000000), params)
    assert above.status == "conditional" and "likely required" in above.reason
    telangana = evaluate("gst_registration", view(state="Telangana", estimated_annual_turnover=2500000), params)
    assert "above" in telangana.reason


def test_headcount_rules():
    assert evaluate("epf_coverage", view(team_size=2), {"threshold": 20}).status == "not_applicable"
    assert evaluate("epf_coverage", view(team_size=25), {"threshold": 20}).status == "conditional"
    assert evaluate("esic_coverage", view(team_size=None), {"threshold": 10}).status == "needs_confirmation"


def test_local_rules_need_confirmation():
    assert evaluate("ap_shops_establishments", view(), {}).status == "needs_confirmation"
    assert evaluate("ap_municipal_trade_licence", view(premises="online_only"), {}).status == "not_applicable"
    assert evaluate("ap_shops_establishments", view(state="Kerala"), {}) is None


def test_library_seed_has_official_sources_and_dates(library):
    entries = active_entries(date(2026, 12, 20))
    assert len(entries) == 9
    for entry in entries:
        assert entry["official_url"].startswith("https://") and entry["source_url"].startswith("https://")
        assert entry["reviewed_at"] == "2026-12-18"
        assert entry["passages"]
    assert not any(e["is_stale"] for e in entries)
    later = active_entries(date(2026, 12, 18) + timedelta(days=91))
    assert all(e["is_stale"] for e in later)


def test_retrieval_matches_and_coverage_gap(library):
    entries = active_entries()
    hits = search_passages(entries, "Do I need an FSSAI licence for my bakery?", activity="food", state="Andhra Pradesh", country="India")
    assert hits["matches"] and hits["matches"][0]["entry_key"] == "fssai-registration-licence"
    assert hits["matches"][0]["reviewed_at"] == "2026-12-18"
    gap = search_passages(entries, "aviation fuel permit drones", activity="food", state="Andhra Pradesh", country="India")
    assert gap["coverage_gap"] is True and gap["matches"] == []
    scoped = search_passages(entries, "trade licence municipal", activity="food", state="Kerala", country="India")
    assert all(m["entry_key"] != "ap-municipal-trade-licence" for m in scoped["matches"])


def test_library_api(client, library):
    listing = data(client.get("/api/requirements-library/"))
    assert listing["coverage"]["states"] == ["Andhra Pradesh"]
    assert all("rule_params" not in e for e in listing["entries"])
    result = data(client.get("/api/requirements-library/search/?q=GST%20registration%20threshold&activity=food&state=Andhra%20Pradesh"))
    assert result["matches"][0]["entry_key"] == "gst-registration"
    assert client.get("/api/requirements-library/search/?q=").status_code == 400


def test_stale_entries_downgraded_in_analysis(client, library):
    from tests.conftest import bakery_onboarded

    RequirementLibraryEntry.objects.update(reviewed_at=date(2025, 1, 1))
    business_id = bakery_onboarded(client)["business"]["id"]
    client.post(f"/api/businesses/{business_id}/analysis-runs/", {"goals": ["requirements"]}, format="json")
    reqs = data(client.get(f"/api/businesses/{business_id}/requirements/"))["requirements"]
    fssai = next(r for r in reqs if r["key"] == "fssai-registration-licence")
    assert fssai["is_stale"] is True and fssai["status"] == "needs_confirmation"
    assert "Re-verify" in fssai["warnings"][0]


def test_outside_coverage_is_disclosed(client, library):
    from tests.conftest import create_business, onboarding, say

    business = create_business(client, name="Kochi Cafe")
    conv = onboarding(client, business["id"])["conversation"]["id"]
    say(client, conv, "A cafe in Kochi, Kerala serving coffee and snacks")
    client.post(f"/api/businesses/{business['id']}/profile/confirm/")
    client.post(f"/api/businesses/{business['id']}/analysis-runs/", {"goals": ["requirements"]}, format="json")
    result = data(client.get(f"/api/businesses/{business['id']}/requirements/"))
    assert result["status"] == "partial"
    assert any("Kerala are outside" in n for n in result["coverage"]["notes"])
    keys = {r["key"] for r in result["requirements"]}
    assert "fssai-registration-licence" in keys and "ap-shops-establishments" not in keys
