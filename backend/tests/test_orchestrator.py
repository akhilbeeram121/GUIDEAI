"""FR-007–FR-013 and §12: routing, dependency order, partial results, retries, idempotency, budgets."""

import pytest

from apps.agents.models import AgentExecution, AnalysisRun
from apps.agents.providers import llm as llm_module
from apps.agents.providers import search as search_module
from apps.agents.providers.base import LLMOutputInvalid
from apps.evidence.models import Competitor, ResearchEvidence
from apps.reports.models import BusinessReport
from tests.conftest import add_assumption, bakery_onboarded, create_business, data, onboarding, say
from tests.fakes import BAKERY_SEARCH, FakeSearch, ScriptedLLM

ALL_GOALS = ["market", "competitors", "financials", "requirements", "roadmap"]


def start(client, business_id, goals, key=None, **extra):
    headers = {"HTTP_IDEMPOTENCY_KEY": key} if key else {}
    response = client.post(f"/api/businesses/{business_id}/analysis-runs/", {"goals": goals, **extra}, format="json", **headers)
    return response


def run_detail(client, run_id):
    return data(client.get(f"/api/analysis-runs/{run_id}/"))


def modules(run):
    return {m["agent_key"]: m for m in run["modules"]}


@pytest.fixture
def bakery(client, library):
    result = bakery_onboarded(client)
    business_id = result["business"]["id"]
    add_assumption(client, business_id, "price", "Selling price — Bread", "40")
    add_assumption(client, business_id, "variable_cost", "Ingredients — Bread", "20")
    add_assumption(client, business_id, "volume", "Loaves per month", "1500", unit="loaves per month")
    add_assumption(client, business_id, "fixed_cost", "Rent", "15000", product="", unit="per month")
    add_assumption(client, business_id, "fixed_cost", "Salaries", "12000", product="", unit="per month")
    add_assumption(client, business_id, "startup_cost", "Oven and equipment", "150000", product="", unit="one time")
    return business_id


def test_full_run_without_providers_is_honestly_partial(client, bakery):
    response = start(client, bakery, ALL_GOALS)
    assert response.status_code == 202
    run = run_detail(client, data(response)["id"])
    states = {k: v["status"] for k, v in modules(run).items()}
    assert states["business_understanding"] == "completed"
    assert states["market_research"] == "failed"
    assert modules(run)["market_research"]["error"]["code"] == "not_configured"
    assert states["competitor_intelligence"] == "failed"
    assert states["financial_feasibility"] in {"completed", "partial"}
    assert states["business_requirements"] == "completed"
    assert states["strategy_roadmap"] in {"completed", "partial"}
    assert run["status"] == "partial"
    # No research was fabricated.
    assert ResearchEvidence.objects.filter(workspace_id=bakery).count() == 0
    report = data(client.get(f"/api/businesses/{bakery}/reports/latest/"))
    assert report["status"] == "partial"
    assert any("Market Research is unavailable" in w for w in report["warnings"])
    finance = report["sections"]["financials"]["products"][0]["metrics"]
    assert finance["contribution_per_unit"]["exact_value"] == "20.0000"
    assert report["sections"]["roadmap"]["tasks"]


def test_routing_only_runs_requested_modules(client, bakery):
    run = run_detail(client, data(start(client, bakery, ["financials"]))["id"])
    assert set(modules(run)) == {"business_understanding", "financial_feasibility"}
    assert not AgentExecution.objects.filter(workspace_id=bakery, agent_key__in=["market_research", "competitor_intelligence", "business_requirements", "strategy_roadmap"]).exists()
    skipped = {s["module"] for s in run["routing"]["skipped"]}
    assert {"market_research", "business_requirements", "strategy_roadmap"} <= skipped


def test_sourced_research_with_fake_search(client, bakery):
    search_module.set_test_search_provider(FakeSearch(BAKERY_SEARCH))
    run = run_detail(client, data(start(client, bakery, ["market", "competitors"]))["id"])
    mods = modules(run)
    assert mods["market_research"]["status"] == "completed"
    market = mods["market_research"]["output"]["data"]
    assert market["findings"]
    evidence_ids = {str(e.id) for e in ResearchEvidence.objects.filter(workspace_id=bakery)}
    for finding in market["findings"]:
        assert finding["evidence_ids"] and set(finding["evidence_ids"]) <= evidence_ids
    competitors = mods["competitor_intelligence"]["output"]["data"]
    names = [c["name"] for c in competitors["competitors"]]
    assert "Sunrise Bakery" in names
    assert not any("Top 10" in n for n in names)  # directory pages are leads, not competitors
    sunrise = next(c for c in competitors["competitors"] if c["name"] == "Sunrise Bakery")
    assert sunrise["prices"][0]["price_text"].startswith("₹45")
    assert "positioning" in sunrise["unknown_fields"]
    assert competitors["directory_leads"]
    evidence = ResearchEvidence.objects.get(url="https://sunrise-bakery.example.com")
    assert evidence.accessed_at and evidence.source_type == "web_search"
    assert Competitor.objects.filter(workspace_id=bakery, name="Sunrise Bakery").exists()


