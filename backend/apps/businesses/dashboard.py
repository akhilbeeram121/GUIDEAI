"""Aggregated dashboard payload builder for the business overview."""

from __future__ import annotations

from collections import OrderedDict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.utils import timezone

from apps.agents.business_understanding.onboarding import progress as onboarding_progress
from apps.agents.models import AgentExecution, ExecutionStatus
from apps.businesses.models import Workspace
from apps.businesses.profile_schema import completeness, fact_value
from apps.businesses.services import latest_version
from apps.common.money import decimal_str
from apps.finance.models import FinancialRecord
from apps.finance.services import estimated_monthly
from apps.notifications.models import Notification
from apps.tasks.models import BusinessTask, RoadmapVersion
from apps.tasks.services import current_approved

ANALYSIS_MODULES = [
    ("business_profile", "Business profile", "profile", None),
    ("market_research", "Market research", "market", "market_research"),
    ("competitor_analysis", "Competitor analysis", "competitors", "competitor_intelligence"),
    ("financial_analysis", "Financial analysis", "financials", "financial_feasibility"),
    ("compliance_review", "Compliance review", "requirements", "business_requirements"),
    ("growth_strategy", "Growth strategy", "roadmap", "strategy_roadmap"),
]

_PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}

_PHASE_CATEGORY = {
    BusinessTask.Phase.DAYS_1_30: "Launch (Days 1–30)",
    BusinessTask.Phase.DAYS_31_60: "Growth (Days 31–60)",
    BusinessTask.Phase.DAYS_61_90: "Scale (Days 61–90)",
    BusinessTask.Phase.UNSCHEDULED: "Operations",
}


def _workspace_today(workspace: Workspace) -> date:
    try:
        tz = ZoneInfo(workspace.timezone or "Asia/Kolkata")
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("Asia/Kolkata")
    return timezone.now().astimezone(tz).date()


def workspace_location_label(workspace: Workspace) -> str:
    """Return a concise 'City, State' or 'City' string from profile facts if available."""
    facts = workspace.profile.facts if hasattr(workspace, "profile") else {}
    city = fact_value(facts, "location.city")
    state = fact_value(facts, "location.state")
    parts = [str(p).strip() for p in (city, state) if p and str(p).strip()]
    if parts:
        return ", ".join(parts)
    return ""


def _build_period_data(
    buckets: OrderedDict[str, dict[str, Decimal]],
    labels: dict[str, str],
    limit: int,
    has_actuals: bool,
) -> dict[str, Any]:
    keys = list(buckets.keys())[-limit:]
    series = []
    for key in keys:
        vals = buckets[key]
        rev = vals["actual_sales"]
        exp = vals["actual_expenses"]
        series.append(
            {
                "key": key,
                "label": labels.get(key, key),
                "revenue": float(rev),
                "expenses": float(exp),
                "net_profit": float(rev - exp),
                "projected_revenue": float(vals["estimate_sales"]) if vals["estimate_sales"] else None,
                "projected_expenses": float(vals["estimate_expenses"]) if vals["estimate_expenses"] else None,
            }
        )

    if has_actuals and keys:
        latest_key = keys[-1]
        latest = buckets[latest_key]
        rev = latest["actual_sales"]
        exp = latest["actual_expenses"]
        summary = {
            "period_key": latest_key,
            "period_label": labels.get(latest_key, latest_key),
            "revenue": decimal_str(rev),
            "expenses": decimal_str(exp),
            "net_profit": decimal_str(rev - exp),
        }
    else:
        summary = {
            "period_key": None,
            "period_label": None,
            "revenue": None,
            "expenses": None,
            "net_profit": None,
        }

    return {"summary": summary, "series": series}


