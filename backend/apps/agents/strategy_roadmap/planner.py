"""Deterministic prioritisation planner and plan validation (PRD §11.6, §16, FR-012, FR-017).

Every task is generated from a concrete input (requirement, calculation, finding,
competitor, gap, goal or recorded performance) and carries that reference.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from apps.businesses.profile_schema import FIELD_MAP
from apps.common.money import format_quantity, pluralize

GOAL_LABELS = dict(FIELD_MAP["goals"].options)
CHANNEL_LABELS = dict(FIELD_MAP["sales_channels"].options)
PHASES = ("days_1_30", "days_31_60", "days_61_90")


def phase_for(day: int) -> str:
    if day <= 30:
        return "days_1_30"
    if day <= 60:
        return "days_31_60"
    return "days_61_90"


@dataclass
class TaskSpec:
    spec_key: str
    title: str
    rationale: str
    priority: str
    priority_reason: str
    start: int
    end: int
    success_criteria: str
    refs: list[dict[str, str]]
    description: str = ""
    effort: str = ""
    depends_on: list[str] = field(default_factory=list)

    def as_task(self, temp_id: str, key_to_temp: dict[str, str]) -> dict[str, Any]:
        start = max(1, min(self.start, 90))
        end = max(start, min(self.end, 90))
        return {
            "temp_id": temp_id,
            "spec_key": self.spec_key,
            "title": self.title,
            "description": self.description,
            "rationale": self.rationale,
            "priority": self.priority,
            "priority_reason": self.priority_reason,
            "phase": phase_for(start),
            "due_start_day": start,
            "due_end_day": end,
            "effort": self.effort,
            "success_criteria": self.success_criteria,
            "dependencies": [key_to_temp[k] for k in self.depends_on if k in key_to_temp],
            "source_refs": self.refs,
        }


def _money(value: str | None, currency: str) -> str:
    from apps.common.money import format_money

    if value in (None, ""):
        return "an unknown amount"
    return format_money(Decimal(str(value)), currency, places=0)


class Planner:
    def __init__(self, *, profile: dict[str, Any], outputs: dict[str, dict[str, Any]], goals: list[str], currency: str,
                 current_tasks: list[dict[str, Any]] | None = None, roadmap_day: int | None = None,
                 performance: dict[str, Any] | None = None):
        self.profile = profile
        self.outputs = outputs
        self.goals = goals
        self.currency = currency
        self.current_tasks = current_tasks or []
        self.roadmap_day = roadmap_day
        self.performance = performance or {}
        self.specs: list[TaskSpec] = []
        self.allowed_refs: set[tuple[str, str]] = set()

    # --- reference helpers ----------------------------------------------------------------

    def ref(self, type_: str, id_: str, label: str) -> dict[str, str]:
        self.allowed_refs.add((type_, str(id_)))
        return {"type": type_, "id": str(id_), "label": label[:200]}

    def goal_ref(self, preferred: list[str]) -> dict[str, str]:
        profile_goals = self.profile.get("goals") or []
        for goal in preferred:
            if goal in profile_goals:
                return self.ref("goal", goal, f"Your goal: {GOAL_LABELS.get(goal, goal)}")
        if profile_goals:
            goal = profile_goals[0]
            return self.ref("goal", goal, f"Your goal: {GOAL_LABELS.get(goal, goal)}")
        goal = self.goals[0] if self.goals else "roadmap"
        return self.ref("goal", f"analysis:{goal}", f"Requested analysis: {goal}")

    def add(self, spec: TaskSpec) -> None:
        if any(s.spec_key == spec.spec_key for s in self.specs):
            return
        self.specs.append(spec)

    # --- generation -----------------------------------------------------------------------

    def build(self) -> dict[str, Any]:
        activity = (self.profile.get("classification", {}).get("activity") or {})
        detail = activity.get("detail") or activity.get("primary") or "business"
        products = self.profile.get("products") or []
        stage = self.profile.get("stage")
        channels = (self.profile.get("classification") or {}).get("sales_channels") or []
        product_text = ", ".join(products[:3]) if products else f"your {detail} products"
        existing = stage in {"new", "existing", "expanding"}
        declining = (self.profile.get("performance") or {}).get("sales_trend") == "declining"

        requirement_task_keys = self._requirements_tasks()
        costing_key = self._finance_tasks(product_text, detail)
        self._market_tasks(product_text, existing)
        self._competitor_tasks(detail)

        if existing and declining:
            self.add(TaskSpec(
                "diagnose:sales-breakdown", "Record sales by product for the last three months",
                "Sales are declining. Before changing prices, separate observed facts (what sold, wasted, earned) from possible explanations.",
                "critical", "Every later decision depends on this baseline.", 1, 7,
                "Monthly quantity produced, sold and wasted recorded for each product.",
                [self.ref("user_instruction", "profile:performance.sales_trend", "You reported declining sales")],
                effort="About 2–3 hours (estimate)",
            ))
            self.add(TaskSpec(
                "diagnose:experiment", "Run one two-week experiment on the weakest product",
                "A limited test shows whether a change works before committing. Use the template: hypothesis, test, measure, decision.",
                "high", "Tests the most likely explanation with low risk.", 15, 35,
                "Experiment result recorded with orders, contribution and wastage compared with the baseline; decision to continue, modify or stop.",
                [self.ref("user_instruction", "profile:performance.issue", "Problem you described")],
                effort="Two weeks of tracking (estimate)", depends_on=["diagnose:sales-breakdown"],
            ))

        if stage in {None, "idea", "pre_launch"}:
            finalize_deps = [k for k in (costing_key, "market:validate-demand") if k]
            self.add(TaskSpec(
                "launch:finalise-offer", f"Finalise the product list and prices for {product_text}",
                "Prices must cover variable costs with a positive contribution and reflect what customers will pay.",
                "high", "Launch depends on a priced, tested offer.", 36, 45,
                "Final product list with a price and contribution per unit for each item saved in Financials.",
                [self.goal_ref(["plan_launch", "estimate_costs"])], effort="Half a day (estimate)", depends_on=finalize_deps,
            ))
            self.add(TaskSpec(
                "launch:soft-opening", "Hold a soft launch for nearby customers",
                "A soft launch tests operations and demand before full marketing spend.",
                "high", "Converts preparation into first real sales.", 46, 60,
                "Soft launch held; first-week sales, wastage and feedback recorded.",
                [self.goal_ref(["plan_launch"])], effort="1–2 weeks (estimate)",
                depends_on=["launch:finalise-offer"] + requirement_task_keys,
            ))
            channel_names = ", ".join(CHANNEL_LABELS.get(c, c) for c in channels[:3]) or "the channels you plan to use"
            self.add(TaskSpec(
                "launch:marketing", f"Start marketing through {channel_names}",
                "Customers need to know about the business; use the channels in your profile first.",
                "medium", "Drives demand after the offer is ready.", 55, 75,
                "Marketing activity started on each planned channel and enquiries tracked weekly.",
                [self.ref("user_instruction", "profile:sales_channels", f"Planned channels: {channel_names}") if channels else self.goal_ref(["find_customers", "plan_launch"])],
                effort="2–4 hours per week (estimate)", depends_on=["launch:finalise-offer"],
            ))

        self.add(TaskSpec(
            "track:record-actuals", "Record daily sales and expenses in GuidAI",
            "Actual results show whether the plan is working and enable cash-flow tracking.",
            "high", "Required to compare actual performance with estimates.", 31 if not existing else 1, 90,
            "Sales and expenses recorded for at least 4 consecutive weeks.",
            [self.goal_ref(["increase_sales", "estimate_costs", "plan_launch"])], effort="10 minutes per day (estimate)",
        ))
        self.add(TaskSpec(
            "review:weekly", "Hold a weekly review of sales, costs and tasks",
            "A regular review keeps the plan current and highlights blocked or overdue tasks.",
            "medium", "Keeps execution on track.", 61, 90,
            "Four weekly reviews completed with notes and plan updates.",
            [self.goal_ref(self.profile.get("goals") or [])], effort="30 minutes per week (estimate)",
            depends_on=["track:record-actuals"],
        ))
        self._revision_adjustments()
        return self._finish(stage, existing)

    def _requirements_tasks(self) -> list[str]:
        keys = []
        output = self.outputs.get("business_requirements") or {}
        data = output.get("data") or {}
        for req in data.get("requirements", []):
            ref = self.ref("requirement", req.get("id") or req["key"], f"{req['name']} — {req['status_label']}")
            if req["status"] == "mandatory_verified":
                key = f"req:{req['key']}"
                tier = f" ({req['tier']})" if req.get("tier") else ""
                self.add(TaskSpec(
                    key, f"Apply for {req['name']}{tier}",
                    f"{req['reason']} Source: {req['source_title']} (verified {req['verified_at']}).",
                    "critical", "Mandatory before operating, based on your profile and an official source.", 1, 21,
                    "Application submitted on the official portal and the registration or licence number saved.",
                    [ref], description=f"{req.get('process', '')} Official portal: {req['official_url']}".strip(),
                    effort="1–3 days of paperwork (estimate)",
                ))
                keys.append(key)
            elif req["status"] in {"needs_confirmation", "conditional"}:
                key = f"req-check:{req['key']}"
                self.add(TaskSpec(
                    key, f"Confirm whether {req['name']} applies",
                    f"{req['reason']}",
                    "high" if req["status"] == "needs_confirmation" else "medium",
                    "Unclear requirements should be confirmed before launch.", 1, 25,
                    "Answer from the authority or a professional recorded in the task notes.",
                    [ref], description=f"Next step: {req['next_action']} Official source: {req['official_url']}",
                    effort="1–2 hours (estimate)",
                ))
                if req["status"] == "needs_confirmation":
                    keys.append(key)
        for scheme in data.get("schemes", []):
            ref = self.ref("requirement", scheme.get("id") or scheme["key"], f"{scheme['name']} — scheme")
            self.add(TaskSpec(
                f"scheme:{scheme['key']}", f"Review eligibility for {scheme['name']}",
                f"{scheme['reason']} Approval is never guaranteed.",
                "low", "Optional funding support; useful but not on the critical path.", 15, 45,
                "Eligibility checked on the official portal and a go/no-go decision recorded.",
                [ref], description=f"Official portal: {scheme['official_url']}", effort="2–3 hours (estimate)",
            ))
        if not data.get("requirements") and output.get("status") in {"failed", "needs_input"}:
            gap_ref = self.ref("gap", "business_requirements:unavailable", "Requirements check incomplete")
            self.add(TaskSpec(
                "req:complete-check", "Complete the requirements check",
                "Licences and registrations could not be checked because information is missing.",
                "high", "Operating without required registrations is a compliance risk.", 1, 14,
                "Requirements analysis rerun with location and activity confirmed.", [gap_ref], effort="15 minutes (estimate)",
            ))
        return keys

    def _finance_tasks(self, product_text: str, detail: str) -> str | None:
        output = self.outputs.get("financial_feasibility") or {}
        data = output.get("data") or {}
        costing_key = None
        products = data.get("products") or []
        missing = {m["field"].split(":")[0] for m in data.get("missing_questions", [])}
        if self.profile.get("classification", {}).get("activity", {}).get("primary") in {"food", "manufacturing", "retail", "wholesale"}:
            self.add(TaskSpec(
                "finance:supplier-quotes", "Get quotes from three suppliers for your main inputs",
                "Supplier prices set your variable cost per unit and protect margins.",
                "high", "Costing depends on real input prices.", 1, 14,
                "Three written quotes saved for the main ingredients or materials.",
                [self.goal_ref(["estimate_costs", "plan_launch"])], effort="2–4 hours (estimate)",
            ))
        if "price" in missing or "variable_cost" in missing or not products:
            costing_key = "finance:unit-costing"
            gap = self.ref("gap", "financial_feasibility:unit-costs", "Price or variable cost per unit missing")
            self.add(TaskSpec(
                costing_key, f"Calculate the cost per unit for {product_text}",
                "Contribution and break-even cannot be calculated until each product has a selling price and variable cost per unit.",
                "high", "Pricing and launch decisions depend on it.", 1, 14,
                "Selling price and variable cost per unit entered in Financials for each main product.",
                [gap], effort="Half a day (estimate)", depends_on=["finance:supplier-quotes"],
            ))
        if "fixed_costs" in missing:
            gap = self.ref("gap", "financial_feasibility:fixed-costs", "Monthly fixed costs missing")
            self.add(TaskSpec(
                "finance:fixed-costs", "List monthly fixed costs (rent, salaries, utilities)",
                "Break-even and operating profit need monthly fixed costs.",
                "high", "Needed to know the sales level that covers costs.", 1, 10,
                "All monthly fixed costs entered in Financials.", [gap], effort="1–2 hours (estimate)",
            ))
        for product in products:
            metrics = product.get("metrics", {})
            cpu = metrics.get("contribution_per_unit", {})
            unit = product.get("unit") or "unit"
            name = product.get("product")
            if cpu.get("status") == "ok" and Decimal(cpu["exact_value"]) <= 0:
                self.add(TaskSpec(
                    f"finance:fix-contribution:{name}", f"Fix pricing for {name}: contribution per {unit} is not positive",
                    f"Each {unit} currently earns {_money(cpu.get('exact_value'), self.currency)} after variable costs, so sales cannot cover fixed costs.",
                    "critical", "Selling more would increase losses.", 1, 7,
                    f"New price or cost recorded with a positive contribution per {unit}.",
                    [self.ref("calculation", f"contribution_per_unit:{name}", f"Contribution per {unit}: {_money(cpu.get('exact_value'), self.currency)}")],
                    effort="2–3 hours (estimate)",
                ))
            beu = metrics.get("break_even_units", {})
            if beu.get("status") == "ok" and beu.get("value") not in (None, "0"):
                self.add(TaskSpec(
                    f"finance:break-even-target:{name}", f"Set a sales target of at least {format_quantity(beu['value'])} {pluralize(unit)} per {product.get('period') or 'month'} for {name}",
                    "This is the break-even volume from your own price, cost and fixed-cost inputs.",
                    "high", "Selling below this level means fixed costs are not covered.", 31, 45,
                    f"Actual {pluralize(unit)} sold tracked against the break-even target for four weeks.",
                    [self.ref("calculation", f"break_even_units:{name}", f"Break-even: {format_quantity(beu['value'])} {pluralize(unit)}")],
                    effort="Ongoing tracking (estimate)", depends_on=["track:record-actuals"],
                ))
        startup = (data.get("startup") or {}).get("metrics", {})
        gap_metric = startup.get("funding_gap")
        if gap_metric and gap_metric.get("status") == "ok" and Decimal(gap_metric["exact_value"]) > 0:
            self.add(TaskSpec(
                "finance:funding-gap", f"Close the funding gap of {_money(gap_metric['exact_value'], self.currency)}",
                "Startup costs plus the suggested cash reserve exceed the budget in your profile.",
                "critical", "Running out of cash before sales stabilise is a major risk.", 1, 30,
                "Plan recorded: phased purchases, reduced costs or confirmed additional funding covering the gap.",
                [self.ref("calculation", "funding_gap", f"Funding gap {_money(gap_metric['exact_value'], self.currency)}")],
                effort="1–2 days (estimate)",
            ))
        return costing_key

    def _market_tasks(self, product_text: str, existing: bool) -> None:
        output = self.outputs.get("market_research") or {}
        data = output.get("data") or {}
        findings = data.get("findings") or []
        demand = next((f for f in findings if f.get("category") in {"demand_signal", "trend", "customer_need"}), None) or (findings[0] if findings else None)
        customers = ", ".join((self.profile.get("target_customers") or [])[:3]) or "your target customers"
        if demand:
            ref = self.ref("finding", demand.get("db_id") or demand["id"], demand["statement"][:180])
            self.add(TaskSpec(
                "market:validate-demand", f"Test demand: offer {product_text} to {customers} for two weeks",
                "Sources suggest demand exists, but your own customers' response is the real test.",
                "high", "Validates the market before larger spending.", 25 if not existing else 10, 40 if not existing else 28,
                "Orders and feedback recorded from at least 30 potential customers.",
                [ref], effort="Two weeks (estimate)",
            ))
        else:
            ref = self.ref("gap", "market_research:no-evidence", "No sourced market evidence available")
            self.add(TaskSpec(
                "market:validate-demand", f"Collect local demand evidence for {product_text}",
                "No sourced market findings were available, so demand must be checked directly with potential customers.",
                "high", "Avoids investing without evidence of demand.", 1, 21,
                "Notes from conversations with at least 20 potential customers saved in the task notes.",
                [ref], effort="3–5 hours (estimate)",
            ))

    def _competitor_tasks(self, detail: str) -> None:
        output = self.outputs.get("competitor_intelligence") or {}
        data = output.get("data") or {}
        competitors = data.get("competitors") or []
        if competitors:
            names = ", ".join(c["name"] for c in competitors[:3])
            refs = [self.ref("competitor", c.get("id") or c["name"], c["name"]) for c in competitors[:3]]
            self.add(TaskSpec(
                "competitors:visit", f"Visit or review {names}",
                "Seeing competitors' products, prices and service fills the unknown fields in the comparison.",
                "medium", "Informs pricing and positioning.", 8, 24,
                "Products, prices and channels recorded for three competitors in GuidAI.",
                refs, effort="Half a day (estimate)",
            ))
        elif output:
            ref = self.ref("gap", "competitor_intelligence:none", "No evidenced competitors found")
            self.add(TaskSpec(
                "competitors:identify", f"Identify three to five nearby {detail} competitors and add them",
                "No competitors could be evidenced from sources, so a manual scan is needed.",
                "medium", "Pricing and positioning need a reference point.", 8, 24,
                "At least three competitors added in GuidAI with location and products.",
                [ref], effort="2–3 hours (estimate)",
            ))

    def _revision_adjustments(self) -> None:
        if not self.current_tasks:
            return
        day = self.roadmap_day or 1
        for task in self.current_tasks:
            if task["status"] == "blocked":
                ref = self.ref("task", task["id"], f"Blocked: {task['title']}")
                self.add(TaskSpec(
                    f"unblock:{task['id']}", f"Unblock: {task['title']}",
                    f"This task is blocked: {task.get('blocked_reason') or 'no reason given'}.",
                    "high", "Blocked tasks hold up dependent work.", min(day, 85), min(day + 7, 90),
                    "Blocker resolved and the original task moved back to in progress.", [ref], effort="Varies (estimate)",
                ))
        perf = self.performance
        actual = perf.get("actual_monthly_sales")
        estimate = perf.get("estimated_monthly_revenue")
        if actual is not None and estimate not in (None, "0") and Decimal(str(actual)) < Decimal(str(estimate)):
            ref = self.ref("record", "actuals:monthly_sales", f"Actual sales {_money(actual, self.currency)} vs estimate {_money(estimate, self.currency)}")
            self.add(TaskSpec(
                "perf:below-estimate", "Investigate why sales are below the estimate",
                "Recorded sales are below the estimate in your financial assumptions.",
                "high", "The plan's assumptions may need to change.", min(day, 80), min(day + 14, 90),
                "Cause identified from product-level sales and one corrective experiment planned.", [ref], effort="2–3 hours (estimate)",
            ))

    def _finish(self, stage: str | None, existing: bool) -> dict[str, Any]:
        # Preserve completed tasks: they are reported but never re-planned.
        completed_keys = {t.get("spec_key") for t in self.current_tasks if t["status"] == "completed" and t.get("spec_key")}
        specs = [s for s in self.specs if s.spec_key not in completed_keys]
        # Overdue tasks move into the next window (revision mode).
        if self.current_tasks and self.roadmap_day:
            by_key = {t.get("spec_key"): t for t in self.current_tasks}
            for spec in specs:
                current = by_key.get(spec.spec_key)
                if current and current["status"] in {"not_started", "in_progress"} and current.get("due_end_day") and current["due_end_day"] < self.roadmap_day:
                    shift = self.roadmap_day - spec.start + 1
                    spec.start = min(90, spec.start + shift)
                    spec.end = min(90, max(spec.end + shift, spec.start + 6))
                    spec.rationale += " Rescheduled because the task was overdue."
        priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        specs.sort(key=lambda s: (s.start, priority_order[s.priority]))
        key_to_temp = {spec.spec_key: f"T{i + 1}" for i, spec in enumerate(specs)}
        tasks = [spec.as_task(key_to_temp[spec.spec_key], key_to_temp) for spec in specs]
        milestones = (
            [
                {"phase": "days_1_30", "title": "Diagnose: baseline sales, costs and requirements"},
                {"phase": "days_31_60", "title": "Experiment: test changes on the weakest products"},
                {"phase": "days_61_90", "title": "Review and scale what works"},
            ]
            if existing
            else [
                {"phase": "days_1_30", "title": "Set up: registrations, costing and demand evidence"},
                {"phase": "days_31_60", "title": "Prepare and soft-launch"},
                {"phase": "days_61_90", "title": "Launch, track results and review weekly"},
            ]
        )
        return {
            "tasks": tasks,
            "milestones": milestones,
            "review_cadence": "Weekly review every Monday; full plan review at day 30, 60 and 90.",
            "metrics": ["Units sold per day vs break-even", "Contribution per unit", "Wastage %", "Cash balance", "Customer enquiries per week"],
            "preserved_completed": sorted(k for k in completed_keys if k),
        }


def validate_plan(plan: dict[str, Any], allowed_refs: set[tuple[str, str]]) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate grounding, dependencies (DAG) and windows. Returns (valid tasks, errors)."""
    errors: list[str] = []
    tasks = plan.get("tasks", [])
    ids = {t["temp_id"] for t in tasks}
    valid = []
    for task in tasks:
        refs = [r for r in task.get("source_refs", []) if (r.get("type"), str(r.get("id"))) in allowed_refs]
        if not refs:
            errors.append(f"Task '{task['title']}' has no valid source reference and was removed.")
            continue
        if task["due_start_day"] > task["due_end_day"]:
            errors.append(f"Task '{task['title']}' had an invalid window and was corrected.")
            task["due_end_day"] = task["due_start_day"]
        if task.get("phase") != phase_for(task["due_start_day"]):
            task["phase"] = phase_for(task["due_start_day"])
        unknown_deps = [d for d in task.get("dependencies", []) if d not in ids]
        if unknown_deps:
            errors.append(f"Task '{task['title']}' referenced unknown dependencies {unknown_deps}; they were removed.")
            task["dependencies"] = [d for d in task["dependencies"] if d in ids]
        task["source_refs"] = refs
        valid.append(task)
    valid_ids = {t["temp_id"] for t in valid}
    for task in valid:
        task["dependencies"] = [d for d in task.get("dependencies", []) if d in valid_ids and d != task["temp_id"]]
    cycle = find_cycle({t["temp_id"]: t["dependencies"] for t in valid})
    if cycle:
        errors.append(f"Circular dependency detected among {cycle}; dependencies of those tasks were cleared.")
        for task in valid:
            if task["temp_id"] in cycle:
                task["dependencies"] = []
    return valid, errors


def find_cycle(graph: dict[str, list[str]]) -> list[str]:
    """Return nodes involved in a cycle (empty when the graph is a DAG). Kahn's algorithm."""
    indegree: dict[str, int] = defaultdict(int)
    for node, deps in graph.items():
        indegree.setdefault(node, 0)
        for dep in deps:
            indegree[node] += 1
            indegree.setdefault(dep, 0)
    dependents: dict[str, list[str]] = defaultdict(list)
    for node, deps in graph.items():
        for dep in deps:
            dependents[dep].append(node)
    queue = deque(n for n, d in indegree.items() if d == 0)
    seen = 0
    while queue:
        node = queue.popleft()
        seen += 1
        for nxt in dependents[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
    if seen == len(indegree):
        return []
    return sorted(n for n, d in indegree.items() if d > 0)
