"""Agent 6 — Strategy & Roadmap Agent (PRD §11.6, §16, FR-012, FR-017).

The deterministic planner always produces a grounded plan. When an LLM is
configured it may propose the plan instead; that proposal is accepted only if it
passes grounding, dependency and window validation, otherwise the deterministic
plan is used and the reason is recorded.
"""

from __future__ import annotations

import json
from typing import Any

from apps.agents.base_agent import AgentContext, AgentResult, BaseAgent
from apps.agents.prompts import prompt_id, system_prompt
from apps.agents.providers.base import ProviderError
from apps.agents.schemas import RoadmapOutput
from apps.agents.strategy_roadmap.planner import Planner, validate_plan

INPUT_MODULES = ("market_research", "competitor_intelligence", "financial_feasibility", "business_requirements")


class StrategyRoadmapAgent(BaseAgent):
    key = "strategy_roadmap"
    label = "Strategy & Roadmap"
    schema_version = "business_roadmap.v1"
    prompt_version = prompt_id("strategy_roadmap.plan")
    depends_on = ("business_understanding",) + INPUT_MODULES
    required_inputs = ("validated profile", "at least one goal", "outputs of agents 2–5 when available")
    missing_data_behavior = "Uses whichever validated analyses exist; missing analyses become explicit 'collect evidence' tasks referencing the gap."

    def collect_outputs(self, ctx: AgentContext) -> tuple[dict[str, dict[str, Any]], list[str]]:
        outputs: dict[str, dict[str, Any]] = {}
        notes = []
        for module in INPUT_MODULES:
            result = ctx.upstream.get(module)
            if result is not None and result.useful:
                outputs[module] = {"status": result.status, "data": result.data}
            elif result is not None:
                outputs[module] = {"status": result.status, "data": result.data}
                notes.append(f"{module.replace('_', ' ').title()} is {result.status}; related tasks ask you to collect the missing evidence.")
            elif module in ctx.saved.get("latest_outputs", {}):
                saved = ctx.saved["latest_outputs"][module]
                outputs[module] = saved
                notes.append(f"Reused saved {module.replace('_', ' ')} output from the same profile version.")
        return outputs, notes

    def run(self, ctx: AgentContext) -> AgentResult:
        outputs, notes = self.collect_outputs(ctx)
        planner = Planner(
            profile=ctx.profile,
            outputs=outputs,
            goals=ctx.goals,
            currency=ctx.currency,
            current_tasks=ctx.saved.get("current_tasks"),
            roadmap_day=ctx.saved.get("roadmap_day"),
            performance=ctx.saved.get("performance"),
        )
        plan = planner.build()
        valid, errors = validate_plan(plan, planner.allowed_refs)
        plan["tasks"] = valid
        method = "rules"
        warnings = list(errors)
        provider: dict[str, Any] = {"llm": ctx.llm.status() if ctx.llm else None}
        if ctx.llm is not None and ctx.llm.is_available():
            try:
                llm_plan = self._plan_with_llm(ctx, outputs, planner)
                llm_valid, llm_errors = validate_plan(llm_plan, planner.allowed_refs)
                if len(llm_valid) >= max(5, len(valid) // 2):
                    plan = {**llm_plan, "tasks": llm_valid, "preserved_completed": plan.get("preserved_completed", [])}
                    method = "llm"
                    warnings.extend(llm_errors)
                else:
                    warnings.append("The AI plan did not pass grounding validation; the rule-based plan is shown.")
            except ProviderError as exc:
                warnings.append(f"AI planning unavailable ({exc.code}); the rule-based plan is shown.")
        plan["method"] = method
        plan["notes"] = notes
        plan["mode"] = ctx.mode
        plan["phases"] = [
            {"key": "days_1_30", "label": "Days 1–30", "tasks": [t["temp_id"] for t in plan["tasks"] if t["phase"] == "days_1_30"]},
            {"key": "days_31_60", "label": "Days 31–60", "tasks": [t["temp_id"] for t in plan["tasks"] if t["phase"] == "days_31_60"]},
            {"key": "days_61_90", "label": "Days 61–90", "tasks": [t["temp_id"] for t in plan["tasks"] if t["phase"] == "days_61_90"]},
        ]
        if not plan["tasks"]:
            return self.result("failed", data=plan, error={"code": "empty_plan", "message": "No grounded tasks could be produced."}, warnings=warnings, provider=provider)
        status = "completed" if all(outputs.get(m, {}).get("status") == "completed" for m in INPUT_MODULES if m in outputs) and outputs else "partial"
        if not outputs:
            warnings.append("No analysis outputs were available; the plan is based on your profile and goals only.")
        return self.result(status, data=plan, warnings=warnings, provider=provider)

    def _plan_with_llm(self, ctx: AgentContext, outputs: dict[str, dict[str, Any]], planner: Planner) -> dict[str, Any]:
        refs = [{"type": t, "id": i} for t, i in sorted(planner.allowed_refs)]
        context = {
            "profile": {k: ctx.profile.get(k) for k in ("classification", "products", "location", "stage", "goals", "target_customers", "budget")},
            "allowed_source_refs": refs,
            "analysis": {m: {"status": o.get("status"), "data": o.get("data")} for m, o in outputs.items()},
            "current_tasks": ctx.saved.get("current_tasks"),
            "output_schema": RoadmapOutput.model_json_schema(),
        }
        result = ctx.llm.complete_json(
            system=system_prompt("strategy_roadmap.plan"),
            user=json.dumps(context, ensure_ascii=False, default=str)[:60000],
            schema=RoadmapOutput,
            schema_name="roadmap_plan",
            ctx=ctx.call,
        )
        output: RoadmapOutput = result.data
        tasks = []
        for task in output.tasks:
            item = task.model_dump()
            item["spec_key"] = f"llm:{task.temp_id}:{task.title[:40].lower()}"
            item["source_refs"] = [r.model_dump() for r in task.source_refs]
            tasks.append(item)
        return {
            "tasks": tasks,
            "milestones": [m.model_dump() for m in output.milestones],
            "review_cadence": output.review_cadence,
            "metrics": output.metrics,
        }
