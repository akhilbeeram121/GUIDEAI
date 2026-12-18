"""FR-010: deterministic financial calculations (PRD §14, §27.3 steps 2–3)."""

from decimal import Decimal

import pytest

from apps.common.money import format_money
from apps.finance.calculations import (
    CashRecord,
    CurrencyMismatch,
    FinanceInputError,
    ProductLine,
    StartupInputs,
    UnitEconomicsInputs,
    break_even_revenue,
    break_even_units,
    cash_flow_summary,
    compute_portfolio,
    compute_scenarios,
    compute_sensitivity,
    compute_startup,
    compute_unit_economics,
    contribution_margin_ratio,
    gross_margin_percent,
    scenario_assumptions,
)

D = Decimal


def test_contribution_per_loaf_prd_example():
    result = compute_unit_economics(UnitEconomicsInputs(price=D("40"), variable_cost=D("20"), unit_label="loaf"))
    metrics = result.metrics
    assert metrics["contribution_per_unit"].value == D("20")
    assert metrics["contribution_margin_ratio"].value == D("0.5")
    assert "price" not in result.missing and "variable_cost" not in result.missing


def test_fifty_loaves_and_fixed_costs_prd_example():
    result = compute_unit_economics(UnitEconomicsInputs(price=D("40"), variable_cost=D("20"), units=D("50"), fixed_costs=D("805"), unit_label="loaf", period="day"))
    m = result.metrics
    assert m["revenue"].value == D("2000")
    assert m["total_contribution"].value == D("1000")
    assert m["operating_profit"].value == D("195")
    assert m["break_even_units"].value == D("41")  # 805 / 20 = 40.25 → rounded up
    assert m["break_even_revenue"].value == D("1610")
    assert m["gross_margin"].value == D("50")
    assert result.warnings == []
    assert any("Excludes tax" in note for note in result.notes)


def test_zero_contribution_has_no_finite_break_even():
    result = compute_unit_economics(UnitEconomicsInputs(price=D("40"), variable_cost=D("40"), units=D("50"), fixed_costs=D("805"), unit_label="loaf"))
    m = result.metrics
    assert m["contribution_per_unit"].value == D("0")
    assert m["break_even_units"].status == "unavailable"
    assert m["break_even_units"].value is None
    assert m["break_even_revenue"].status == "unavailable"
    assert any("no finite break-even" in w.lower() for w in result.warnings)


def test_negative_contribution_warns():
    result = compute_unit_economics(UnitEconomicsInputs(price=D("30"), variable_cost=D("35"), units=D("10"), fixed_costs=D("100")))
    assert result.metrics["contribution_per_unit"].value == D("-5")
    assert result.metrics["break_even_units"].status == "unavailable"
    assert "negative" in result.warnings[0]


def test_missing_cost_is_reported_not_guessed():
    result = compute_unit_economics(UnitEconomicsInputs(price=D("40"), variable_cost=None))
    assert "variable_cost" in result.missing
    assert result.metrics["contribution_per_unit"].status == "unavailable"
    assert result.metrics["contribution_per_unit"].value is None


def test_zero_revenue_gross_margin_unavailable():
    result = compute_unit_economics(UnitEconomicsInputs(price=D("40"), variable_cost=D("20"), units=D("0"), fixed_costs=D("100")))
    assert result.metrics["revenue"].value == D("0")
    assert result.metrics["gross_margin"].status == "unavailable"
    assert result.metrics["gross_margin"].value is None


def test_zero_price_ratio_unavailable_and_helpers():
    assert contribution_margin_ratio(D("0"), D("5")) is None
    assert gross_margin_percent(D("0"), D("0")) is None
    assert break_even_units(D("100"), D("0")) is None
    assert break_even_units(D("0"), D("10")) == D("0")
    assert break_even_revenue(D("100"), None) is None


def test_negative_inputs_rejected():
    with pytest.raises(FinanceInputError):
        compute_unit_economics(UnitEconomicsInputs(price=D("-1"), variable_cost=D("1")))
    with pytest.raises(FinanceInputError):
        compute_unit_economics(UnitEconomicsInputs(price=D("10"), variable_cost=D("1"), wastage_rate=D("1")))


def test_wastage_increases_effective_cost():
    result = compute_unit_economics(UnitEconomicsInputs(price=D("40"), variable_cost=D("19"), wastage_rate=D("0.05")))
    assert result.metrics["effective_variable_cost"].value == D("20")
    assert result.metrics["contribution_per_unit"].value == D("20")


