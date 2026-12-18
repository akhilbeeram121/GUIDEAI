"""Finance services: cash flow from records and actual-versus-estimate performance (FR-016)."""

from __future__ import annotations

from collections import OrderedDict
from datetime import date
from decimal import Decimal
from typing import Any

from django.db.models import Sum

from apps.common.money import decimal_str
from apps.finance.calculations import CashRecord, cash_flow_summary
from apps.finance.models import CashBook, FinancialAssumption, FinancialRecord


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