def build_financial_overview(workspace: Workspace) -> dict[str, Any]:
    """Aggregate actual and projected financial records into monthly, quarterly, and yearly views."""
    records = list(FinancialRecord.objects.filter(workspace=workspace).order_by("occurred_on"))
    has_actual_records = any(r.nature == FinancialRecord.Nature.ACTUAL for r in records)
    has_estimate_records = any(r.nature == FinancialRecord.Nature.ESTIMATE for r in records)

    monthly_buckets: OrderedDict[str, dict[str, Decimal]] = OrderedDict()
    monthly_labels: dict[str, str] = {}
    quarterly_buckets: OrderedDict[str, dict[str, Decimal]] = OrderedDict()
    quarterly_labels: dict[str, str] = {}
    yearly_buckets: OrderedDict[str, dict[str, Decimal]] = OrderedDict()
    yearly_labels: dict[str, str] = {}

    def _empty_bucket() -> dict[str, Decimal]:
        return {
            "actual_sales": Decimal(0),
            "actual_expenses": Decimal(0),
            "estimate_sales": Decimal(0),
            "estimate_expenses": Decimal(0),
        }

    for rec in records:
        d = rec.occurred_on
        m_key = d.strftime("%Y-%m")
        m_label = d.strftime("%b %Y")
        q_num = (d.month - 1) // 3 + 1
        q_key = f"{d.year}-Q{q_num}"
        q_label = f"Q{q_num} {d.year}"
        y_key = str(d.year)
        y_label = y_key

        prefix = "actual" if rec.nature == FinancialRecord.Nature.ACTUAL else "estimate"
        suffix = "sales" if rec.kind == FinancialRecord.Kind.SALE else "expenses"
        field = f"{prefix}_{suffix}"

        for buckets, labels, key, label in (
            (monthly_buckets, monthly_labels, m_key, m_label),
            (quarterly_buckets, quarterly_labels, q_key, q_label),
            (yearly_buckets, yearly_labels, y_key, y_label),
        ):
            bucket = buckets.setdefault(key, _empty_bucket())
            bucket[field] += rec.amount
            labels[key] = label

    est = estimated_monthly(workspace)
    has_projections = bool(has_estimate_records or est["revenue"] is not None or est["costs"] is not None)

    return {
        "currency": workspace.currency,
        "has_actual_records": has_actual_records,
        "has_projections": has_projections,
        "projected_monthly": {
            "revenue": decimal_str(est["revenue"]) if est["revenue"] is not None else None,
            "expenses": decimal_str(est["costs"]) if est["costs"] is not None else None,
        },
        "periods": {
            "monthly": _build_period_data(monthly_buckets, monthly_labels, 6, has_actual_records),
            "quarterly": _build_period_data(quarterly_buckets, quarterly_labels, 4, has_actual_records),
            "yearly": _build_period_data(yearly_buckets, yearly_labels, 5, has_actual_records),
        },
    }


def build_analysis_progress(workspace: Workspace, confirmed_version) -> dict[str, Any]:
    """Compute real completion status across the 6 business analysis modules."""
    completed_agents = set(
        AgentExecution.objects.filter(
            workspace=workspace,
            is_current=True,
            status__in=[ExecutionStatus.COMPLETED, ExecutionStatus.PARTIAL],
            run__isnull=False,
        ).values_list("agent_key", flat=True)
    )
    approved_roadmap = current_approved(workspace)

    modules = []
    next_module = None
    for key, label, route, agent_key in ANALYSIS_MODULES:
        if key == "business_profile":
            done = bool(workspace.onboarding_status == Workspace.OnboardingStatus.CONFIRMED or confirmed_version is not None)
        elif key == "growth_strategy":
            done = bool((agent_key in completed_agents) or approved_roadmap is not None)
        else:
            done = agent_key in completed_agents

        item = {"key": key, "label": label, "route": route, "completed": done}
        modules.append(item)
        if not done and next_module is None:
            next_module = {"key": key, "label": label, "route": route}

    completed_count = sum(1 for m in modules if m["completed"])
    total_count = len(modules)
    percent = round((completed_count / total_count) * 100) if total_count else 0

    return {
        "completed_count": completed_count,
        "total_count": total_count,
        "percent": percent,
        "all_complete": completed_count == total_count,
        "next_module": next_module,
        "modules": modules,
    }


def _task_category(task: BusinessTask) -> str:
    spec = (task.spec_key or "").lower()
    if "compet" in spec:
        return "Competitor analysis"
    if "market" in spec:
        return "Market research"
    if "financ" in spec or "budget" in spec or "price" in spec:
        return "Financials"
    if "complian" in spec or "licen" in spec or "reg" in spec or "req" in spec:
        return "Compliance"
    if "growth" in spec or "market" in spec:
        return "Growth strategy"
    return _PHASE_CATEGORY.get(task.phase, "Operations")