def test_search_failure_preserves_finance_and_retry_restores(client, bakery):
    search_module.set_test_search_provider(FakeSearch(BAKERY_SEARCH, fail=True))
    run = run_detail(client, data(start(client, bakery, ALL_GOALS))["id"])
    mods = modules(run)
    assert mods["market_research"]["status"] == "failed"
    assert mods["financial_feasibility"]["status"] in {"completed", "partial"}
    finance_execution_id = mods["financial_feasibility"]["id"]
    assert run["status"] == "partial"
    first_report = data(client.get(f"/api/businesses/{bakery}/reports/latest/"))
    assert any("unavailable" in w for w in first_report["warnings"])

    search_module.set_test_search_provider(FakeSearch(BAKERY_SEARCH))
    response = client.post(f"/api/analysis-runs/{run['id']}/retry/", {"modules": ["market_research", "competitor_intelligence"]}, format="json")
    assert response.status_code == 202
    retried = run_detail(client, run["id"])
    mods = modules(retried)
    assert mods["market_research"]["status"] == "completed" and mods["market_research"]["attempt"] == 2
    assert mods["competitor_intelligence"]["attempt"] == 2
    assert mods["strategy_roadmap"]["attempt"] == 2  # dependant re-run
    assert mods["financial_feasibility"]["id"] == finance_execution_id  # successful work preserved
    assert mods["financial_feasibility"]["attempt"] == 1
    reports = data(client.get(f"/api/businesses/{bakery}/reports/"))
    assert [r["version"] for r in reports] == [2, 1]  # original report kept
    assert BusinessReport.objects.get(id=first_report["id"]).status == "partial"


def test_retry_validation(client, bakery):
    run = data(start(client, bakery, ["financials"]))
    bad = client.post(f"/api/analysis-runs/{run['id']}/retry/", {"modules": ["market_research"]}, format="json")
    assert bad.status_code == 400


def test_idempotency_key(client, bakery):
    first = start(client, bakery, ["financials"], key="abc-123")
    second = start(client, bakery, ["financials"], key="abc-123")
    assert first.status_code == 202 and second.status_code == 202
    assert data(first)["id"] == data(second)["id"]
    assert AnalysisRun.objects.filter(workspace_id=bakery).count() == 1
    conflict = start(client, bakery, ["requirements"], key="abc-123")
    assert conflict.status_code == 409


def test_goals_validation(client, bakery):
    assert start(client, bakery, []).status_code == 400
    assert start(client, bakery, ["astrology"]).status_code == 400


def test_run_requires_confirmed_profile(client):
    business = create_business(client)
    assert start(client, business["id"], ["financials"]).status_code == 400


def test_missing_jurisdiction_pauses_only_local_guidance(client, library):
    business = create_business(client, name="Craft Corner")
    conv = onboarding(client, business["id"])["conversation"]["id"]
    say(client, conv, "I make handmade candles from home and sell them on Instagram.")
    say(client, conv, "", action="unknown")  # location unknown
    client.post(f"/api/businesses/{business['id']}/profile/confirm/")
    run = run_detail(client, data(start(client, business["id"], ["requirements", "financials", "roadmap"]))["id"])
    mods = modules(run)
    assert mods["business_requirements"]["status"] == "needs_input"
    assert mods["business_requirements"]["missing_inputs"][0]["field"] == "location.state"
    assert mods["financial_feasibility"]["status"] == "needs_input"
    assert mods["strategy_roadmap"]["status"] in {"partial", "completed"}
    assert run["status"] == "partial"
    assert run["summary"]["questions"]


