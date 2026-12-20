from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.agents.models import ExecutionStatus
from apps.agents.orchestrator import create_run
from apps.businesses.models import Workspace
from apps.businesses.services import latest_version
from apps.reports.models import BusinessViabilityAssessment
from apps.reports.viability import CATEGORY_WEIGHTS, classify_score, evaluate_run_viability
from tests.conftest import bakery_onboarded


def _mark_strong_run(run):
    outputs = {
        "business_understanding": {"status": "ok"},
        "market_research": {
            "findings": [{"text": "f1"}, {"text": "f2"}, {"text": "f3"}],
            "segments": ["families", "office_workers"],
            "sources": [{"title": "Local Demand", "url": "https://example.com/1"}, {"title": "Trend", "url": "https://example.com/2"}],
        },
        "competitor_intelligence": {
            "competitors": [{"name": "Shop A"}, {"name": "Shop B"}],
            "gaps": ["Custom pre-order cakes"],
            "sources": [{"title": "Map", "url": "https://example.com/3"}],
        },
        "financial_feasibility": {
            "summary": {"monthly_net_profit": 42000, "contribution_margin_pct": 45, "break_even_months": 8, "funding_gap": 0},
        },
        "business_requirements": {
            "requirements": [{"title": "FSSAI", "applicability": "recommended"}],
            "sources": [{"title": "FSSAI", "url": "https://example.com/4"}],
        },
        "strategy_roadmap": {"tasks": [{"title": "Register"}]},
    }
    for ex in run.executions.filter(is_current=True):
        ex.status = ExecutionStatus.COMPLETED
        ex.output = {"data": outputs.get(ex.agent_key, {}), "warnings": [], "assumptions": [], "missing_inputs": []}
        ex.warnings = []
        ex.save()
    run.status = ExecutionStatus.COMPLETED
    run.save(update_fields=["status"])


@pytest.mark.django_db
def test_weights_sum_to_100_percent_and_classification_boundaries():
    assert round(sum(CATEGORY_WEIGHTS.values()), 6) == 1.0
    assert classify_score(85) == "Strong Viability"
    assert classify_score(70) == "Promising"
    assert classify_score(55) == "Needs Improvement"
    assert classify_score(40) == "Weak Viability"
    assert classify_score(39) == "High Risk"
    assert classify_score(None) == "Insufficient Evidence"


@pytest.mark.django_db
def test_strong_business_produces_yes_decision_and_is_reproducible(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    ws = Workspace.objects.get(id=business_id)
    user = User.objects.get(id=ws.owner_id)
    pv = latest_version(ws)
    assert pv is not None

    run, _ = create_run(
        workspace=ws, user=user, profile_version=pv, goals=["market", "competitors", "financials", "requirements", "roadmap"], enqueue_job=False
    )
    _mark_strong_run(run)

    a1 = evaluate_run_viability(run)
    a2 = evaluate_run_viability(run)

    assert a1.id == a2.id
    assert BusinessViabilityAssessment.objects.filter(analysis=run).count() == 1
    assert a1.overall_score is not None and a1.overall_score >= 70
    assert a1.decision == BusinessViabilityAssessment.Decision.YES
    assert len(a1.decision_reasons) >= 5
    assert a1.overall_score == a2.overall_score

    res = client.get(f"/api/businesses/{business_id}/viability/latest/")
    assert res.status_code == 200
    assert res.json()["data"]["decision"] == "yes"


@pytest.mark.django_db
def test_missing_financials_withholds_score_and_returns_pending(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    ws = Workspace.objects.get(id=business_id)
    user = User.objects.get(id=ws.owner_id)
    pv = latest_version(ws)
    assert pv is not None

    run, _ = create_run(
        workspace=ws, user=user, profile_version=pv, goals=["market", "competitors", "financials", "requirements", "roadmap"], enqueue_job=False
    )
    _mark_strong_run(run)
    fin = run.executions.get(agent_key="financial_feasibility")
    fin.status = ExecutionStatus.NEEDS_INPUT
    fin.output = {}
    fin.missing_inputs = [{"field": "price", "question": "Unit price?", "why": "Needed"}]
    fin.save()

    assessment = evaluate_run_viability(run)
    assert assessment.overall_score is None
    assert assessment.evaluation_status == BusinessViabilityAssessment.EvaluationStatus.INCOMPLETE
    assert assessment.decision == BusinessViabilityAssessment.Decision.PENDING
    assert assessment.evidence_confidence == BusinessViabilityAssessment.Confidence.INSUFFICIENT


@pytest.mark.django_db
def test_critical_financial_blocker_produces_no_decision(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    ws = Workspace.objects.get(id=business_id)
    user = User.objects.get(id=ws.owner_id)
    pv = latest_version(ws)
    assert pv is not None

    run, _ = create_run(
        workspace=ws, user=user, profile_version=pv, goals=["market", "competitors", "financials", "requirements", "roadmap"], enqueue_job=False
    )
    _mark_strong_run(run)
    fin = run.executions.get(agent_key="financial_feasibility")
    fin.output = {"data": {"summary": {"monthly_net_profit": -15000, "contribution_margin_pct": 10, "break_even_months": 36, "funding_gap": 100000}}}
    fin.save()

    assessment = evaluate_run_viability(run)
    assert assessment.decision == BusinessViabilityAssessment.Decision.NO
    assert len(assessment.critical_blockers) >= 1


@pytest.mark.django_db
def test_unauthorized_user_cannot_access_viability_endpoints(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    other = User.objects.create_user(email="other@example.com", password="Password123!")
    other_client = APIClient()
    other_client.force_authenticate(user=other)

    assert other_client.get(f"/api/businesses/{business_id}/viability/latest/").status_code == 404
    assert other_client.get(f"/api/businesses/{business_id}/viability/history/").status_code == 404
