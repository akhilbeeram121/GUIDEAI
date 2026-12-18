"""Agent 4 — Financial Feasibility Agent (PRD §11.4, §14, FR-010).

All numbers come from :mod:`apps.finance.calculations`. Explanations are
deterministic templates built from computed values; no LLM arithmetic is used.
"""

from __future__ import annotations

from collections import OrderedDict
from decimal import Decimal
from typing import Any

from django.conf import settings

from apps.agents.base_agent import AgentContext, AgentResult, BaseAgent, MissingInput
from apps.common.money import format_money, format_quantity, pluralize
from apps.finance.calculations import (
    FORMULAS,
    FinanceInputError,
    ProductLine,
    StartupInputs,
    UnitEconomicsInputs,
    compute_portfolio,
    compute_scenarios,
    compute_sensitivity,
    compute_startup,
    compute_unit_economics,
    scenario_assumptions,
)

PERIOD_LABEL = {"day": "day", "week": "week", "month": "month", None: "month"}


def _dec(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    return Decimal(str(value))



def _of(name: str, unit: str) -> str:
    """" of Bread" — omitted when the product is named after its unit ("loaf"), to avoid "loaves of loaf"."""
    if name.strip().lower() in {unit.strip().lower(), pluralize(unit).strip().lower()}:
        return ""
    return f" of {name}"

class FinancialFeasibilityAgent(BaseAgent):
    key = "financial_feasibility"
    label = "Financial Feasibility"
    schema_version = "financial_analysis.v1"
    prompt_version = "deterministic.v1"
    depends_on = ("business_understanding",)
    required_inputs = ("selling price per unit", "variable cost per unit", "expected volume", "monthly fixed costs", "startup costs (optional)")
    missing_data_behavior = "Missing price or variable cost → needs_input with the exact question. Missing volume/fixed costs → partial: unaffected metrics still shown."

    def run(self, ctx: AgentContext) -> AgentResult:
        currency = (ctx.profile.get("budget") or {}).get("currency") or ctx.currency
        adhoc = ctx.saved.get("adhoc_unit_economics")
        if adhoc:
            return self._run_adhoc(ctx, adhoc, currency)
        return self._run_assumptions(ctx, currency)

    # --- question-driven calculation (chat) -----------------------------------------------

    def _run_adhoc(self, ctx: AgentContext, adhoc: dict[str, Any], currency: str) -> AgentResult:
        unit = adhoc.get("unit_label") or "unit"
        inputs = UnitEconomicsInputs(
            price=_dec(adhoc.get("price")),
            variable_cost=_dec(adhoc.get("variable_cost")),
            units=_dec(adhoc.get("units")),
            fixed_costs=_dec(adhoc.get("fixed_costs")),
            currency=adhoc.get("currency") or currency,
            unit_label=unit,
            period=adhoc.get("period"),
        )
        try:
            result = compute_unit_economics(inputs)
        except FinanceInputError as exc:
            return self.result("failed", error={"code": "invalid_input", "message": f"Invalid {exc.field}: {exc.message}"})
        missing_inputs = []
        if inputs.price is None:
            missing_inputs.append(MissingInput("price", f"What is the selling price per {unit}?", "Contribution needs the selling price."))
        if inputs.variable_cost is None:
            missing_inputs.append(
                MissingInput("variable_cost", f"What is the variable cost per {unit} (ingredients, packaging, per-unit labour)?", "Contribution needs the variable cost per unit.")
            )
        product = {
            "product": unit,
            "unit": unit,
            "period": inputs.period,
            **result.as_dict(),
            "explanations": self._explain(result.as_dict(), inputs.currency, unit, inputs.period),
        }
        data = {
            "currency": inputs.currency,
            "mode": "question",
            "products": [product],
            "inputs_table": [
                {"label": k.replace("_", " ").capitalize(), "value": v, "source_type": "user_provided", "source_note": "Stated in conversation"}
                for k, v in inputs.snapshot().items()
                if v is not None and k not in {"currency", "unit_label", "period", "wastage_rate"}
            ],
            "missing_questions": [m.as_dict() for m in missing_inputs],
            "formulas": {k: FORMULAS[k] for k in result.as_dict()["metrics"] if k in FORMULAS},
        }
        if inputs.price is None or inputs.variable_cost is None:
            return self.result("needs_input", data=data, missing_inputs=missing_inputs, warnings=result.warnings)
        return self.result("completed", data=data, warnings=result.warnings, assumptions=["Values are taken from your message and are not saved as assumptions unless you save them."])

    # --- assumption-driven calculation (analysis run) -----------------------------------

    def _run_assumptions(self, ctx: AgentContext, currency: str) -> AgentResult:
        rows = ctx.saved.get("financial_assumptions", [])
        products: OrderedDict[str, dict[str, Any]] = OrderedDict()
        fixed: list[tuple[str, Decimal]] = []
        startup: list[tuple[str, Decimal]] = []
        for row in rows:
            amount = Decimal(str(row["amount"]))
            category = row["category"]
            name = row.get("product") or "Main product"
            if category in {"price", "variable_cost", "volume", "wastage"}:
                entry = products.setdefault(name, {"price": None, "variable_cost": None, "units": None, "wastage": None, "unit": row.get("unit") or "unit"})
                if category == "price":
                    entry["price"] = amount
                    entry["unit"] = (row.get("unit") or entry["unit"]).replace("per ", "")
                elif category == "variable_cost":
                    entry["variable_cost"] = (entry["variable_cost"] or Decimal(0)) + amount
                elif category == "volume":
                    entry["units"] = amount
                elif category == "wastage":
                    entry["wastage"] = amount / 100 if amount >= 1 else amount
            elif category == "fixed_cost":
                fixed.append((row["label"], amount))
            elif category in {"startup_cost", "working_capital"}:
                startup.append((row["label"], amount))

        profile_products = ctx.profile.get("products") or []
        missing_inputs: list[MissingInput] = []
        monthly_fixed = sum((a for _, a in fixed), Decimal(0)) if fixed else None
        product_outputs = []
        lines: list[ProductLine] = []
        warnings: list[str] = []
        notes: list[str] = []

        if not products:
            target = profile_products[0] if profile_products else "your main product"
            missing_inputs.append(MissingInput("price", f"What is the selling price per unit of {target}?", "Contribution and break-even need the selling price."))
            missing_inputs.append(
                MissingInput("variable_cost", f"What does one unit of {target} cost you to make or buy (ingredients, packaging, per-unit labour)?", "Contribution needs the variable cost per unit.")
            )
        single = len(products) == 1
        config = settings.GUIDAI["FINANCE"]
        for name, entry in products.items():
            unit = entry["unit"] or "unit"
            inputs = UnitEconomicsInputs(
                price=entry["price"],
                variable_cost=entry["variable_cost"],
                units=entry["units"],
                fixed_costs=monthly_fixed if single else None,
                wastage_rate=entry["wastage"],
                currency=currency,
                unit_label=unit,
                period="month",
            )
            try:
                result = compute_unit_economics(inputs)
            except FinanceInputError as exc:
                warnings.append(f"{name}: invalid {exc.field} — {exc.message}")
                continue
            if entry["price"] is None:
                missing_inputs.append(MissingInput(f"price:{name}", f"What is the selling price per {unit}{_of(name, unit)}?", "Needed for contribution."))
            if entry["variable_cost"] is None:
                missing_inputs.append(MissingInput(f"variable_cost:{name}", f"What is the variable cost per {unit}{_of(name, unit)}?", "Needed for contribution."))
            if entry["units"] is None:
                missing_inputs.append(
                    MissingInput(f"volume:{name}", f"How many {pluralize(unit)}{_of(name, unit)} do you expect to sell per month?", "Revenue and break-even comparisons need expected volume.", blocks="section")
                )
            output = {
                "product": name,
                "unit": unit,
                "period": "month",
                **result.as_dict(),
                "explanations": self._explain(result.as_dict(), currency, unit, "month"),
            }
            if single and inputs.price is not None and inputs.variable_cost is not None and inputs.units is not None and monthly_fixed is not None:
                output["scenarios"] = compute_scenarios(inputs, scenario_assumptions(config["scenarios"]))
                output["sensitivity"] = compute_sensitivity(inputs, Decimal(str(config["sensitivity"]["step"])))
            product_outputs.append(output)
            warnings.extend(f"{name}: {w}" for w in result.warnings)
            if entry["price"] is not None and entry["variable_cost"] is not None and entry["units"] is not None:
                lines.append(ProductLine(name, entry["price"], entry["variable_cost"] if not entry["wastage"] else entry["variable_cost"] / (1 - entry["wastage"]), entry["units"]))

        if monthly_fixed is None:
            missing_inputs.append(
                MissingInput("fixed_costs", "What are your monthly fixed costs — rent, salaries, utilities, subscriptions?", "Break-even and operating profit need fixed costs.", blocks="section")
            )
        budget = _dec((ctx.profile.get("budget") or {}).get("amount"))
        startup_total = sum((a for _, a in startup), Decimal(0)) if startup else None
        startup_output = compute_startup(
            StartupInputs(startup, monthly_fixed, budget, Decimal(str(config["working_capital"]["reserve_months"])))
        )
        warnings.extend(startup_output["warnings"])
        if not startup:
            missing_inputs.append(
                MissingInput("startup_costs", "What one-time startup costs do you expect (deposit, renovation, equipment, initial stock, launch marketing)?", "Needed to compare with your budget.", blocks="section")
            )
        portfolio = compute_portfolio(lines, monthly_fixed, startup_total) if len(lines) > 1 or (lines and not single) else {}
        if portfolio:
            warnings.extend(portfolio.get("warnings", []))

        data = {
            "currency": currency,
            "mode": "assumptions",
            "products": product_outputs,
            "portfolio": portfolio,
            "startup": startup_output,
            "fixed_costs_monthly": str(monthly_fixed) if monthly_fixed is not None else None,
            "fixed_cost_items": [{"label": label, "amount": str(amount)} for label, amount in fixed],
            "budget": str(budget) if budget is not None else None,
            "inputs_table": [
                {
                    "id": row.get("id"),
                    "category": row["category"],
                    "label": row["label"],
                    "product": row.get("product") or "",
                    "value": str(row["amount"]),
                    "unit": row.get("unit") or "",
                    "source_type": row.get("source_type", "user_provided"),
                    "source_note": row.get("source_note", ""),
                }
                for row in rows
            ],
            "missing_questions": [m.as_dict() for m in missing_inputs],
            "formulas": FORMULAS,
            "scenario_assumptions_source": "config/guidai_defaults.toml [finance.scenarios]",
            "notes": notes,
            "disclaimer": "These calculations depend on your inputs. They are estimates, not a guarantee of profit, cash flow or funding.",
        }
        computed_any = any(p["metrics"].get("contribution_per_unit", {}).get("status") == "ok" for p in product_outputs)
        if not computed_any:
            return self.result("needs_input", data=data, missing_inputs=missing_inputs, warnings=warnings)
        status = "partial" if missing_inputs else "completed"
        return self.result(status, data=data, missing_inputs=missing_inputs, warnings=list(dict.fromkeys(warnings)),
                           assumptions=["Scenario multipliers are editable defaults (config/guidai_defaults.toml)."])

    def _explain(self, result: dict[str, Any], currency: str, unit: str, period: str | None) -> list[str]:
        metrics = result["metrics"]
        lines = []
        cpu = metrics.get("contribution_per_unit", {})
        ratio = metrics.get("contribution_margin_ratio", {})
        inputs = result["inputs"]
        if cpu.get("status") == "ok":
            price = Decimal(inputs["price"])
            vc = Decimal(metrics.get("effective_variable_cost", {}).get("exact_value") or inputs["variable_cost"])
            cpu_value = Decimal(cpu["exact_value"])
            pct = f" ({(Decimal(ratio['exact_value']) * 100).quantize(Decimal('0.1'))}% contribution margin)" if ratio.get("status") == "ok" else ""
            lines.append(
                f"Each {unit} sells for {format_money(price, currency)} and has a variable cost of {format_money(vc, currency)}, "
                f"so it contributes {format_money(cpu_value, currency)}{pct} towards fixed costs. This is not profit."
            )
        if "revenue" in metrics and metrics["revenue"].get("status") == "ok":
            units = inputs.get("units")
            lines.append(
                f"At {format_quantity(units)} {pluralize(unit)} per {PERIOD_LABEL.get(period, 'period')}, revenue is {format_money(Decimal(metrics['revenue']['exact_value']), currency)}"
                + (
                    f" and total contribution is {format_money(Decimal(metrics['total_contribution']['exact_value']), currency)}."
                    if "total_contribution" in metrics
                    else "."
                )
            )
        op = metrics.get("operating_profit")
        if op and op.get("status") == "ok":
            value = Decimal(op["exact_value"])
            lines.append(
                f"After fixed costs of {format_money(Decimal(inputs['fixed_costs']), currency)}, the operating profit estimate is {format_money(value, currency)} "
                "(before tax, interest, depreciation and owner drawings)."
            )
        beu = metrics.get("break_even_units")
        if beu:
            if beu.get("status") == "ok":
                lines.append(f"Break-even: at least {format_quantity(beu['value'])} {pluralize(unit)} per {PERIOD_LABEL.get(period, 'period')} are needed to cover fixed costs.")
            else:
                lines.append(f"Break-even: {beu.get('reason')}")
        return lines
