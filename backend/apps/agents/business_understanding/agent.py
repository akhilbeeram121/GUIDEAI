"""Agent 1 — Business Understanding Agent (PRD §11.1).

Two entry points:
* :meth:`extract` — per-message fact extraction during onboarding/follow-ups
  (rule-based parser, plus validated LLM extraction when configured).
* :meth:`run` — validation step at the start of every analysis run: profile
  summary, completeness, missing facts per module and readiness.
"""

from __future__ import annotations

import json
import re
from typing import Any

from apps.agents.base_agent import AgentContext, AgentResult, BaseAgent, MissingInput
from apps.agents.business_understanding.extractor import Candidate, ExtractionResult, extract_facts
from apps.agents.prompts import prompt_id, system_prompt
from apps.agents.providers.base import CallContext, ProviderError
from apps.agents.schemas import BusinessExtractionOutput
from apps.businesses.profile_schema import FIELD_MAP, FactValidationError, field_catalog, normalise_value

MODULE_REQUIREMENTS: dict[str, list[tuple[str, str, str]]] = {
    "market_research": [
        ("activity.primary", "What does the business do?", "Market research needs the business activity."),
    ],
    "competitor_intelligence": [
        ("activity.primary", "What does the business do?", "Competitors are found by activity."),
        ("location.city", "Which city or town will the business operate in?", "Nearby competitors can only be found with a location."),
    ],
    "business_requirements": [
        ("activity.primary", "What does the business do?", "Requirements depend on the activity."),
        ("location.state", "Which state will the business operate in?", "State and local rules depend on jurisdiction."),
    ],
    "financial_feasibility": [],
    "strategy_roadmap": [],
}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip(" .,!?\"'")


