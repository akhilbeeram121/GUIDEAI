"""R3: Compliance Checklist, Curated Support Centres, Monthly Plans & Plan-vs-Actual Variance tests."""

from datetime import date
from decimal import Decimal

import pytest
from django.core.management import call_command

from apps.finance.models import FinancialRecord, MonthlyBusinessPlan
from apps.finance.variance import calculate_plan_vs_actual
from apps.requirements.models import ComplianceChecklistItem
from apps.requirements.rules import (
    SUPPORTED_BUSINESS_TYPES,
    get_requirements,
    load_compliance_rules,
)
from apps.requirements.support_centres import load_support_centres, match_support_centres
from tests.conftest import bakery_onboarded, data


def test_rules_library_loads_and_validates():
    lib = load_compliance_rules()
    rules = lib["rules"]
    assert len(rules) >= 5
    ids = [r["requirement_id"] for r in rules]
    assert len(ids) == len(set(ids))
    for r in rules:
        assert r["official_url"].startswith("https://")
        assert date.fromisoformat(r["verified_at"])
    assert len(lib["business_types"]) >= 8
    covered = set()
    for r in rules:
        covered.update(r["business_types"])
    assert len(covered) >= 8
    assert set(SUPPORTED_BUSINESS_TYPES) <= covered
    for required_id in ("gst-registration", "fssai-registration", "udyam-registration", "local-trade-licence", "shops-establishments"):
        assert required_id in ids


def test_food_vs_non_food_and_unknown_inputs():
    food_profile = {
        "classification": {"activity": {"primary": "food", "detail": "bakery"}},
        "location": {"country": "India", "state": "Andhra Pradesh", "city": "Kakinada"},
        "resources": {"premises": {"status": "available"}},
    }
    food_reqs = {r["requirement_id"]: r for r in get_requirements(food_profile, "food_business")}
    assert food_reqs["fssai-registration"]["status"] == "mandatory"
    assert food_reqs["gst-registration"]["status"] == "conditional"
    assert "Estimated annual turnover" in food_reqs["gst-registration"]["missing_information"]

    svc_profile = {
        "classification": {"activity": {"primary": "services", "detail": "consulting"}},
        "location": {"country": "India", "state": "Andhra Pradesh", "city": "Kakinada"},
    }
    svc_reqs = {r["requirement_id"]: r for r in get_requirements(svc_profile, "professional_services")}
    assert svc_reqs["fssai-registration"]["status"] == "not_applicable"

    missing_loc_profile = {"classification": {"activity": {"primary": "retail"}}}
    retail_reqs = {r["requirement_id"]: r for r in get_requirements(missing_loc_profile, "retail_shop")}
    assert retail_reqs["local-trade-licence"]["status"] == "needs_confirmation"
    assert "State" in retail_reqs["local-trade-licence"]["missing_information"]
    assert retail_reqs["shops-establishments"]["status"] == "needs_confirmation"
    assert "State" in retail_reqs["shops-establishments"]["missing_information"]

    # Fees and processing times are never invented when unverified
    assert "Confirm with the relevant authority" in retail_reqs["local-trade-licence"]["fee"]["notes"]
    assert "Typical time not verified" in retail_reqs["local-trade-licence"]["typical_time"]["notes"]


def test_variance_engine_deterministic_rules():
    # 20% revenue gap -> flagged
    rev = calculate_plan_vs_actual(Decimal("100000"), Decimal("80000"), "higher_is_better")
    assert rev["variance_percentage"] == "20.00"
    assert rev["variance_value"] == "-20000.00"
    assert rev["flagged"] is True
    assert rev["status"] == "warning"

    # 20% expense overspend -> flagged
    exp = calculate_plan_vs_actual(Decimal("50000"), Decimal("60000"), "lower_is_better")
    assert exp["variance_percentage"] == "20.00"
    assert exp["variance_value"] == "10000.00"
    assert exp["flagged"] is True
    assert exp["status"] == "warning"

    # Below 15% and exactly 15% -> NOT flagged
    below = calculate_plan_vs_actual(Decimal("100000"), Decimal("86000"), "higher_is_better")
    assert below["variance_percentage"] == "14.00"
    assert below["flagged"] is False
    assert below["status"] == "on_track"

    exact = calculate_plan_vs_actual(Decimal("100000"), Decimal("85000"), "higher_is_better")
    assert exact["variance_percentage"] == "15.00"
    assert exact["flagged"] is False

    # Zero planned value does not crash
    zero_plan = calculate_plan_vs_actual(Decimal("0"), Decimal("5000"), "higher_is_better")
    assert zero_plan["status"] == "not_available"
    assert zero_plan["flagged"] is False
    assert zero_plan["variance_percentage"] is None


def test_support_centres_directory_and_ranking():
    centres = load_support_centres()
    assert len(centres) >= 5
    for c in centres:
        assert c["official_url"].startswith("https://")
        assert date.fromisoformat(c["verified_at"])

    profile = {
        "classification": {"activity": {"primary": "food", "detail": "bakery"}},
        "location": {"country": "India", "state": "Andhra Pradesh", "city": "Kakinada"},
        "stage": "pre_launch",
    }
    matched = match_support_centres(profile, business_type="food_business")
    assert matched
    # Same-city centre (Kakinada) ranks first before other AP cities
    assert matched[0]["city"] == "Kakinada"
    assert matched[0]["distance_km"] is not None
    # Centres without coordinates never invent a fake distance
    apis = next(c for c in matched if c["centre_id"] == "ap-innovation-society")
    assert apis["distance_km"] is None


