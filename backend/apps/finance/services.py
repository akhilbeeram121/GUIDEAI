"""Finance services: cash flow from records and actual-versus-estimate performance (FR-016)."""

from __future__ import annotations

from collections import OrderedDict
from datetime import date
from decimal import Decimal
from typing import Any

from django.db.models import Sum

from apps.common.money import decimal_str
from apps.finance.calculations import CashRecord, cash_flow_summary
from apps.finance.models import CashBook, FinancialAssumption, FinancialRecord, MonthlyBusinessPlan, ProgressRecord
from apps.finance.variance import calculate_plan_vs_actual, get_warning_threshold_pct


def cash_book(workspace) -> CashBook:
    book, _ = CashBook.objects.get_or_create(workspace=workspace)
    # A newly created row still holds the Python default (int 0) until it is reloaded.
    book.opening_balance = Decimal(str(book.opening_balance))
    return book


def _to_cash(record: FinancialRecord) -> CashRecord:
    return CashRecord(
        kind=record.kind,
        amount=record.amount,
        currency=record.currency,
        settled=record.settled,
        is_actual=record.nature == FinancialRecord.Nature.ACTUAL,
        occurred_on=record.occurred_on,
    )


def cash_flow(workspace, start: date | None = None, end: date | None = None) -> dict[str, Any]:
    book = cash_book(workspace)
    records = FinancialRecord.objects.filter(workspace=workspace)
    if book.opening_date:
        records = records.filter(occurred_on__gte=book.opening_date)
    opening = book.opening_balance
    if start:
        before = [_to_cash(r) for r in records.filter(occurred_on__lt=start)]
        prior = cash_flow_summary(opening, before, workspace.currency)
        opening = Decimal(prior["closing_cash"])
        records = records.filter(occurred_on__gte=start)
    if end:
        records = records.filter(occurred_on__lte=end)
    summary = cash_flow_summary(opening, [_to_cash(r) for r in records], workspace.currency)
    summary["period"] = {"start": start.isoformat() if start else (book.opening_date.isoformat() if book.opening_date else None), "end": end.isoformat() if end else None}
    summary["opening_balance_source"] = "cash book" if not start else "cash book plus earlier settled actual records"
    summary["rules"] = [
        "Only actual records count; estimates are excluded.",
        "Only received sales and paid expenses count; unpaid items are excluded.",
        "All records must use the business currency.",
    ]
    return summary


def estimated_monthly(workspace) -> dict[str, Decimal | None]:
    rows = list(FinancialAssumption.objects.filter(workspace=workspace))
    prices, volumes, variable = {}, {}, {}
    fixed = Decimal(0)
    has_fixed = False
    for row in rows:
        name = row.product or "Main product"
        if row.category == "price":
            prices[name] = row.amount
        elif row.category == "volume":
            volumes[name] = row.amount
        elif row.category == "variable_cost":
            variable[name] = variable.get(name, Decimal(0)) + row.amount
        elif row.category == "fixed_cost":
            fixed += row.amount
            has_fixed = True
    revenue = sum((prices[n] * volumes[n] for n in prices if n in volumes), Decimal(0))
    var_cost = sum((variable[n] * volumes[n] for n in variable if n in volumes), Decimal(0))
    return {
        "revenue": revenue if revenue else None,
        "costs": (var_cost + fixed) if (var_cost or has_fixed) else None,
    }


def performance(workspace, months: int = 12) -> dict[str, Any]:
    records = FinancialRecord.objects.filter(workspace=workspace)
    series: OrderedDict[str, dict[str, Decimal]] = OrderedDict()
    for record in records.order_by("occurred_on"):
        key = record.occurred_on.strftime("%Y-%m")
        bucket = series.setdefault(key, {"actual_sales": Decimal(0), "actual_expenses": Decimal(0), "estimate_sales": Decimal(0), "estimate_expenses": Decimal(0)})
        prefix = "actual" if record.nature == FinancialRecord.Nature.ACTUAL else "estimate"
        suffix = "sales" if record.kind == FinancialRecord.Kind.SALE else "expenses"
        bucket[f"{prefix}_{suffix}"] += record.amount
    estimate = estimated_monthly(workspace)
    rows = []
    for month, values in list(series.items())[-months:]:
        rows.append(
            {
                "month": month,
                "actual_sales": decimal_str(values["actual_sales"]),
                "actual_expenses": decimal_str(values["actual_expenses"]),
                "actual_net": decimal_str(values["actual_sales"] - values["actual_expenses"]),
                "estimate_record_sales": decimal_str(values["estimate_sales"]),
                "estimate_record_expenses": decimal_str(values["estimate_expenses"]),
                "planned_revenue": decimal_str(estimate["revenue"]) if estimate["revenue"] is not None else None,
                "planned_costs": decimal_str(estimate["costs"]) if estimate["costs"] is not None else None,
            }
        )
    totals = records.filter(nature="actual").values("kind").annotate(total=Sum("amount"))
    return {
        "currency": workspace.currency,
        "months": rows,
        "planned_monthly": {k: decimal_str(v) if v is not None else None for k, v in estimate.items()},
        "totals": {row["kind"]: decimal_str(row["total"]) for row in totals},
        "notes": [
            "Planned values come from your financial assumptions (price × expected volume, plus fixed and variable costs).",
            "Actual values come from recorded sales and expenses; estimate records are shown separately.",
        ],
    }