def test_call_budget_exhaustion_preserves_valid_sections(client, bakery, settings):
    cfg = dict(settings.GUIDAI)
    cfg["RUN"] = {**cfg["RUN"], "MAX_EXTERNAL_CALLS_PER_RUN": 2, "PARALLEL_MODULES": False}
    settings.GUIDAI = cfg
    search_module.set_test_search_provider(FakeSearch(BAKERY_SEARCH))
    run = run_detail(client, data(start(client, bakery, ["market", "competitors", "financials"]))["id"])
    mods = modules(run)
    assert mods["market_research"]["status"] == "partial"
    assert any(e["code"] == "budget_exhausted" for e in mods["market_research"]["output"]["data"]["errors"])
    assert mods["competitor_intelligence"]["status"] == "failed"
    assert mods["financial_feasibility"]["status"] in {"completed", "partial"}
    assert run["external_calls_used"] == 2


def test_llm_synthesis_citations_validated(client, bakery):
    search_module.set_test_search_provider(FakeSearch(BAKERY_SEARCH))

    def handler(schema_name, user, schema):
        import json

        payload = json.loads(user)
        if schema_name == "market_synthesis":
            first = payload["sources"][0]["id"]
            return {
                "findings": [
                    {"category": "demand_signal", "statement": "Demand for fresh bread is growing in Vijayawada.", "label": "fact", "evidence_ids": [first], "confidence": "medium"},
                    {"category": "opportunity", "statement": "Corporate breakfast boxes could sell well.", "label": "fact", "evidence_ids": ["E999"], "confidence": "high"},
                ],
                "segments": [],
                "gaps": [],
                "assumptions": [],
                "market_sizing": {"tam": "₹500 crore", "evidence_ids": ["E404"]},
            }
        raise LLMOutputInvalid(provider="scripted")

    llm_module.set_test_llm_provider(ScriptedLLM(handler=handler))
    run = run_detail(client, data(start(client, bakery, ["market"]))["id"])
    market = modules(run)["market_research"]["output"]["data"]
    labels = {f["statement"]: f["label"] for f in market["findings"]}
    assert labels["Demand for fresh bread is growing in Vijayawada."] == "fact"
    assert labels["Corporate breakfast boxes could sell well."] == "hypothesis"  # invalid citation downgraded
    assert market["market_sizing"] is None  # unsupported sizing omitted


def test_llm_invalid_output_fails_gracefully_with_fallback(client, bakery):
    search_module.set_test_search_provider(FakeSearch(BAKERY_SEARCH))
    llm_module.set_test_llm_provider(ScriptedLLM([LLMOutputInvalid(provider="scripted")] * 10))
    run = run_detail(client, data(start(client, bakery, ["market"]))["id"])
    market = modules(run)["market_research"]
    assert market["status"] == "partial"
    assert any("AI synthesis failed" in w for w in market["warnings"])
    assert market["output"]["data"]["synthesis"] == "source_excerpts"


def test_competitor_llm_cannot_invent(client, bakery):
    search_module.set_test_search_provider(FakeSearch(BAKERY_SEARCH))

    def handler(schema_name, user, schema):
        import json

        payload = json.loads(user)
        if schema_name != "competitor_extraction":
            raise LLMOutputInvalid(provider="scripted")
        sunrise = next(s["id"] for s in payload["sources"] if "Sunrise" in s["title"])
        return {
            "competitors": [
                {"name": "Sunrise Bakery", "evidence_ids": [sunrise], "prices": [{"item": "bread", "price_text": "₹45 per loaf", "evidence_id": sunrise}, {"item": "cake", "price_text": "₹999", "evidence_id": sunrise}]},
                {"name": "Imaginary Patisserie", "evidence_ids": [sunrise]},
            ],
            "potential_gaps": [{"statement": "No bakery offers delivery", "evidence_ids": []}],
            "limitations": [],
        }

    llm_module.set_test_llm_provider(ScriptedLLM(handler=handler))
    run = run_detail(client, data(start(client, bakery, ["competitors"]))["id"])
    comp = modules(run)["competitor_intelligence"]["output"]["data"]
    names = [c["name"] for c in comp["competitors"]]
    assert names == ["Sunrise Bakery"]
    assert [p["price_text"] for p in comp["competitors"][0]["prices"]] == ["₹45 per loaf"]
    assert comp["potential_gaps"][0]["label"] == "hypothesis"


def test_other_owner_gets_404(client, other_client, bakery):
    run = data(start(client, bakery, ["financials"]))
    assert other_client.get(f"/api/analysis-runs/{run['id']}/").status_code == 404
    assert other_client.post(f"/api/analysis-runs/{run['id']}/retry/", {"modules": ["financial_feasibility"]}, format="json").status_code == 404
    assert other_client.post(f"/api/businesses/{bakery}/analysis-runs/", {"goals": ["financials"]}, format="json").status_code == 404