def test_compliance_checklist_and_support_centres_api(client, other_client, library):
    business_id = bakery_onboarded(client)["business"]["id"]

    # Compliance listing
    comp = data(client.get(f"/api/businesses/{business_id}/compliance/"))
    assert len(comp["supported_business_types"]) >= 8
    ids = {i["requirement_id"] for i in comp["items"]}
    assert {"fssai-registration", "gst-registration", "udyam-registration", "local-trade-licence", "shops-establishments"} <= ids
    assert comp["support_centres"]

    # Update progress, documents, and notes -> persists
    doc = comp["items"][0]["documents"][0]
    updated = data(
        client.patch(
            f"/api/businesses/{business_id}/compliance/fssai-registration/",
            {"status": "in_progress", "notes": "Applied on FoSCoS", "document_checklist": {doc: True}},
            format="json",
        )
    )
    assert updated["progress"]["status"] == "in_progress"
    assert updated["progress"]["notes"] == "Applied on FoSCoS"
    assert updated["progress"]["document_checklist"][doc] is True
    assert ComplianceChecklistItem.objects.filter(workspace_id=business_id, requirement_id="fssai-registration").exists()

    # Support centres endpoint
    sc = data(client.get(f"/api/businesses/{business_id}/support-centres/"))
    assert sc["centres"]

    # Cross-user isolation -> 404
    assert other_client.get(f"/api/businesses/{business_id}/compliance/").status_code == 404
    assert other_client.patch(f"/api/businesses/{business_id}/compliance/fssai-registration/", {"status": "completed"}, format="json").status_code == 404
    assert other_client.get(f"/api/businesses/{business_id}/support-centres/").status_code == 404


def test_monthly_plan_and_growth_tracker_api(client, other_client, library):
    business_id = bakery_onboarded(client)["business"]["id"]

    # Mixed currency rejected
    bad_curr = client.post(
        f"/api/businesses/{business_id}/monthly-plans/",
        {"month": "2026-12", "metric_key": "revenue", "planned_value": "100000", "currency": "USD"},
        format="json",
    )
    assert bad_curr.status_code == 400

    # Create monthly revenue & expense plans
    rev_plan = client.post(
        f"/api/businesses/{business_id}/monthly-plans/",
        {"month": "2026-12", "metric_key": "revenue", "metric_label": "Monthly Revenue", "planned_value": "100000", "direction": "higher_is_better"},
        format="json",
    )
    assert rev_plan.status_code == 201
    plan_id = data(rev_plan)["id"]

    # Duplicate plan for same workspace, month and metric rejected
    dup = client.post(
        f"/api/businesses/{business_id}/monthly-plans/",
        {"month": "2026-12", "metric_key": "revenue", "metric_label": "Monthly Revenue", "planned_value": "120000"},
        format="json",
    )
    assert dup.status_code == 400

    # Update via PATCH works
    patched = data(client.patch(f"/api/monthly-plans/{plan_id}/", {"planned_value": "100000"}, format="json"))
    assert patched["planned_value"] == "100000.00"

    exp_plan = client.post(
        f"/api/businesses/{business_id}/monthly-plans/",
        {"month": "2026-12", "metric_key": "expenses", "metric_label": "Monthly Expenses", "planned_value": "50000", "direction": "lower_is_better"},
        format="json",
    )
    assert exp_plan.status_code == 201

    # Reuse existing FinancialRecord actuals
    client.post(
        f"/api/businesses/{business_id}/financial-records/",
        {"kind": "sale", "amount": "80000", "occurred_on": "2026-12-10", "settled": True},
        format="json",
    )
    client.post(
        f"/api/businesses/{business_id}/financial-records/",
        {"kind": "expense", "amount": "60000", "occurred_on": "2026-12-10", "settled": True},
        format="json",
    )

    pva = data(client.get(f"/api/businesses/{business_id}/plan-vs-actual/"))
    assert pva["flagged_count"] == 2
    rev_row = next(c for c in pva["comparisons"] if c["metric_key"] == "revenue")
    assert rev_row["actual_value"] == "80000.00"
    assert rev_row["variance_percentage"] == "20.00"
    assert rev_row["flagged"] is True

    flags = data(client.get(f"/api/businesses/{business_id}/plan-vs-actual/flags/"))
    assert flags["flagged_count"] == 2

    gt = data(client.get(f"/api/businesses/{business_id}/growth-tracker/"))
    assert len(gt["plans"]) == 2
    assert gt["flagged_count"] == 2

    # Cross-user isolation -> 404
    assert other_client.get(f"/api/businesses/{business_id}/growth-tracker/").status_code == 404
    assert other_client.post(f"/api/businesses/{business_id}/monthly-plans/", {"month": "2026-12", "metric_key": "profit", "planned_value": "1000"}, format="json").status_code == 404
    assert other_client.patch(f"/api/monthly-plans/{plan_id}/", {"planned_value": "1"}, format="json").status_code == 404


@pytest.mark.django_db
def test_seed_demo_command():
    call_command("seed_demo")
    assert MonthlyBusinessPlan.objects.filter(metric_key="revenue", planned_value=Decimal("100000.00")).exists()
    assert MonthlyBusinessPlan.objects.filter(metric_key="expenses", planned_value=Decimal("50000.00")).exists()
    assert FinancialRecord.objects.filter(source_key="r3_demo", kind=FinancialRecord.Kind.SALE, amount=Decimal("80000.00")).exists()
    assert FinancialRecord.objects.filter(source_key="r3_demo", kind=FinancialRecord.Kind.EXPENSE, amount=Decimal("60000.00")).exists()