def test_decimal_precision_and_display_rounding():
    result = compute_unit_economics(UnitEconomicsInputs(price=D("10"), variable_cost=D("3.335"), units=D("3")))
    exact = result.metrics["variable_costs_total"].value
    assert exact == D("10.005")  # no premature rounding
    assert result.metrics["variable_costs_total"].as_dict()["value"] == "10.01"  # rounded for display only


def test_scenarios_and_sensitivity_are_explicit():
    base = UnitEconomicsInputs(price=D("40"), variable_cost=D("20"), units=D("1000"), fixed_costs=D("15000"))
    rows = compute_scenarios(base, scenario_assumptions({"conservative": {"volume": 0.75, "price": 1, "variable_cost": 1.1, "fixed_cost": 1.05}, "moderate": {}, "optimistic": {"volume": 1.2}}))
    assert [r["key"] for r in rows] == ["conservative", "moderate", "optimistic"]
    assert rows[1]["metrics"]["operating_profit"]["exact_value"] == "5000"
    assert any("Units sold -25" in a for a in rows[0]["assumptions"])
    sens = compute_sensitivity(base, D("0.10"))
    price_up = next(r for r in sens if r["driver"] == "price" and r["change_percent"] == "10")
    assert price_up["delta_vs_base"] == "4000.00"


def test_startup_funding_gap_and_portfolio():
    startup = compute_startup(StartupInputs([("Oven", D("120000")), ("Deposit", D("50000"))], D("20000"), D("200000"), D("3")))
    assert startup["metrics"]["startup_total"]["exact_value"] == "170000"
    assert startup["metrics"]["funding_gap"]["exact_value"] == "30000"
    assert startup["warnings"]
    portfolio = compute_portfolio([ProductLine("Bread", D("40"), D("20"), D("1000")), ProductLine("Cake", D("500"), D("300"), D("50"))], D("25000"), D("170000"))
    assert portfolio["metrics"]["monthly_revenue"]["exact_value"] == "65000"
    assert portfolio["metrics"]["monthly_operating_profit"]["exact_value"] == "5000"


def test_cash_flow_prd_example_and_correction():
    day = __import__("datetime").date(2026, 12, 1)
    records = [CashRecord("sale", D("2000"), "INR", True, True, day), CashRecord("expense", D("750"), "INR", True, True, day)]
    summary = cash_flow_summary(D("500"), records, "INR")
    assert summary["net_cash_movement"] == "1250.00"
    assert summary["closing_cash"] == "1750.00"
    corrected = [records[0], CashRecord("expense", D("800"), "INR", True, True, day)]
    assert cash_flow_summary(D("500"), corrected, "INR")["closing_cash"] == "1700.00"


def test_cash_flow_excludes_unpaid_and_estimates_and_rejects_mixed_currency():
    day = __import__("datetime").date(2026, 12, 1)
    records = [
        CashRecord("sale", D("2000"), "INR", True, True, day),
        CashRecord("sale", D("999"), "INR", False, True, day),
        CashRecord("expense", D("300"), "INR", True, False, day),
    ]
    summary = cash_flow_summary(D("0"), records, "INR")
    assert summary["cash_received"] == "2000.00"
    assert summary["excluded_unsettled_records"] == 1
    assert summary["excluded_estimate_records"] == 1
    with pytest.raises(CurrencyMismatch):
        cash_flow_summary(D("0"), [CashRecord("sale", D("1"), "USD", True, True, day)], "INR")


def test_indian_money_formatting():
    assert format_money(D("200000"), "INR", places=0) == "₹2,00,000"
    assert format_money(D("180000.5"), "INR") == "₹1,80,000.50"
    assert format_money(D("1234567"), "USD", places=0) == "$1,234,567"
    assert format_money(None, "INR") == "Unavailable"


def test_unit_labels_and_quantities_read_naturally():
    # Found in the end-to-end report: "Break-even loafs" and "At 1500.0000 loafs per month".
    from apps.common.money import format_quantity, pluralize

    assert [pluralize(w) for w in ("loaf", "box", "pastry", "cake", "units", "kg")] == ["loaves", "boxes", "pastries", "cakes", "units", "kg"]
    assert format_quantity("1500.0000") == "1,500"
    assert format_quantity("120000") == "1,20,000"
    assert format_quantity("40.25") == "40.25"
    result = compute_unit_economics(UnitEconomicsInputs(price=D("40"), variable_cost=D("20"), units=D("1500"), fixed_costs=D("25000"), unit_label="loaf"))
    assert result.metrics["break_even_units"].label == "Break-even loaves"
