"""FR-013, FR-016, FR-018: saved reports, PDF export, comparison, actuals and cash flow (PRD §27.3 step 5, §27.4 steps 2–4)."""

import pytest

from apps.agents.providers import search as search_module
from tests.conftest import add_assumption, bakery_onboarded, data
from tests.fakes import BAKERY_SEARCH, FakeSearch


@pytest.fixture
def analysed(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    add_assumption(client, business_id, "price", "Selling price", "40")
    add_assumption(client, business_id, "variable_cost", "Ingredients", "20")
    search_module.set_test_search_provider(FakeSearch(BAKERY_SEARCH))
    client.post(f"/api/businesses/{business_id}/analysis-runs/", {"goals": ["market", "competitors", "financials", "requirements", "roadmap"]}, format="json")
    return business_id


def test_report_contains_evidence_and_official_sources(client, analysed):
    report = data(client.get(f"/api/businesses/{analysed}/reports/latest/"))
    sections = report["sections"]
    assert sections["evidence"] and all(e["url"].startswith("https://") and e["accessed_at"] for e in sections["evidence"])
    evidence_ids = {e["id"] for e in sections["evidence"]}
    for finding in sections["market"]["findings"]:
        assert set(finding["evidence_ids"]) <= evidence_ids
    reqs = sections["requirements"]["requirements"]
    fssai = next(r for r in reqs if r["key"] == "fssai-registration-licence")
    assert fssai["status"] == "mandatory_verified"
    assert fssai["official_url"] == "https://foscos.fssai.gov.in/"
    assert fssai["verified_at"] == "2026-12-18"
    epf = next(r for r in reqs if r["key"] == "epf-coverage")
    assert epf["status"] == "not_applicable"  # two chefs < 20
    assert sections["requirements"]["disclaimer"]
    assert report["stale"] is False


def test_pdf_export_includes_key_sections(client, analysed):
    report = data(client.get(f"/api/businesses/{analysed}/reports/latest/"))
    response = client.get(f"/api/reports/{report['id']}/pdf/")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    content = b"".join(response.streaming_content) if hasattr(response, "streaming_content") else response.content
    assert content.startswith(b"%PDF")
    assert len(content) > 4000
    assert "attachment" in response["Content-Disposition"]


def test_report_versions_compare_and_isolation(client, other_client, analysed):
    client.patch(f"/api/businesses/{analysed}/", {"facts": {"budget.amount": "180000"}}, format="json")
    client.post(f"/api/businesses/{analysed}/profile/confirm/")
    client.post(f"/api/businesses/{analysed}/analysis-runs/", {"goals": ["financials", "requirements"]}, format="json")
    reports = data(client.get(f"/api/businesses/{analysed}/reports/"))
    assert [r["version"] for r in reports] == [2, 1]
    old = data(client.get(f"/api/reports/{reports[1]['id']}/"))
    assert old["stale"] is True  # profile changed since this report
    comparison = data(client.get(f"/api/reports/compare/?base={reports[1]['id']}&target={reports[0]['id']}"))
    assert any(c["field"] == "budget" for c in comparison["profile_changes"])
    assert comparison["base"]["version"] == 1 and comparison["target"]["version"] == 2
    # Another owner cannot read the report or its PDF (PRD §27.3 step 5).
    assert other_client.get(f"/api/reports/{reports[1]['id']}/").status_code == 404
    assert other_client.get(f"/api/reports/{reports[1]['id']}/pdf/").status_code == 404
    assert other_client.get(f"/api/reports/compare/?base={reports[1]['id']}&target={reports[0]['id']}").status_code == 404
    assert client.get("/api/reports/compare/?base=not-a-uuid&target=x").status_code == 404


def test_saved_competitor_removal_keeps_report_references(client, analysed):
    competitors = data(client.get(f"/api/businesses/{analysed}/competitors/"))
    sunrise = next(c for c in competitors if c["name"] == "Sunrise Bakery")
    added = data(client.post(f"/api/businesses/{analysed}/competitors/", {"name": "Golden Oven", "location": "Benz Circle", "products": ["cakes"]}, format="json"))
    assert added["origin"] == "user_added" and "pricing" in added["unknown_fields"]
    assert client.delete(f"/api/competitors/{sunrise['id']}/").status_code == 200
    active = [c["name"] for c in data(client.get(f"/api/businesses/{analysed}/competitors/"))]
    assert "Sunrise Bakery" not in active and "Golden Oven" in active
    report = data(client.get(f"/api/businesses/{analysed}/reports/latest/"))
    assert any(c["name"] == "Sunrise Bakery" for c in report["sections"]["competitors"]["competitors"])
    restored = data(client.patch(f"/api/competitors/{sunrise['id']}/", {"restore": True}, format="json"))
    assert restored["is_active"] is True


def test_cash_flow_prd_scenario_via_api(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    client.put(f"/api/businesses/{business_id}/cash-book/", {"opening_balance": "500", "opening_date": "2026-12-01"}, format="json")
    sale = client.post(f"/api/businesses/{business_id}/financial-records/", {"kind": "sale", "amount": "2000", "occurred_on": "2026-12-10", "settled": True}, format="json")
    expense = client.post(f"/api/businesses/{business_id}/financial-records/", {"kind": "expense", "amount": "750", "occurred_on": "2026-12-10", "settled": True}, format="json")
    assert sale.status_code == 201 and expense.status_code == 201
    client.post(f"/api/businesses/{business_id}/financial-records/", {"kind": "expense", "amount": "300", "occurred_on": "2026-12-10", "settled": False}, format="json")
    client.post(f"/api/businesses/{business_id}/financial-records/", {"kind": "sale", "amount": "5000", "occurred_on": "2026-12-10", "nature": "estimate"}, format="json")
    flow = data(client.get(f"/api/businesses/{business_id}/cash-flow/"))
    assert flow["net_cash_movement"] == "1250.00" and flow["closing_cash"] == "1750.00"
    assert flow["excluded_unsettled_records"] == 1 and flow["excluded_estimate_records"] == 1
    mixed = client.post(f"/api/businesses/{business_id}/financial-records/", {"kind": "sale", "amount": "10", "currency": "USD", "occurred_on": "2026-12-10"}, format="json")
    assert mixed.status_code == 400 and "Mixed currencies" in mixed.json()["errors"][0]["message"]
    client.patch(f"/api/financial-records/{data(expense)['id']}/", {"amount": "800"}, format="json")
    assert data(client.get(f"/api/businesses/{business_id}/cash-flow/"))["closing_cash"] == "1700.00"
    perf = data(client.get(f"/api/businesses/{business_id}/performance/"))
    assert perf["months"][0]["actual_sales"] == "2000.00" and perf["months"][0]["estimate_record_sales"] == "5000.00"


def test_record_validation(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    zero = client.post(f"/api/businesses/{business_id}/financial-records/", {"kind": "sale", "amount": "0", "occurred_on": "2026-12-10"}, format="json")
    assert zero.status_code == 400
    bad_kind = client.post(f"/api/businesses/{business_id}/financial-records/", {"kind": "gift", "amount": "5", "occurred_on": "2026-12-10"}, format="json")
    assert bad_kind.status_code == 400


def test_calculator_endpoint(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    result = data(client.post(f"/api/businesses/{business_id}/calculate/", {"price": "40", "variable_cost": "20", "units": "50", "fixed_costs": "805", "unit_label": "loaf"}, format="json"))
    assert result["metrics"]["operating_profit"]["value"] == "195.00"
    assert result["metrics"]["break_even_units"]["value"] == "41"
    assert result["sensitivity"]
    negative = client.post(f"/api/businesses/{business_id}/calculate/", {"price": "-5", "variable_cost": "1"}, format="json")
    assert negative.status_code == 400


def test_cash_flow_for_a_new_business_has_zero_opening_cash(client, library):
    # Found by the browser test: the first cash-flow request for a new business returned HTTP 500.
    business_id = bakery_onboarded(client)["business"]["id"]
    flow = data(client.get(f"/api/businesses/{business_id}/cash-flow/"))
    assert flow["opening_cash"] == "0.00" and flow["closing_cash"] == "0.00"


def _pdf_text(client, report_id: str) -> str:
    import io

    from pypdf import PdfReader

    response = client.get(f"/api/reports/{report_id}/pdf/")
    assert response.status_code == 200
    content = b"".join(response.streaming_content) if hasattr(response, "streaming_content") else response.content
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)


def test_pdf_contents_currency_labels_evidence_warnings_assumptions_and_roadmap(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    for category, label, amount, product, unit in (
        ("price", "Selling price", "40", "Bread", "per loaf"),
        ("variable_cost", "Ingredients", "20", "Bread", "per loaf"),
        ("volume", "Loaves per month", "1500", "Bread", "units per month"),
        ("fixed_cost", "Rent & salaries", "25000", "", "per month"),
        ("startup_cost", "Oven & deposit", "170000", "", "one time"),
    ):
        add_assumption(client, business_id, category, label, amount, product=product, unit=unit)
    client.post(f"/api/businesses/{business_id}/competitors/", {"name": "Crumbs & Co", "location": "Vijayawada", "products": ["bread"]}, format="json")
    search_module.set_test_search_provider(FakeSearch(BAKERY_SEARCH))
    client.post(f"/api/businesses/{business_id}/analysis-runs/", {"goals": ["market", "competitors", "financials", "requirements", "roadmap"]}, format="json")
    report = data(client.get(f"/api/businesses/{business_id}/reports/latest/"))
    text = _pdf_text(client, report["id"])
    for expected in (
        "Sweet Crust Bakery — analysis report v1",
        "Currency: INR",
        "Rs. 2,00,000.00",  # budget, Indian grouping, one currency marker
        "B2C — sells to individual consumers",  # labels, not internal keys
        "Pre-launch — preparing to open",
        "Rs. 20.00",
        "Contribution per unit = Selling price",
        "1,500 units per month",
        "Rent & salaries",  # escaped text renders as typed
        "Crumbs & Co",
        "Mandatory — verified",
        "fssai.gov.in",
        "Roadmap (30/60/90 days)",
        "Warnings and limitations",
        "exceed the stated budget",
        "Assumptions",
        "Evidence",
        "accessed",
    ):
        assert expected in text, expected
    assert "INR INR" not in text and "phone_whatsapp" not in text
    assert "■" not in text and "₹" not in text  # no missing-glyph boxes