def _due_status(due: date | None, today: date) -> tuple[str, str]:
    if due is None:
        return "unscheduled", "No due date"
    delta = (due - today).days
    if delta < 0:
        days = abs(delta)
        return "overdue", f"Overdue ({days}d)" if days > 1 else "Overdue (1d)"
    if delta == 0:
        return "today", "Today"
    if delta == 1:
        return "tomorrow", "Tomorrow"
    if delta <= 14:
        return "upcoming", f"In {delta} days"
    return "upcoming", due.strftime("%d %b")


def build_upcoming_tasks(workspace: Workspace, approved_roadmap: RoadmapVersion | None, total_tasks: int, completed_tasks: int) -> dict[str, Any]:
    """Return the top 3 actionable upcoming tasks sorted by overdue, today, high priority, and due date."""
    today = _workspace_today(workspace)
    has_roadmap = bool(approved_roadmap or RoadmapVersion.objects.filter(workspace=workspace).exists() or total_tasks > 0)

    open_tasks = list(
        BusinessTask.objects.filter(workspace=workspace)
        .exclude(status__in=[BusinessTask.Status.COMPLETED, BusinessTask.Status.CANCELLED, BusinessTask.Status.BLOCKED])
        .prefetch_related("dependencies")
    )

    actionable: list[tuple[tuple[int, int, date, int], dict[str, Any]]] = []
    for task in open_tasks:
        deps = list(task.dependencies.all())
        if any(d.status not in (BusinessTask.Status.COMPLETED, BusinessTask.Status.CANCELLED) for d in deps):
            continue

        effective_due = task.due_date
        if effective_due is None and approved_roadmap and approved_roadmap.start_date and task.due_end_day:
            effective_due = approved_roadmap.start_date + timedelta(days=task.due_end_day - 1)

        due_status, due_label = _due_status(effective_due, today)
        if due_status == "overdue":
            bucket = 0
        elif due_status == "today":
            bucket = 1
        elif task.priority in (BusinessTask.Priority.CRITICAL, BusinessTask.Priority.HIGH):
            bucket = 2
        else:
            bucket = 3

        sort_key = (
            bucket,
            _PRIORITY_ORDER.get(task.priority, 3),
            effective_due or date.max,
            task.order,
        )
        actionable.append(
            (
                sort_key,
                {
                    "id": str(task.id),
                    "title": task.title,
                    "description": task.description,
                    "category": _task_category(task),
                    "phase": task.phase,
                    "priority": task.priority,
                    "status": task.status,
                    "due_date": effective_due.isoformat() if effective_due else None,
                    "due_status": due_status,
                    "due_label": due_label,
                    "due_start_day": task.due_start_day,
                    "due_end_day": task.due_end_day,
                    "rationale": task.rationale,
                    "success_criteria": task.success_criteria,
                    "dependencies": [{"id": str(d.id), "title": d.title, "status": d.status} for d in deps],
                },
            )
        )

    actionable.sort(key=lambda item: item[0])
    top_tasks = [item[1] for item in actionable[:3]]

    return {
        "has_roadmap": has_roadmap,
        "all_tasks_complete": total_tasks > 0 and completed_tasks == total_tasks,
        "items": top_tasks,
    }


def build_dashboard_context(request, workspace: Workspace, confirmed_version, approved_roadmap, counts: dict[str, int]) -> dict[str, Any]:
    """Assemble the complete dashboard payload extensions for OverviewView."""
    profile = workspace.profile
    state = profile.onboarding_state or {}
    prog = onboarding_progress(profile.facts, state)
    notif_count = Notification.objects.filter(user=request.user, read_at__isnull=True).count()

    return {
        "user": {
            "id": str(request.user.id),
            "email": request.user.email,
            "full_name": request.user.full_name,
            "first_name": request.user.get_short_name(),
        },
        "onboarding": {
            "status": workspace.onboarding_status,
            "completed_fields": prog["completed"],
            "total_fields": prog["total"],
            "percent": prog["percent"],
            "completeness": completeness(profile.facts),
        },
        "financial_overview": build_financial_overview(workspace),
        "analysis_progress": build_analysis_progress(workspace, confirmed_version),
        "upcoming_tasks": build_upcoming_tasks(workspace, approved_roadmap, counts.get("total", 0), counts.get("completed", 0)),
        "notification_count": notif_count,
    }
