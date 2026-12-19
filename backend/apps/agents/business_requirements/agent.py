"""Agent 5 — Business Requirements Agent (PRD §11.5, §15, FR-011).

Applicability is decided by deterministic rules over the reviewed library
(official sources with verification dates). An LLM, when configured, may only
explain retrieved passages; it can never change a label.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from apps.agents.base_agent import AgentContext, AgentResult, BaseAgent, MissingInput
from apps.agents.business_understanding.gazetteer import INDIAN_STATES
from apps.agents.prompts import prompt_id, system_prompt
from apps.agents.providers.base import ProviderError
from apps.agents.schemas import RequirementsExplanationOutput
from apps.requirements.retrieval import entry_matches_scope
from apps.requirements.rules import STATUS_LABELS, FactsView, detect_business_type, evaluate, get_requirements
from apps.requirements.services import search_passages

COVERED_STATES = {"Andhra Pradesh"}
DISCLAIMER = (
    "This checklist is general guidance based on reviewed official sources and the facts in your profile. "
    "It is not a legal determination and does not confirm compliance or approval. Confirm with the issuing "
    "authority or a qualified professional before acting."
)


class BusinessRequirementsAgent(BaseAgent):
    key = "business_requirements"
    label = "Business Requirements"
    schema_version = "business_requirements.v1"
    prompt_version = prompt_id("business_requirements.explain")
    depends_on = ("business_understanding",)
    required_inputs = ("activity", "country/state (jurisdiction)", "premises, team size and channels (refine labels)")
    missing_data_behavior = (
        "Missing activity → needs_input. Missing jurisdiction pauses local guidance only (needs_input for this module). "
        "Outside verified coverage → partial with explicit coverage gaps."
    )

    def check_inputs(self, ctx: AgentContext) -> list[MissingInput]:
        profile = ctx.profile
        missing = []
        if not (profile.get("classification", {}).get("activity") or {}).get("primary"):
            missing.append(MissingInput("activity.primary", "What does the business do?", "Requirements depend on the activity."))
        location = profile.get("location") or {}
        if not location.get("state") and not location.get("country"):
            missing.append(
                MissingInput("location.state", "Which country and state will the business operate in?", "Registrations and local rules depend on jurisdiction.")
            )
        return missing

    def run(self, ctx: AgentContext) -> AgentResult:
        missing = self.check_inputs(ctx)
        if missing:
            return self.result(
                "needs_input",
                missing_inputs=missing,
                data={"requirements": [], "schemes": [], "coverage": {"notes": ["Local guidance is paused until the jurisdiction is known."]}, "disclaimer": DISCLAIMER},
            )
        profile = ctx.profile
        location = dict(profile.get("location") or {})
        if not location.get("country") and location.get("state") in INDIAN_STATES:
            location["country"] = "India"
        country, state, city = location.get("country"), location.get("state"), location.get("city")
        view_profile = {**profile, "location": location}
        view = FactsView.from_profile(view_profile, ctx.saved.get("requirements_context", {}))
        entries = ctx.saved.get("library_entries", [])
        coverage_notes: list[str] = []
        warnings: list[str] = []

        if country and country != "India":
            return self.result(
                "partial",
                data={
                    "jurisdiction": {"country": country, "state": state, "city": city},
                    "requirements": [],
                    "schemes": [],
                    "coverage": {
                        "covered": False,
                        "notes": [f"Requirements for {country} are outside GuidAI's verified coverage (India). Confirm with local authorities or a professional."],
                    },
                    "disclaimer": DISCLAIMER,
                },
                warnings=["Jurisdiction outside verified coverage."],
            )
        if state and state not in COVERED_STATES:
            coverage_notes.append(f"State and local requirements for {state} are outside GuidAI's verified coverage. Only India-wide items are shown; confirm state and municipal rules locally.")
        if not state:
            coverage_notes.append("State is unknown, so state and municipal requirements are not shown.")
        if view.activity != "food":
            coverage_notes.append("Sector-specific licences were verified for food businesses only; other sector licences may apply and need local confirmation.")
        coverage_notes.append("Fire safety, building, pollution-control and signage approvals were not verified; ask the local authority whether they apply to your premises.")

        stale_days_entries = []
        requirements: list[dict[str, Any]] = []
        schemes: list[dict[str, Any]] = []
        for entry in entries:
            if not entry_matches_scope(entry, activity=view.activity, state=state, country=country or "India"):
                continue
            if entry.get("state") and not state:
                continue
            evaluation = evaluate(entry["evaluator"], view, entry.get("rule_params") or {})
            if evaluation is None:
                continue
            status = evaluation.status
            entry_warnings = list(entry.get("warnings") or [])
            if entry.get("is_stale"):
                stale_days_entries.append(entry["key"])
                entry_warnings.insert(0, f"Source last verified on {entry['reviewed_at']} (over the review interval). Re-verify before relying on it.")
                if status == "mandatory_verified":
                    status = "needs_confirmation"
            jurisdiction = {"central": "India", "state": entry.get("state") or state or "State", "local": f"{city + ', ' if city else ''}{entry.get('state') or state}"}[entry["level"]]
            record = {
                "id": None,
                "key": entry["key"],
                "library_entry_id": entry["id"],
                "name": entry["name"],
                "kind": entry["kind"],
                "level": entry["level"],
                "jurisdiction": jurisdiction,
                "status": status,
                "status_label": STATUS_LABELS[status],
                "reason": evaluation.reason,
                "tier": evaluation.tier,
                "conditions": list(entry.get("conditions") or []) + evaluation.extra_conditions,
                "documents": entry.get("documents") or [],
                "process": entry.get("process") or "",
                "official_url": entry["official_url"],
                "source_title": entry["source_title"],
                "source_url": entry["source_url"],
                "source_publisher": entry["source_publisher"],
                "verified_at": entry["reviewed_at"],
                "review_due_on": entry["review_due_on"],
                "is_stale": bool(entry.get("is_stale")),
                "fees_time": entry.get("fees_time") or "",
                "warnings": entry_warnings,
                "missing_facts": evaluation.missing_facts,
                "next_action": evaluation.next_action,
                "summary": entry["summary"],
                "explanation": None,
                "passage_ids": [],
            }
            (schemes if entry["kind"] == "scheme" else requirements).append(record)

        if stale_days_entries:
            warnings.append(f"{len(stale_days_entries)} library record(s) are past their review date and were downgraded to 'Needs confirmation' where needed.")

        provider = {"llm": ctx.llm.status() if ctx.llm else None, "retrieval": "bm25"}
        if ctx.llm is not None and ctx.llm.is_available() and (requirements or schemes):
            try:
                self._explain(ctx, entries, requirements + schemes, view, state, country or "India")
                provider["explanation"] = "llm"
            except ProviderError as exc:
                warnings.append(f"AI explanations unavailable ({exc.code}); showing the reviewed library text.")
        status = "completed" if state in COVERED_STATES and view.activity == "food" else "partial"
        if state in COVERED_STATES and view.activity != "food":
            status = "partial"
        order = {"mandatory_verified": 0, "needs_confirmation": 1, "conditional": 2, "recommended": 3, "not_applicable": 4}
        requirements.sort(key=lambda r: (order.get(r["status"], 9), r["level"] != "central"))
        detected_type = detect_business_type(view_profile)
        deterministic_rules = get_requirements(
            view_profile,
            business_type=detected_type,
            jurisdiction={"country": country or "India", "state": state, "city": city},
        )
        data = {
            "jurisdiction": {"country": country or "India", "state": state, "city": city},
            "business_type": detected_type,
            "requirements": requirements,
            "compliance_rules": deterministic_rules,
            "schemes": schemes,
            "coverage": {"covered": status == "completed", "notes": coverage_notes},
            "requirements_context": ctx.saved.get("requirements_context", {}),
            "disclaimer": DISCLAIMER,
        }
        return self.result(status, data=data, warnings=warnings, provider=provider)

    def _explain(self, ctx: AgentContext, entries, records, view: FactsView, state, country) -> None:
        passages = []
        for record in records:
            found = search_passages(entries, f"{record['name']} {record['reason']}", activity=view.activity, state=state, country=country, k=2)
            passages.extend(m for m in found["matches"] if m["entry_key"] == record["key"])
        allowed = {p["passage_id"] for p in passages}
        if not allowed:
            return
        user = json.dumps(
            {
                "requirements": [{"entry_key": r["key"], "name": r["name"], "label": r["status_label"], "reason": r["reason"]} for r in records],
                "passages": [{"id": p["passage_id"], "entry_key": p["entry_key"], "heading": p["heading"], "text": p["text"]} for p in passages],
                "output_schema": RequirementsExplanationOutput.model_json_schema(),
            },
            ensure_ascii=False,
        )
        result = ctx.llm.complete_json(
            system=system_prompt("business_requirements.explain"), user=user, schema=RequirementsExplanationOutput, schema_name="requirements_explanation", ctx=ctx.call
        )
        by_key = {r["key"]: r for r in records}
        for note in result.data.notes:
            refs = [p for p in note.passage_ids if p in allowed]
            if note.entry_key in by_key and refs:
                by_key[note.entry_key]["explanation"] = note.explanation
                by_key[note.entry_key]["passage_ids"] = refs


def estimate_annual_turnover(assumptions: list[dict[str, Any]], profile: dict[str, Any]) -> tuple[str | None, str]:
    """Deterministic turnover estimate for rule evaluation (price × monthly volume × 12)."""
    from decimal import Decimal

    prices: dict[str, Decimal] = {}
    volumes: dict[str, Decimal] = {}
    for row in assumptions:
        name = row.get("product") or "Main product"
        if row["category"] == "price":
            prices[name] = Decimal(str(row["amount"]))
        elif row["category"] == "volume":
            volumes[name] = Decimal(str(row["amount"]))
    total = sum((prices[n] * volumes[n] for n in prices if n in volumes), Decimal(0))
    if total > 0:
        return str(total * 12), "price × expected monthly volume × 12 from your financial assumptions"
    monthly_sales = (profile.get("performance") or {}).get("monthly_sales")
    if monthly_sales:
        return str(Decimal(str(monthly_sales)) * 12), "recent monthly sales × 12 from your profile"
    return None, ""


def today_iso(today: date) -> str:
    return today.isoformat()
