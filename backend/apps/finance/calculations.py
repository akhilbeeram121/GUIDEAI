"""Deterministic financial calculation engine (PRD §14, FR-010).

Rules:
* All arithmetic uses ``Decimal``. Values are rounded only when formatted for display.
* Invalid denominators never raise: the metric is returned as *unavailable* with a reason.
* The LLM never supplies numbers; it may only explain results produced here.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import ROUND_CEILING, Decimal
from typing import Any

from apps.common.money import decimal_str, pluralize

ZERO = Decimal("0")
HUNDRED = Decimal("100")

FORMULAS: dict[str, str] = {
    "revenue": "Revenue = Selling price × Units sold",
    "variable_costs_total": "Total variable costs = Variable cost per unit × Units sold",
    "contribution_per_unit": "Contribution per unit = Selling price − Variable cost per unit",
    "contribution_margin_ratio": "Contribution margin ratio = Contribution per unit ÷ Selling price",
    "total_contribution": "Total contribution = Contribution per unit × Units sold",
    "gross_profit": "Gross profit = Revenue − Cost of goods sold",
    "gross_margin": "Gross margin % = Gross profit ÷ Revenue × 100",
    "break_even_units": "Break-even units = Fixed costs ÷ Contribution per unit, rounded up to whole units",
    "break_even_revenue": "Break-even revenue = Fixed costs ÷ Contribution margin ratio",
    "operating_profit": "Operating profit estimate = Revenue − Variable costs − Fixed operating costs",
    "effective_variable_cost": "Effective variable cost per sold unit = Variable cost per unit ÷ (1 − Wastage rate)",
    "startup_total": "Total startup costs = Sum of one-time startup cost items",
    "working_capital_reserve": "Working-capital reserve = Monthly fixed costs × Reserve months (assumption)",
    "funding_gap": "Funding gap = Total startup costs + Working-capital reserve − Available budget",
    "weighted_cm_ratio": "Weighted contribution margin ratio = Total contribution ÷ Total revenue (at the stated sales mix)",
    "payback_months": "Payback estimate (months) = Total startup costs ÷ Monthly operating profit",
    "net_cash_movement": "Net cash movement = Cash received − Cash paid",
    "closing_cash": "Closing cash = Opening cash + Net cash movement",
}

OPERATING_PROFIT_EXCLUSIONS = "Excludes tax, interest, depreciation and owner drawings."


class FinanceInputError(ValueError):
    def __init__(self, field_name: str, message: str):
        super().__init__(f"{field_name}: {message}")
        self.field = field_name
        self.message = message


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    value: Decimal | None
    unit: str
    formula_key: str
    inputs: dict[str, str | None] = field(default_factory=dict)
    status: str = "ok"
    reason: str | None = None

    @property
    def formula(self) -> str:
        return FORMULAS.get(self.formula_key, "")

    def as_dict(self) -> dict[str, Any]:
        places = 4 if self.unit in {"ratio"} else 2
        if self.unit == "units":
            places = 0 if self.value is not None and self.value == self.value.to_integral() else 2
        return {
            "key": self.key,
            "label": self.label,
            "value": decimal_str(self.value, places) if self.value is not None else None,
            "exact_value": str(self.value) if self.value is not None else None,
            "unit": self.unit,
            "formula_key": self.formula_key,
            "formula": self.formula,
            "inputs": self.inputs,
            "status": self.status,
            "reason": self.reason,
        }


def _s(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _require_non_negative(name: str, value: Decimal | None) -> None:
    if value is not None and value < 0:
        raise FinanceInputError(name, "must not be negative")


# --- Core formulas (PRD §14.2) -------------------------------------------------------------


def revenue(price: Decimal, units: Decimal) -> Decimal:
    return price * units


def contribution_per_unit(price: Decimal, variable_cost: Decimal) -> Decimal:
    return price - variable_cost


def contribution_margin_ratio(price: Decimal, variable_cost: Decimal) -> Decimal | None:
    if price <= 0:
        return None
    return (price - variable_cost) / price


def gross_profit(revenue_value: Decimal, cogs: Decimal) -> Decimal:
    return revenue_value - cogs


def gross_margin_percent(revenue_value: Decimal, cogs: Decimal) -> Decimal | None:
    if revenue_value == 0:
        return None
    return (revenue_value - cogs) / revenue_value * HUNDRED


def break_even_units(fixed_costs: Decimal, contribution: Decimal) -> Decimal | None:
    if contribution <= 0:
        return None
    if fixed_costs <= 0:
        return ZERO
    return (fixed_costs / contribution).to_integral_value(rounding=ROUND_CEILING)


def break_even_revenue(fixed_costs: Decimal, cm_ratio: Decimal | None) -> Decimal | None:
    if cm_ratio is None or cm_ratio <= 0:
        return None
    return fixed_costs / cm_ratio


def operating_profit(revenue_value: Decimal, variable_costs: Decimal, fixed_costs: Decimal) -> Decimal:
    return revenue_value - variable_costs - fixed_costs


def effective_variable_cost(variable_cost: Decimal, wastage_rate: Decimal) -> Decimal:
    if wastage_rate < 0 or wastage_rate >= 1:
        raise FinanceInputError("wastage_rate", "must be at least 0 and below 1 (for example 0.05 for 5%)")
    return variable_cost / (Decimal(1) - wastage_rate)


# --- Unit economics -------------------------------------------------------------------------


@dataclass
class UnitEconomicsInputs:
    price: Decimal | None = None
    variable_cost: Decimal | None = None
    units: Decimal | None = None
    fixed_costs: Decimal | None = None
    wastage_rate: Decimal | None = None
    currency: str = "INR"
    unit_label: str = "unit"
    period: str | None = None

    def validate(self) -> None:
        for name in ("price", "variable_cost", "units", "fixed_costs"):
            _require_non_negative(name, getattr(self, name))
        if self.wastage_rate is not None and not (ZERO <= self.wastage_rate < 1):
            raise FinanceInputError("wastage_rate", "must be at least 0 and below 1 (for example 0.05 for 5%)")

    def snapshot(self) -> dict[str, str | None]:
        return {
            "price": _s(self.price),
            "variable_cost": _s(self.variable_cost),
            "units": _s(self.units),
            "fixed_costs": _s(self.fixed_costs),
            "wastage_rate": _s(self.wastage_rate),
            "currency": self.currency,
            "unit_label": self.unit_label,
            "period": self.period,
        }


@dataclass
class UnitEconomicsResult:
    metrics: dict[str, Metric]
    warnings: list[str]
    missing: list[str]
    notes: list[str]
    inputs: dict[str, str | None]

    def as_dict(self) -> dict[str, Any]:
        return {
            "metrics": {k: m.as_dict() for k, m in self.metrics.items()},
            "warnings": self.warnings,
            "missing": self.missing,
            "notes": self.notes,
            "inputs": self.inputs,
        }


def _unavailable(key: str, label: str, unit: str, formula_key: str, reason: str, inputs: dict[str, str | None]) -> Metric:
    return Metric(key, label, None, unit, formula_key, inputs, status="unavailable", reason=reason)


def compute_unit_economics(inputs: UnitEconomicsInputs) -> UnitEconomicsResult:
    inputs.validate()
    snap = inputs.snapshot()
    metrics: dict[str, Metric] = {}
    warnings: list[str] = []
    missing: list[str] = []
    notes: list[str] = []
    unit = inputs.unit_label or "unit"

    price = inputs.price
    vc = inputs.variable_cost
    if price is None:
        missing.append("price")
    if vc is None:
        missing.append("variable_cost")

    effective_vc = vc
    if vc is not None and inputs.wastage_rate:
        effective_vc = effective_variable_cost(vc, inputs.wastage_rate)
        metrics["effective_variable_cost"] = Metric(
            "effective_variable_cost",
            f"Effective variable cost per sold {unit}",
            effective_vc,
            "currency",
            "effective_variable_cost",
            {"variable_cost": _s(vc), "wastage_rate": _s(inputs.wastage_rate)},
        )
        notes.append("Wastage is applied by spreading the cost of unsold units over the units that are sold.")

    if price is not None and effective_vc is not None:
        cpu = contribution_per_unit(price, effective_vc)
        metrics["contribution_per_unit"] = Metric(
            "contribution_per_unit",
            f"Contribution per {unit}",
            cpu,
            "currency",
            "contribution_per_unit",
            {"price": _s(price), "variable_cost": _s(effective_vc)},
        )
        ratio = contribution_margin_ratio(price, effective_vc)
        if ratio is None:
            metrics["contribution_margin_ratio"] = _unavailable(
                "contribution_margin_ratio", "Contribution margin ratio", "ratio", "contribution_margin_ratio",
                "Selling price is zero, so the ratio is undefined.", {"price": _s(price)},
            )
        else:
            metrics["contribution_margin_ratio"] = Metric(
                "contribution_margin_ratio", "Contribution margin ratio", ratio, "ratio", "contribution_margin_ratio",
                {"contribution_per_unit": _s(cpu), "price": _s(price)},
            )
        if cpu <= 0:
            warnings.append(
                f"Contribution per {unit} is {'zero' if cpu == 0 else 'negative'}: each sale does not cover its variable cost. "
                "There is no finite break-even point while fixed costs are positive. Review price or variable cost."
            )
    else:
        reason = "Needs both selling price and variable cost per unit."
        metrics["contribution_per_unit"] = _unavailable("contribution_per_unit", f"Contribution per {unit}", "currency", "contribution_per_unit", reason, snap)
        metrics["contribution_margin_ratio"] = _unavailable("contribution_margin_ratio", "Contribution margin ratio", "ratio", "contribution_margin_ratio", reason, snap)

    cpu_metric = metrics.get("contribution_per_unit")
    cpu_value = cpu_metric.value if cpu_metric and cpu_metric.status == "ok" else None

    if inputs.units is not None and price is not None:
        rev = revenue(price, inputs.units)
        metrics["revenue"] = Metric("revenue", "Revenue", rev, "currency", "revenue", {"price": _s(price), "units": _s(inputs.units)})
        if effective_vc is not None:
            var_total = effective_vc * inputs.units
            metrics["variable_costs_total"] = Metric(
                "variable_costs_total", "Total variable costs", var_total, "currency", "variable_costs_total",
                {"variable_cost": _s(effective_vc), "units": _s(inputs.units)},
            )
            metrics["total_contribution"] = Metric(
                "total_contribution", "Total contribution (before fixed costs)", rev - var_total, "currency", "total_contribution",
                {"contribution_per_unit": _s(cpu_value), "units": _s(inputs.units)},
            )
            metrics["gross_profit"] = Metric(
                "gross_profit", "Gross profit", gross_profit(rev, var_total), "currency", "gross_profit",
                {"revenue": _s(rev), "cogs": _s(var_total)},
            )
            gm = gross_margin_percent(rev, var_total)
            if gm is None:
                metrics["gross_margin"] = _unavailable("gross_margin", "Gross margin", "percent", "gross_margin", "Revenue is zero, so gross margin is unavailable.", {"revenue": _s(rev)})
            else:
                metrics["gross_margin"] = Metric("gross_margin", "Gross margin", gm, "percent", "gross_margin", {"gross_profit": _s(rev - var_total), "revenue": _s(rev)})
            if inputs.fixed_costs is not None:
                op = operating_profit(rev, var_total, inputs.fixed_costs)
                metrics["operating_profit"] = Metric(
                    "operating_profit", "Operating profit estimate", op, "currency", "operating_profit",
                    {"revenue": _s(rev), "variable_costs": _s(var_total), "fixed_costs": _s(inputs.fixed_costs)},
                )
                notes.append(OPERATING_PROFIT_EXCLUSIONS)
            else:
                notes.append("Total contribution is not profit: fixed costs such as rent, salaries and utilities still need to be covered.")
    elif inputs.units is None:
        missing.append("units")

    if inputs.fixed_costs is not None:
        if cpu_value is not None:
            beu = break_even_units(inputs.fixed_costs, cpu_value)
            if beu is None:
                metrics["break_even_units"] = _unavailable(
                    "break_even_units", f"Break-even {pluralize(unit)}", "units", "break_even_units",
                    "Contribution per unit is not positive, so no finite break-even exists.",
                    {"fixed_costs": _s(inputs.fixed_costs), "contribution_per_unit": _s(cpu_value)},
                )
            else:
                metrics["break_even_units"] = Metric(
                    "break_even_units", f"Break-even {pluralize(unit)}", beu, "units", "break_even_units",
                    {"fixed_costs": _s(inputs.fixed_costs), "contribution_per_unit": _s(cpu_value)},
                )
            ratio_metric = metrics.get("contribution_margin_ratio")
            ratio_value = ratio_metric.value if ratio_metric and ratio_metric.status == "ok" else None
            ber = break_even_revenue(inputs.fixed_costs, ratio_value)
            if ber is None:
                metrics["break_even_revenue"] = _unavailable(
                    "break_even_revenue", "Break-even revenue", "currency", "break_even_revenue",
                    "Contribution margin ratio is not positive, so no finite break-even revenue exists.",
                    {"fixed_costs": _s(inputs.fixed_costs), "contribution_margin_ratio": _s(ratio_value)},
                )
            else:
                metrics["break_even_revenue"] = Metric(
                    "break_even_revenue", "Break-even revenue", ber, "currency", "break_even_revenue",
                    {"fixed_costs": _s(inputs.fixed_costs), "contribution_margin_ratio": _s(ratio_value)},
                )
    else:
        missing.append("fixed_costs")

    return UnitEconomicsResult(metrics=metrics, warnings=warnings, missing=missing, notes=list(dict.fromkeys(notes)), inputs=snap)


# --- Scenarios and sensitivity ---------------------------------------------------------------


@dataclass(frozen=True)
class ScenarioAssumption:
    key: str
    volume: Decimal
    price: Decimal
    variable_cost: Decimal
    fixed_cost: Decimal

    def describe(self) -> list[str]:
        def pct(multiplier: Decimal) -> str:
            change = (multiplier - 1) * 100
            if change == 0:
                return "unchanged"
            return f"{'+' if change > 0 else ''}{change.normalize():f}%"

        return [
            f"Units sold {pct(self.volume)}",
            f"Selling price {pct(self.price)}",
            f"Variable cost {pct(self.variable_cost)}",
            f"Fixed costs {pct(self.fixed_cost)}",
        ]


def scenario_assumptions(config: dict[str, dict[str, float]]) -> list[ScenarioAssumption]:
    result = []
    for key in ("conservative", "moderate", "optimistic"):
        values = config.get(key, {})
        result.append(
            ScenarioAssumption(
                key=key,
                volume=Decimal(str(values.get("volume", 1))),
                price=Decimal(str(values.get("price", 1))),
                variable_cost=Decimal(str(values.get("variable_cost", 1))),
                fixed_cost=Decimal(str(values.get("fixed_cost", 1))),
            )
        )
    return result


def compute_scenarios(base: UnitEconomicsInputs, assumptions: list[ScenarioAssumption]) -> list[dict[str, Any]]:
    if base.price is None or base.variable_cost is None or base.units is None or base.fixed_costs is None:
        return []
    rows = []
    for assumption in assumptions:
        scenario_inputs = UnitEconomicsInputs(
            price=base.price * assumption.price,
            variable_cost=base.variable_cost * assumption.variable_cost,
            units=base.units * assumption.volume,
            fixed_costs=base.fixed_costs * assumption.fixed_cost,
            wastage_rate=base.wastage_rate,
            currency=base.currency,
            unit_label=base.unit_label,
            period=base.period,
        )
        result = compute_unit_economics(scenario_inputs)
        rows.append(
            {
                "key": assumption.key,
                "assumptions": assumption.describe(),
                "inputs": scenario_inputs.snapshot(),
                "metrics": {
                    k: result.metrics[k].as_dict()
                    for k in ("revenue", "total_contribution", "operating_profit", "break_even_units")
                    if k in result.metrics
                },
                "warnings": result.warnings,
            }
        )
    return rows


def compute_sensitivity(base: UnitEconomicsInputs, step: Decimal) -> list[dict[str, Any]]:
    if base.price is None or base.variable_cost is None or base.units is None or base.fixed_costs is None:
        return []
    baseline = compute_unit_economics(base).metrics.get("operating_profit")
    if baseline is None or baseline.value is None:
        return []
    rows = []
    for driver in ("price", "units", "variable_cost", "fixed_costs"):
        for direction in (Decimal(-1), Decimal(1)):
            changed = UnitEconomicsInputs(**{**base.__dict__})
            setattr(changed, driver, getattr(base, driver) * (Decimal(1) + direction * step))
            profit = compute_unit_economics(changed).metrics.get("operating_profit")
            if profit is None or profit.value is None:
                continue
            rows.append(
                {
                    "driver": driver,
                    "change_percent": decimal_str(direction * step * 100, 0),
                    "operating_profit": decimal_str(profit.value),
                    "delta_vs_base": decimal_str(profit.value - baseline.value),
                }
            )
    return rows


def compute_sensitivity_range(
    base: UnitEconomicsInputs,
    max_pct: Decimal = Decimal("20"),
    step_pct: Decimal = Decimal("5"),
) -> dict[str, Any]:
    """Compute ±max_pct sensitivity curves, corner impacts, and a 5x5 price×volume matrix."""
    if base.price is None or base.variable_cost is None or base.units is None or base.fixed_costs is None:
        missing = [
            name
            for name in ("price", "variable_cost", "units", "fixed_costs")
            if getattr(base, name) is None
        ]
        return {"available": False, "missing": missing, "series": [], "corners": [], "matrix": None}

    base_res = compute_unit_economics(base)
    base_op = base_res.metrics.get("operating_profit")
    base_rev = base_res.metrics.get("revenue")
    base_cpu = base_res.metrics.get("contribution_per_unit")
    base_beu = base_res.metrics.get("break_even_units")
    if base_op is None or base_op.value is None or base_rev is None or base_rev.value is None:
        return {"available": False, "missing": [], "series": [], "corners": [], "matrix": None}

    def _run_case(price_pct: Decimal, volume_pct: Decimal) -> dict[str, Any]:
        changed = UnitEconomicsInputs(
            price=base.price * (Decimal(1) + price_pct / HUNDRED),
            variable_cost=base.variable_cost,
            units=base.units * (Decimal(1) + volume_pct / HUNDRED),
            fixed_costs=base.fixed_costs,
            wastage_rate=base.wastage_rate,
            currency=base.currency,
            unit_label=base.unit_label,
            period=base.period,
        )
        res = compute_unit_economics(changed)
        op = res.metrics.get("operating_profit")
        rev = res.metrics.get("revenue")
        beu = res.metrics.get("break_even_units")
        op_val = op.value if op and op.value is not None else ZERO
        rev_val = rev.value if rev and rev.value is not None else ZERO
        return {
            "price_change_percent": int(price_pct),
            "volume_change_percent": int(volume_pct),
            "price": decimal_str(changed.price),
            "units": decimal_str(changed.units, 2),
            "revenue": decimal_str(rev_val),
            "operating_profit": decimal_str(op_val),
            "delta_vs_base": decimal_str(op_val - base_op.value),
            "break_even_units": decimal_str(beu.value, 0) if beu and beu.status == "ok" and beu.value is not None else None,
        }

    # Build symmetric percentage steps from -max_pct to +max_pct
    pcts: list[Decimal] = []
    cur = -max_pct
    while cur <= max_pct:
        pcts.append(cur)
        cur += step_pct

    series = []
    for pct in pcts:
        p_case = _run_case(pct, ZERO)
        v_case = _run_case(ZERO, pct)
        series.append(
            {
                "change_percent": int(pct),
                "label": "Base" if pct == 0 else f"{'+' if pct > 0 else ''}{int(pct)}%",
                "price_value": p_case["price"],
                "price_revenue": p_case["revenue"],
                "price_operating_profit": p_case["operating_profit"],
                "price_delta": p_case["delta_vs_base"],
                "price_break_even_units": p_case["break_even_units"],
                "volume_value": v_case["units"],
                "volume_revenue": v_case["revenue"],
                "volume_operating_profit": v_case["operating_profit"],
                "volume_delta": v_case["delta_vs_base"],
                "volume_break_even_units": v_case["break_even_units"],
            }
        )

    half = max_pct / Decimal(2)
    grid_pcts = [-max_pct, -half, ZERO, half, max_pct]
    matrix_rows = []
    for p_pct in grid_pcts:
        cells = []
        for v_pct in grid_pcts:
            cell = _run_case(p_pct, v_pct)
            cell["is_base"] = p_pct == 0 and v_pct == 0
            cells.append(cell)
        matrix_rows.append({"price_change_percent": int(p_pct), "cells": cells})

    corners = [
        {"key": "price_down", "label": f"Price -{int(max_pct)}%", "driver": "price", **_run_case(-max_pct, ZERO)},
        {"key": "price_up", "label": f"Price +{int(max_pct)}%", "driver": "price", **_run_case(max_pct, ZERO)},
        {"key": "volume_down", "label": f"Volume -{int(max_pct)}%", "driver": "volume", **_run_case(ZERO, -max_pct)},
        {"key": "volume_up", "label": f"Volume +{int(max_pct)}%", "driver": "volume", **_run_case(ZERO, max_pct)},
        {"key": "both_down", "label": f"Both -{int(max_pct)}%", "driver": "both", **_run_case(-max_pct, -max_pct)},
        {"key": "both_up", "label": f"Both +{int(max_pct)}%", "driver": "both", **_run_case(max_pct, max_pct)},
    ]

    price_swing = abs(Decimal(corners[1]["delta_vs_base"]))
    volume_swing = abs(Decimal(corners[3]["delta_vs_base"]))
    if price_swing > volume_swing:
        takeaway = (
            f"Operating profit is more sensitive to price (±{int(max_pct)}% swings profit by "
            f"{decimal_str(price_swing)}) than to volume (±{int(max_pct)}% swings profit by "
            f"{decimal_str(volume_swing)}), because price changes flow 100% into contribution while extra units still carry variable cost."
        )
    elif volume_swing > price_swing:
        takeaway = (
            f"Operating profit is more sensitive to volume (±{int(max_pct)}% swings profit by "
            f"{decimal_str(volume_swing)}) than to price (±{int(max_pct)}% swings profit by "
            f"{decimal_str(price_swing)})."
        )
    else:
        takeaway = f"Price and volume have an equal impact on operating profit at ±{int(max_pct)}%."

    return {
        "available": True,
        "currency": base.currency,
        "unit_label": base.unit_label or "unit",
        "range_percent": int(max_pct),
        "step_percent": int(step_pct),
        "base": {
            "price": decimal_str(base.price),
            "variable_cost": decimal_str(base.variable_cost),
            "units": decimal_str(base.units, 2),
            "fixed_costs": decimal_str(base.fixed_costs),
            "wastage_percent": decimal_str((base.wastage_rate or ZERO) * HUNDRED, 2),
            "contribution_per_unit": decimal_str(base_cpu.value) if base_cpu and base_cpu.value is not None else None,
            "revenue": decimal_str(base_rev.value),
            "operating_profit": decimal_str(base_op.value),
            "break_even_units": decimal_str(base_beu.value, 0) if base_beu and base_beu.status == "ok" and base_beu.value is not None else None,
        },
        "series": series,
        "corners": corners,
        "matrix": {
            "volume_percents": [int(p) for p in grid_pcts],
            "price_percents": [int(p) for p in grid_pcts],
            "rows": matrix_rows,
        },
        "takeaway": takeaway,
        "formulas": {
            "operating_profit": FORMULAS["operating_profit"],
            "note": "Each driver is varied independently from -20% to +20% while holding the other inputs constant. The matrix varies both price and volume together.",
        },
    }


def compute_emi(
    principal: Decimal,
    annual_rate_percent: Decimal,
    tenure_months: int,
    moratorium_months: int = 0,
) -> dict[str, Any]:
    """Compute reducing-balance EMI and amortization schedule using Decimal arithmetic."""
    principal = Decimal(str(principal))
    annual_rate_percent = Decimal(str(annual_rate_percent))
    if principal <= 0:
        raise FinanceInputError("principal", "Loan amount must be greater than zero.")
    if annual_rate_percent < 0 or annual_rate_percent > Decimal("60"):
        raise FinanceInputError("annual_rate_percent", "Interest rate must be between 0% and 60% per annum.")
    if tenure_months < 1 or tenure_months > 360:
        raise FinanceInputError("tenure_months", "Tenure must be between 1 and 360 months.")
    if moratorium_months < 0 or moratorium_months > 36:
        raise FinanceInputError("moratorium_months", "Moratorium must be between 0 and 36 months.")

    monthly_rate = annual_rate_percent / (Decimal("12") * HUNDRED)
    if monthly_rate == 0:
        emi = principal / Decimal(tenure_months)
    else:
        # Use high-precision Decimal power for reducing-balance EMI: P * r * (1+r)^n / ((1+r)^n - 1)
        one_plus_r_n = (Decimal(1) + monthly_rate) ** tenure_months
        emi = principal * monthly_rate * one_plus_r_n / (one_plus_r_n - Decimal(1))

    two_dp = Decimal("0.01")
    principal = principal.quantize(two_dp)
    moratorium_monthly_interest = (principal * monthly_rate).quantize(two_dp) if moratorium_months > 0 else ZERO
    moratorium_total_interest = moratorium_monthly_interest * Decimal(moratorium_months)
    emi_display = emi.quantize(two_dp)

    balance = principal
    total_interest = moratorium_total_interest
    monthly_schedule: list[dict[str, Any]] = []
    yearly_buckets: dict[int, dict[str, Decimal]] = {}

    for m in range(1, moratorium_months + 1):
        year = (m - 1) // 12 + 1
        bucket = yearly_buckets.setdefault(year, {"opening": balance, "principal": ZERO, "interest": ZERO, "payment": ZERO, "closing": balance})
        bucket["interest"] += moratorium_monthly_interest
        bucket["payment"] += moratorium_monthly_interest
        bucket["closing"] = balance
        monthly_schedule.append(
            {
                "month": m,
                "phase": "moratorium",
                "opening_balance": decimal_str(balance),
                "payment": decimal_str(moratorium_monthly_interest),
                "principal": decimal_str(ZERO),
                "interest": decimal_str(moratorium_monthly_interest),
                "closing_balance": decimal_str(balance),
            }
        )

    for idx in range(1, tenure_months + 1):
        m = moratorium_months + idx
        interest = (balance * monthly_rate).quantize(two_dp)
        if idx == tenure_months:
            principal_paid = balance
            payment = principal_paid + interest
            closing = ZERO
        else:
            payment = emi_display
            principal_paid = payment - interest
            if principal_paid > balance:
                principal_paid = balance
                payment = principal_paid + interest
            closing = balance - principal_paid
        total_interest += interest
        year = (m - 1) // 12 + 1
        bucket = yearly_buckets.setdefault(year, {"opening": balance, "principal": ZERO, "interest": ZERO, "payment": ZERO, "closing": closing})
        bucket["principal"] += principal_paid
        bucket["interest"] += interest
        bucket["payment"] += payment
        bucket["closing"] = closing
        monthly_schedule.append(
            {
                "month": m,
                "phase": "repayment",
                "opening_balance": decimal_str(balance),
                "payment": decimal_str(payment),
                "principal": decimal_str(principal_paid),
                "interest": decimal_str(interest),
                "closing_balance": decimal_str(closing),
            }
        )
        balance = closing

    total_payment = principal + total_interest
    interest_share = (total_interest / total_payment * HUNDRED) if total_payment > 0 else ZERO
    yearly_schedule = [
        {
            "year": year,
            "opening_balance": decimal_str(vals["opening"]),
            "payment": decimal_str(vals["payment"]),
            "principal": decimal_str(vals["principal"]),
            "interest": decimal_str(vals["interest"]),
            "closing_balance": decimal_str(vals["closing"]),
        }
        for year, vals in sorted(yearly_buckets.items())
    ]

    return {
        "principal": decimal_str(principal),
        "annual_rate_percent": decimal_str(annual_rate_percent),
        "tenure_months": tenure_months,
        "moratorium_months": moratorium_months,
        "moratorium_monthly_interest": decimal_str(moratorium_monthly_interest),
        "monthly_emi": decimal_str(emi_display),
        "total_interest": decimal_str(total_interest),
        "total_payment": decimal_str(total_payment),
        "interest_share_percent": decimal_str(interest_share, 1),
        "yearly_schedule": yearly_schedule,
        "monthly_schedule": monthly_schedule,
        "formula": "EMI = P × r × (1 + r)^n ÷ ((1 + r)^n − 1), where r = annual rate ÷ 12 ÷ 100 and n = tenure in months. During an optional moratorium, interest-only monthly payment is P × r.",
    }


# --- Startup costs, funding and multi-product totals --------------------------------------


@dataclass
class StartupInputs:
    startup_items: list[tuple[str, Decimal]]
    monthly_fixed_costs: Decimal | None
    budget: Decimal | None
    reserve_months: Decimal


def compute_startup(inputs: StartupInputs) -> dict[str, Any]:
    metrics: dict[str, Metric] = {}
    warnings: list[str] = []
    for label, amount in inputs.startup_items:
        _require_non_negative(label, amount)
    total = sum((amount for _, amount in inputs.startup_items), ZERO)
    if inputs.startup_items:
        metrics["startup_total"] = Metric(
            "startup_total", "Total startup costs", total, "currency", "startup_total",
            {label: str(amount) for label, amount in inputs.startup_items},
        )
    reserve = None
    if inputs.monthly_fixed_costs is not None:
        reserve = inputs.monthly_fixed_costs * inputs.reserve_months
        metrics["working_capital_reserve"] = Metric(
            "working_capital_reserve", "Suggested working-capital reserve (assumption)", reserve, "currency", "working_capital_reserve",
            {"monthly_fixed_costs": str(inputs.monthly_fixed_costs), "reserve_months": str(inputs.reserve_months)},
        )
    if inputs.budget is not None and inputs.startup_items:
        gap = total + (reserve or ZERO) - inputs.budget
        metrics["funding_gap"] = Metric(
            "funding_gap", "Funding gap (positive means shortfall)", gap, "currency", "funding_gap",
            {"startup_total": str(total), "working_capital_reserve": _s(reserve), "budget": str(inputs.budget)},
        )
        if gap > 0:
            warnings.append("Startup costs plus the suggested cash reserve exceed the stated budget. Consider phasing purchases or additional funding.")
    return {"metrics": {k: m.as_dict() for k, m in metrics.items()}, "warnings": warnings}


@dataclass
class ProductLine:
    name: str
    price: Decimal
    variable_cost: Decimal
    monthly_units: Decimal


def compute_portfolio(lines: list[ProductLine], monthly_fixed_costs: Decimal | None, startup_total: Decimal | None) -> dict[str, Any]:
    if not lines:
        return {}
    total_revenue = sum((line.price * line.monthly_units for line in lines), ZERO)
    total_variable = sum((line.variable_cost * line.monthly_units for line in lines), ZERO)
    total_contribution = total_revenue - total_variable
    metrics: dict[str, Metric] = {
        "monthly_revenue": Metric("monthly_revenue", "Monthly revenue (stated mix)", total_revenue, "currency", "revenue", {"lines": str(len(lines))}),
        "monthly_contribution": Metric("monthly_contribution", "Monthly contribution", total_contribution, "currency", "total_contribution", {}),
    }
    warnings: list[str] = []
    ratio = (total_contribution / total_revenue) if total_revenue > 0 else None
    if ratio is not None:
        metrics["weighted_cm_ratio"] = Metric("weighted_cm_ratio", "Weighted contribution margin ratio", ratio, "ratio", "weighted_cm_ratio", {"contribution": str(total_contribution), "revenue": str(total_revenue)})
    if monthly_fixed_costs is not None:
        op = operating_profit(total_revenue, total_variable, monthly_fixed_costs)
        metrics["monthly_operating_profit"] = Metric(
            "monthly_operating_profit", "Monthly operating profit estimate", op, "currency", "operating_profit",
            {"revenue": str(total_revenue), "variable_costs": str(total_variable), "fixed_costs": str(monthly_fixed_costs)},
        )
        ber = break_even_revenue(monthly_fixed_costs, ratio)
        if ber is None:
            metrics["monthly_break_even_revenue"] = _unavailable("monthly_break_even_revenue", "Monthly break-even revenue", "currency", "break_even_revenue", "Weighted contribution is not positive.", {})
        else:
            metrics["monthly_break_even_revenue"] = Metric("monthly_break_even_revenue", "Monthly break-even revenue (stated mix)", ber, "currency", "break_even_revenue", {"fixed_costs": str(monthly_fixed_costs), "weighted_cm_ratio": _s(ratio)})
        if startup_total is not None:
            if op > 0:
                metrics["payback_months"] = Metric("payback_months", "Payback estimate (months)", startup_total / op, "months", "payback_months", {"startup_total": str(startup_total), "monthly_operating_profit": str(op)})
            else:
                metrics["payback_months"] = _unavailable("payback_months", "Payback estimate (months)", "months", "payback_months", "Monthly operating profit is not positive at the stated volumes.", {})
                warnings.append("At the stated volumes the business does not cover its monthly fixed costs.")
    return {"metrics": {k: m.as_dict() for k, m in metrics.items()}, "warnings": warnings, "notes": [OPERATING_PROFIT_EXCLUSIONS]}


# --- Cash flow from actual records (FR-016) -------------------------------------------------


class CurrencyMismatch(ValueError):
    pass


@dataclass(frozen=True)
class CashRecord:
    kind: str  # "sale" | "expense"
    amount: Decimal
    currency: str
    settled: bool  # received / paid
    is_actual: bool
    occurred_on: date


def cash_flow_summary(opening_balance: Decimal, records: Iterable[CashRecord], currency: str) -> dict[str, Any]:
    opening_balance = Decimal(str(opening_balance))
    received = ZERO
    paid = ZERO
    excluded_unsettled = 0
    excluded_estimates = 0
    for record in records:
        if record.currency != currency:
            raise CurrencyMismatch(f"Record currency {record.currency} does not match business currency {currency}.")
        if not record.is_actual:
            excluded_estimates += 1
            continue
        if not record.settled:
            excluded_unsettled += 1
            continue
        if record.kind == "sale":
            received += record.amount
        elif record.kind == "expense":
            paid += record.amount
    net = received - paid
    closing = opening_balance + net
    return {
        "currency": currency,
        "opening_cash": decimal_str(opening_balance),
        "cash_received": decimal_str(received),
        "cash_paid": decimal_str(paid),
        "net_cash_movement": decimal_str(net),
        "closing_cash": decimal_str(closing),
        "excluded_unsettled_records": excluded_unsettled,
        "excluded_estimate_records": excluded_estimates,
        "formulas": {"net_cash_movement": FORMULAS["net_cash_movement"], "closing_cash": FORMULAS["closing_cash"]},
    }


def as_plain_dict(obj: Any) -> Any:
    if hasattr(obj, "__dataclass_fields__"):
        return {k: as_plain_dict(v) for k, v in asdict(obj).items()}
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, (list, tuple)):
        return [as_plain_dict(v) for v in obj]
    if isinstance(obj, dict):
        return {k: as_plain_dict(v) for k, v in obj.items()}
    if isinstance(obj, float) and math.isnan(obj):  # pragma: no cover
        return None
    return obj
