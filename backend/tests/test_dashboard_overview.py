from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from apps.agents.models import AgentExecution, AnalysisRun, ExecutionStatus
from apps.businesses.models import ProfileVersion, Workspace
from apps.businesses.services import create_workspace
from apps.finance.models import FinancialRecord
from apps.tasks.models import BusinessTask, RoadmapVersion
from tests.conftest import data


@pytest.mark.django_db
def test_overview_separates_actuals_from_estimates_and_computes_periods(client, user):
    ws = create_workspace(user, name="Bean & Bloom", currency="INR", timezone_name="Asia/Kolkata")
    # Only an estimate exists initially: has_actual_records must stay False
    FinancialRecord.objects.create(
        workspace=ws,
        kind=FinancialRecord.Kind.SALE,
        nature=FinancialRecord.Nature.ESTIMATE,
        amount=Decimal("95000.00"),
        currency="INR",
        occurred_on=timezone.localdate(),
    )
    res = data(client.get(f"/api/businesses/{ws.id}/overview/"))
    fin = res["financial_overview"]
    assert fin["has_actual_records"] is False
    assert fin["has_projections"] is True
    assert fin["periods"]["monthly"]["summary"]["revenue"] is None

    # Add actual sale and expense
    today = timezone.now().astimezone(ZoneInfo("Asia/Kolkata")).date()
    FinancialRecord.objects.create(
        workspace=ws,
        kind=FinancialRecord.Kind.SALE,
        nature=FinancialRecord.Nature.ACTUAL,
        amount=Decimal("80000.00"),
        currency="INR",
        occurred_on=today,
    )
    FinancialRecord.objects.create(
        workspace=ws,
        kind=FinancialRecord.Kind.EXPENSE,
        nature=FinancialRecord.Nature.ACTUAL,
        amount=Decimal("50000.00"),
        currency="INR",
        occurred_on=today,
    )
    res2 = data(client.get(f"/api/businesses/{ws.id}/overview/"))
    fin2 = res2["financial_overview"]
    assert fin2["has_actual_records"] is True
    for period in ("monthly", "quarterly", "yearly"):
        summary = fin2["periods"][period]["summary"]
        assert Decimal(summary["revenue"]) == Decimal("80000.00")
        assert Decimal(summary["expenses"]) == Decimal("50000.00")
        assert Decimal(summary["net_profit"]) == Decimal("30000.00")


@pytest.mark.django_db
def test_overview_analysis_progress_and_task_prioritization(client, user):
    ws = create_workspace(user, name="Kakinada Roasters", currency="INR", timezone_name="Asia/Kolkata")
    ws.onboarding_status = Workspace.OnboardingStatus.CONFIRMED
    ws.save(update_fields=["onboarding_status"])
    pv = ProfileVersion.objects.create(
        workspace=ws,
        revision=1,
        data={"location": {"city": "Kakinada"}},
        facts={},
        completeness=1.0,
        confirmed_at=timezone.now(),
        confirmed_by=user,
    )
    run = AnalysisRun.objects.create(workspace=ws, profile_version=pv, goals=["market", "competitors", "financials"])
    for key in ("market_research", "competitor_intelligence", "financial_feasibility"):
        AgentExecution.objects.create(
            run=run,
            workspace=ws,
            agent_key=key,
            is_current=True,
            status=ExecutionStatus.COMPLETED,
        )

    today = timezone.now().astimezone(ZoneInfo("Asia/Kolkata")).date()
    roadmap = RoadmapVersion.objects.create(workspace=ws, version=1, status=RoadmapVersion.Status.APPROVED, start_date=today)
    t_dep = BusinessTask.objects.create(
        workspace=ws,
        roadmap_version=roadmap,
        title="Register FSSAI licence",
        priority=BusinessTask.Priority.HIGH,
        status=BusinessTask.Status.NOT_STARTED,
        due_date=today + timedelta(days=5),
    )
    t_blocked_by_dep = BusinessTask.objects.create(
        workspace=ws,
        roadmap_version=roadmap,
        title="Display FSSAI number on menu",
        priority=BusinessTask.Priority.CRITICAL,
        status=BusinessTask.Status.NOT_STARTED,
        due_date=today - timedelta(days=1),
    )
    t_blocked_by_dep.dependencies.add(t_dep)

    t_today = BusinessTask.objects.create(
        workspace=ws,
        roadmap_version=roadmap,
        title="Compare local café prices",
        priority=BusinessTask.Priority.MEDIUM,
        status=BusinessTask.Status.NOT_STARTED,
        due_date=today,
    )
    t_overdue = BusinessTask.objects.create(
        workspace=ws,
        roadmap_version=roadmap,
        title="Verify shop rent terms",
        priority=BusinessTask.Priority.MEDIUM,
        status=BusinessTask.Status.NOT_STARTED,
        due_date=today - timedelta(days=2),
    )

    res = data(client.get(f"/api/businesses/{ws.id}/overview/"))
    prog = res["analysis_progress"]
    assert prog["completed_count"] == 5
    assert prog["total_count"] == 6
    assert prog["percent"] == 83
    assert prog["all_complete"] is False
    assert prog["next_module"]["key"] == "compliance_review"

    tasks = res["upcoming_tasks"]["items"]
    titles = [t["title"] for t in tasks]
    # Dependency-blocked task must not be recommended; overdue comes before today, which comes before future high priority
    assert "Display FSSAI number on menu" not in titles
    assert titles == ["Verify shop rent terms", "Compare local café prices", "Register FSSAI licence"]
    assert tasks[0]["due_status"] == "overdue"
    assert tasks[1]["due_status"] == "today"


@pytest.mark.django_db
def test_overview_blocks_unauthorized_user(other_client, user):
    ws = create_workspace(user, name="Private Co")
    resp = other_client.get(f"/api/businesses/{ws.id}/overview/")
    assert resp.status_code in (403, 404)