class BusinessUnderstandingAgent(BaseAgent):
    key = "business_understanding"
    label = "Business Understanding"
    schema_version = "business_understanding.v1"
    prompt_version = prompt_id("business_understanding.extract")
    required_inputs = ("user message", "conversation history", "current profile")
    missing_data_behavior = "Missing activity blocks analysis; other gaps are reported per module with the next question to ask."

    # --- per-message extraction -----------------------------------------------------------

    def extract(
        self,
        text: str,
        *,
        pending_fields: list[str],
        llm: Any,
        ctx: CallContext | None,
        history: list[dict[str, str]] | None = None,
    ) -> tuple[ExtractionResult, dict[str, Any]]:
        result = extract_facts(text, pending_fields=pending_fields)
        info: dict[str, Any] = {"method": "rule_parser", "llm": "not_configured"}
        if result.unknown_keys or llm is None or not llm.is_available() or ctx is None:
            if llm is not None and not llm.is_available():
                info["llm"] = llm.status().get("reason", "unavailable")
            return result, info
        try:
            llm_result = llm.complete_json(
                system=system_prompt("business_understanding.extract"),
                user=self._extraction_prompt(text, pending_fields, history or []),
                schema=BusinessExtractionOutput,
                schema_name="business_extraction",
                ctx=ctx,
            )
        except ProviderError as exc:
            info.update({"llm": "error", "llm_error": exc.code})
            return result, info
        accepted, dropped = self._validate_llm_facts(llm_result.data, text)
        existing_keys = result.keys()
        for candidate in accepted:
            if candidate.key in existing_keys and FIELD_MAP[candidate.key].kind in {"money", "number", "int", "currency"}:
                continue  # deterministic parsing stays the source of truth for numbers
            if candidate.key in existing_keys:
                result.candidates = [c for c in result.candidates if c.key != candidate.key]
            result.candidates.append(candidate)
        for conflict in llm_result.data.conflicts:
            if conflict.key in FIELD_MAP:
                result.conflicts.append({"key": conflict.key, "values": conflict.values, "quote": conflict.quote})
        info.update(
            {
                "method": "rule_parser+llm",
                "llm": "used",
                "provider": llm_result.provider,
                "model": llm_result.model,
                "llm_facts_accepted": len(accepted),
                "llm_facts_dropped": dropped,
                "prompt_version": self.prompt_version,
            }
        )
        return result, info

    def _extraction_prompt(self, text: str, pending_fields: list[str], history: list[dict[str, str]]) -> str:
        catalog = [
            {"key": f["key"], "kind": f["kind"], "options": [o["value"] for o in f["options"]][:12]}
            for f in field_catalog()
        ]
        recent = history[-6:]
        return json.dumps(
            {
                "task": "Extract facts from the latest user message.",
                "field_catalogue": catalog,
                "question_being_answered_fields": pending_fields,
                "recent_conversation": recent,
                "latest_user_message": text,
                "output_schema": BusinessExtractionOutput.model_json_schema(),
            },
            ensure_ascii=False,
        )

    def _validate_llm_facts(self, output: BusinessExtractionOutput, text: str) -> tuple[list[Candidate], int]:
        accepted: list[Candidate] = []
        dropped = 0
        normalized_text = _norm(text)
        for fact in output.facts:
            if fact.key not in FIELD_MAP:
                dropped += 1
                continue
            quote = _norm(fact.evidence_quote)
            if not quote or quote not in normalized_text:
                dropped += 1  # unsupported by the user's own words
                continue
            try:
                value = normalise_value(fact.key, fact.value)
            except FactValidationError:
                dropped += 1
                continue
            if value is None:
                continue
            accepted.append(Candidate(key=fact.key, value=value, quote=fact.evidence_quote, confidence=fact.confidence, method="llm"))
        return accepted, dropped

    # --- analysis-run validation ----------------------------------------------------------

    def run(self, ctx: AgentContext) -> AgentResult:
        profile = ctx.profile
        classification = profile.get("classification", {})
        activity = (classification.get("activity") or {}).get("primary")
        requested = [m for m in ctx.saved.get("requested_modules", []) if m != self.key]
        readiness: dict[str, Any] = {}
        missing_inputs: list[MissingInput] = []
        facts = ctx.facts
        for module in requested:
            needs = []
            for key, question, why in MODULE_REQUIREMENTS.get(module, []):
                fact = facts.get(key) or {}
                if fact.get("status") != "known" or fact.get("value") in (None, "", []):
                    needs.append({"field": key, "question": question, "why": why, "marked_unknown": fact.get("status") == "unknown"})
            readiness[module] = {"ready": not needs, "missing": needs}

        summary = {
            "business": ctx.saved.get("workspace_name"),
            "activity": activity,
            "activity_detail": (classification.get("activity") or {}).get("detail"),
            "business_models": classification.get("business_models", []),
            "revenue_models": classification.get("revenue_models", []),
            "sales_channels": classification.get("sales_channels", []),
            "products": profile.get("products", []),
            "location": profile.get("location", {}),
            "stage": profile.get("stage"),
            "goals": profile.get("goals", []),
            "target_customers": profile.get("target_customers", []),
            "budget": profile.get("budget", {}),
            "resources": profile.get("resources", {}),
            "constraints": profile.get("constraints", []),
        }
        data = {
            "profile_summary": summary,
            "profile_version_id": ctx.profile_version_id,
            "profile_revision": ctx.profile_revision,
            "completeness": ctx.saved.get("completeness"),
            "missing_fields": profile.get("missing_fields", []),
            "unknown_fields": profile.get("unknown_fields", []),
            "module_readiness": readiness,
            "classification_note": "Activity, business model, revenue model and sales channel are classified separately (FR-006).",
        }
        assumptions = []
        if not profile.get("budget", {}).get("currency"):
            assumptions.append("Budget currency was not stated; financial outputs use the workspace currency.")
        if not activity:
            missing_inputs.append(
                MissingInput("activity.primary", "What does the business do?", "Missing activity blocks analysis (PRD §12.5).", blocks="run")
            )
            return self.result("needs_input", data=data, missing_inputs=missing_inputs, assumptions=assumptions)
        return self.result("completed", data=data, assumptions=assumptions)