def _suggested_review_action(metric_key: str, direction: str) -> str:
    if metric_key in {"revenue", "sales_volume"} or direction == "higher_is_better":
        return "Review sales channels, pricing, and customer demand to close the shortfall."
    if metric_key == "expenses" or direction == "lower_is_better":
        return "Audit expense categories and vendor/overhead costs to address the overspend."
    if metric_key == "profit":
        return "Review both revenue performance and cost structure to restore margin."
    return "Review operational drivers for this metric and adjust your monthly plan."


def actual_values_by_month(workspace) -> dict[tuple[str, str], Decimal]:
    """Aggregate actuals from existing FinancialRecord and ProgressRecord tables by (YYYY-MM, metric_key)."""
    buckets: dict[tuple[str, str], Decimal] = {}
    has_sales_or_expense: set[str] = set()

    for record in FinancialRecord.objects.filter(workspace=workspace, nature=FinancialRecord.Nature.ACTUAL):
        m = record.occurred_on.strftime("%Y-%m")
        has_sales_or_expense.add(m)
        key = "revenue" if record.kind == FinancialRecord.Kind.SALE else "expenses"
        buckets[(m, key)] = buckets.get((m, key), Decimal(0)) + record.amount

    for m in has_sales_or_expense:
        rev = buckets.get((m, "revenue"), Decimal(0))
        exp = buckets.get((m, "expenses"), Decimal(0))
        buckets[(m, "profit")] = rev - exp

    for pr in ProgressRecord.objects.filter(workspace=workspace):
        m = pr.period_start.strftime("%Y-%m")
        buckets[(m, pr.metric)] = buckets.get((m, pr.metric), Decimal(0)) + pr.value

    return buckets


def plan_vs_actual_summary(
    workspace,
    *,
    month: str | None = None,
    metric_key: str | None = None,
) -> dict[str, Any]:
    """Compute plan-vs-actual comparisons and >15% flagged gaps for a workspace."""
    plans_qs = MonthlyBusinessPlan.objects.filter(workspace=workspace)
    if month:
        year, mon = map(int, month.split("-"))
        plans_qs = plans_qs.filter(month__year=year, month__month=mon)
    if metric_key:
        plans_qs = plans_qs.filter(metric_key=metric_key)

    actuals = actual_values_by_month(workspace)
    comparisons: list[dict[str, Any]] = []
    flags: list[dict[str, Any]] = []

    for plan in plans_qs.order_by("month", "metric_key"):
        m_str = plan.month.strftime("%Y-%m")
        actual_val = actuals.get((m_str, plan.metric_key))
        # If there are financial records in that month for revenue/expenses, default missing side to 0
        if actual_val is None and plan.metric_key in {"revenue", "expenses"}:
            other = "expenses" if plan.metric_key == "revenue" else "revenue"
            if (m_str, other) in actuals:
                actual_val = Decimal("0")

        result = calculate_plan_vs_actual(
            planned_value=plan.planned_value,
            actual_value=actual_val,
            direction=plan.direction,
            lower_target=plan.lower_target,
            upper_target=plan.upper_target,
        )
        row = {
            "id": str(plan.id),
            "month": m_str,
            "metric_key": plan.metric_key,
            "metric_label": plan.metric_label,
            "unit": plan.unit,
            "currency": plan.currency or workspace.currency,
            "source": plan.source,
            "notes": plan.notes,
            **result,
        }
        comparisons.append(row)
        if result["flagged"]:
            flags.append({
                "id": str(plan.id),
                "month": m_str,
                "metric_key": plan.metric_key,
                "metric_label": plan.metric_label,
                "currency": plan.currency or workspace.currency,
                "planned_value": result["planned_value"],
                "actual_value": result["actual_value"],
                "variance_value": result["variance_value"],
                "variance_percentage": result["variance_percentage"],
                "direction": plan.direction,
                "status": result["status"],
                "reason": result["explanation"],
                "suggested_action": _suggested_review_action(plan.metric_key, plan.direction),
            })

    return {
        "currency": workspace.currency,
        "threshold_percentage": str(get_warning_threshold_pct().quantize(Decimal("0.01"))),
        "comparisons": comparisons,
        "flags": flags,
        "flagged_count": len(flags),
    }
