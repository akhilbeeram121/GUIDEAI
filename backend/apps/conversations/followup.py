"""Context-aware follow-up conversation ("Ask GuidAI", FR-014; PRD §8.3, §12).

Answers are grounded in the active business only: its confirmed profile,
saved analysis, tasks, financial records and the reviewed library. Routing is
logged on every assistant message.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.accessibility.language import (
    DetectedLanguage,
    detect_message_language,
    has_script,
    language_name,
    multilingual_system_instruction,
)
from apps.agents.intents import classify_intent
from apps.agents.models import AgentExecution, ExecutionStatus
from apps.agents.orchestrator import run_quick_finance
from apps.agents.prompts import system_prompt
from apps.agents.providers.base import CallBudget, CallContext, ProviderError
from apps.agents.providers.llm import get_llm_provider
from apps.agents.registry import COMPETITORS, FINANCE, LABELS, MARKET, MODULE_ORDER, REQUIREMENTS
from apps.agents.schemas import FollowupAnswerOutput
from apps.analytics.events import track
from apps.businesses.services import latest_version
from apps.common.money import format_money
from apps.conversations.models import Conversation, Message
from apps.finance.models import FinancialAssumption
from apps.finance.parsing import parse_unit_economics
from apps.requirements.services import active_entries, search_passages
from apps.tasks.models import BusinessTask
from apps.tasks.services import current_approved, roadmap_day

DIAGNOSIS_QUESTIONS = [
    "For the period you mean (for example last month), how many of each product did you produce and how many did you sell?",
    "What is the selling price and the ingredient + labour cost per unit for each product?",
    "How much was wasted or unsold?",
    "What share of orders came from each product (order mix)?",
    "Any customer feedback about the products that are not selling?",
]


def _latest_module_output(workspace, module: str) -> AgentExecution | None:
    return (
        AgentExecution.objects.filter(workspace=workspace, agent_key=module, is_current=True, status__in=[ExecutionStatus.COMPLETED, ExecutionStatus.PARTIAL])
        .exclude(run=None)
        .order_by("-finished_at")
        .first()
    )


def _routing(intent: dict[str, Any], executed: list[str]) -> dict[str, Any]:
    return {
        "intent": intent["primary"],
        "intents": intent["intents"],
        "route_note": intent["route"]["note"],
        "planned_modules": intent["route"]["modules"],
        "executed_modules": executed,
        "skipped_modules": [m for m in MODULE_ORDER if m not in executed],
        "logged_at": timezone.now().isoformat(),
    }


class FollowupService:
    def __init__(self, conversation: Conversation, user):
        self.conversation = conversation
        self.workspace = conversation.workspace
        self.user = user
        self.currency = self.workspace.currency

    # --- entry point ---------------------------------------------------------------------

    @transaction.atomic
    def respond(self, text: str) -> dict[str, Any]:
        text = (text or "").strip()
        prev_lang = self.conversation.context.get("last_language")
        detected = detect_message_language(
            text,
            fallback_locale=self.workspace.locale or "en-IN",
            previous_locale=prev_lang,
        )
        self._detected_language: DetectedLanguage = detected
        self.conversation.context = {**self.conversation.context, "last_language": detected.locale}
        user_message = Message.objects.create(
            conversation=self.conversation,
            role=Message.Role.USER,
            content=text[:4000],
            metadata={
                "detected_language": detected.locale,
                "script": detected.script,
                "romanized": detected.romanized,
                "mixed": detected.mixed,
                "explicit_override": detected.explicit_override,
            },
        )
        if not self.conversation.title:
            self.conversation.title = text[:80]
        intent = classify_intent(text)
        handler = getattr(self, f"_handle_{intent['primary']}")
        content, metadata = handler(text, intent)
        response_lang = metadata.get("response_language") or "en-IN"
        # For deterministic handlers when the user wrote in Telugu/Hindi, express the verified
        # response directly in the user's native language via the existing LLM (no IndicTrans2).
        if not detected.locale.startswith("en") and (detected.romanized or not has_script(content, detected.locale)):
            native_content, native_ok = self._render_in_language(content, detected)
            if native_ok:
                content = native_content
                response_lang = detected.locale
                metadata["native_rendered"] = True
                metadata["romanized"] = detected.romanized
        metadata["detected_language"] = detected.locale
        metadata["response_language"] = response_lang
        metadata.setdefault("routing", _routing(intent, metadata.pop("executed_modules", [])))
        reply = Message.objects.create(conversation=self.conversation, role=Message.Role.ASSISTANT, content=content, metadata=metadata)
        self.conversation.save(update_fields=["title", "context", "updated_at"])
        track("followup_question_asked", user=self.user, workspace=self.workspace, intent=intent["primary"])
        from apps.conversations.serializers import MessageSerializer

        return {"user_message": MessageSerializer(user_message).data, "assistant_message": MessageSerializer(reply).data}

    def _render_in_language(self, verified_text: str, detected: DetectedLanguage) -> tuple[str, bool]:
        """Express a verified deterministic response directly in Telugu/Hindi via the LLM."""
        llm = get_llm_provider()
        if not llm.is_available():
            return verified_text, False
        from pydantic import BaseModel, Field

        class _LocalizedReply(BaseModel):
            answer: str = Field(min_length=1, max_length=4000)

        from apps.agents.orchestrator import make_call_context

        base_call = make_call_context(self.user)
        call = CallContext(budget=CallBudget(2), timeout=base_call.timeout, retries=1, quota=base_call.quota)
        lang_label = language_name(detected.locale)
        try:
            result = llm.complete_json(
                system=(
                    f"{multilingual_system_instruction(detected)}\n"
                    f"Rewrite ONLY the verified answer below into natural, clear {lang_label}. "
                    "Do not add new facts, numbers, recommendations, or drop any warnings/numbers/URLs."
                ),
                user=verified_text,
                schema=_LocalizedReply,
                schema_name="LocalizedReply",
                ctx=call,
            )
            out = result.data.answer.strip()
            script_ok = bool(out) if detected.romanized else has_script(out, detected.locale)
            if script_ok:
                from apps.conversations.onboarding import _save_usage

                _save_usage(call, self.user, self.workspace)
                return out, True
        except ProviderError as exc:
            import logging

            logging.getLogger(__name__).warning("Followup native rendering failed: %s", exc)
        return verified_text, False

    # --- handlers ------------------------------------------------------------------------

    def _handle_progress(self, text: str, intent: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        version = current_approved(self.workspace)
        if version is None:
            return (
                "You don't have a saved plan for this business yet. Run an analysis that includes the roadmap to create a 30/60/90-day plan.",
                {"actions": [{"type": "start_analysis", "goals": ["roadmap"], "label": "Create a plan"}], "citations": []},
            )
        today = timezone.localdate()
        day = roadmap_day(version, today) or 1
        open_tasks = BusinessTask.objects.filter(workspace=self.workspace).exclude(status__in=[BusinessTask.Status.COMPLETED, BusinessTask.Status.CANCELLED])
        due = [t for t in open_tasks if t.due_start_day and t.due_end_day and t.due_start_day <= day + 6 and t.due_end_day >= day]
        overdue = [t for t in open_tasks if t.due_end_day and t.due_end_day < day]
        blocked = [t for t in open_tasks if t.status == BusinessTask.Status.BLOCKED]
        order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        due.sort(key=lambda t: (order[t.priority], t.due_end_day or 99))
        lines = [f"You are on day {day} of your plan (version {version.version})."]
        if overdue:
            lines.append("Overdue: " + "; ".join(f"{t.title} (was due by day {t.due_end_day})" for t in overdue[:3]) + ".")
        if due:
            lines.append("This week, focus on: " + "; ".join(f"{t.title} [{t.get_priority_display()}]" for t in due[:5]) + ".")
        else:
            lines.append("No tasks are due this week.")
        if blocked:
            lines.append("Blocked: " + "; ".join(f"{t.title} — {t.blocked_reason or 'no reason given'}" for t in blocked[:3]) + ".")
        cited = (overdue[:3] + due[:5] + blocked[:3])
        return " ".join(lines), {
            "citations": [{"type": "task", "id": str(t.id), "label": t.title} for t in dict.fromkeys(cited)],
            "computed": {"roadmap_day": day, "due": len(due), "overdue": len(overdue), "blocked": len(blocked)},
            "actions": [{"type": "open_tasks", "label": "Open tasks"}],
        }

    def _handle_finance(self, text: str, intent: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        parsed = parse_unit_economics(text)
        memory = dict(self.conversation.context.get("unit_economics") or {})
        if parsed.any_value():
            for key in ("price", "variable_cost", "units", "fixed_costs"):
                value = getattr(parsed, key)
                if value is not None:
                    memory[key] = str(value)
            if parsed.unit_label:
                memory["unit_label"] = parsed.unit_label
            if parsed.period:
                memory["period"] = parsed.period
            if parsed.currency:
                memory["currency"] = parsed.currency
            self.conversation.context = {**self.conversation.context, "unit_economics": memory}
            adhoc = {**memory, "currency": memory.get("currency") or self.currency}
        elif FinancialAssumption.objects.filter(workspace=self.workspace, category__in=["price", "variable_cost"]).exists():
            adhoc = None
        elif memory:
            adhoc = {**memory, "currency": memory.get("currency") or self.currency}
        else:
            return (
                "To answer that I need your selling price and variable cost per unit (and, for break-even, your fixed costs and expected volume). "
                "For example: “a loaf sells for ₹40 and costs ₹20 to make”.",
                {"needs_input": True, "missing": ["price", "variable_cost"], "citations": [], "executed_modules": []},
            )
        # An empty ad-hoc dict makes the agent use the saved financial assumptions instead.
        execution, result = run_quick_finance(self.workspace, self.user, adhoc or {}, latest_version(self.workspace))
        data = result.data
        products = data.get("products") or []
        if result.status == "needs_input" or not products:
            questions = " ".join(m.question for m in result.missing_inputs) or "Please share the selling price and variable cost per unit."
            return questions, {
                "needs_input": True,
                "execution_id": str(execution.id),
                "missing": [m.field for m in result.missing_inputs],
                "citations": [{"type": "calculation", "id": str(execution.id), "label": "Financial Feasibility (deterministic)"}],
                "executed_modules": ["business_understanding", FINANCE],
            }
        lines = []
        computed = {}
        for product in products[:3]:
            lines.extend(product.get("explanations", []))
            computed[product["product"]] = {k: v.get("value") for k, v in product["metrics"].items()}
            for key in ("gross_margin",):
                metric = product["metrics"].get(key)
                if metric and metric.get("status") == "unavailable":
                    lines.append(f"Gross margin is unavailable: {metric.get('reason')}")
        lines.extend(result.warnings[:3])
        missing_questions = [m.question for m in result.missing_inputs if m.blocks == "section"][:2]
        if missing_questions:
            lines.append("To complete the picture: " + " ".join(missing_questions))
        return " ".join(dict.fromkeys(lines)), {
            "execution_id": str(execution.id),
            "computed": computed,
            "formulas": data.get("formulas", {}),
            "citations": [{"type": "calculation", "id": str(execution.id), "label": "Calculated by the Financial Feasibility Agent (tested Python functions)"}],
            "actions": [{"type": "save_assumptions", "values": adhoc, "label": "Save these figures as assumptions"}] if adhoc else [{"type": "open_financials", "label": "Open Financials"}],
            "executed_modules": ["business_understanding", FINANCE],
        }

    def _handle_requirements(self, text: str, intent: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        version = latest_version(self.workspace)
        profile = version.data if version else {}
        activity = ((profile.get("classification") or {}).get("activity") or {}).get("primary")
        location = profile.get("location") or {}
        saved = _latest_module_output(self.workspace, REQUIREMENTS)
        lines = []
        citations = []
        if saved:
            reqs = saved.output.get("data", {}).get("requirements", [])
            key_items = [r for r in reqs if r["status"] in {"mandatory_verified", "needs_confirmation", "conditional"}][:4]
            if key_items:
                lines.append("From your saved requirements check: " + "; ".join(f"{r['name']} — {r['status_label']}" for r in key_items) + ".")
                citations.extend({"type": "requirement", "id": r.get("id") or r["key"], "label": r["name"], "url": r["official_url"]} for r in key_items)
        search = search_passages(active_entries(), text, activity=activity, state=location.get("state"), country=location.get("country") or "India", k=3)
        if search["matches"]:
            for match in search["matches"][:2]:
                lines.append(f"{match['entry_name']}: {match['text'][:260]} (source: {match['source_title']}, reviewed {match['reviewed_at']}).")
                citations.append({"type": "library_passage", "id": match["passage_id"], "label": match["entry_name"], "url": match["source_url"]})
        else:
            lines.append(search["message"])
        lines.append("This is general guidance, not a legal determination — confirm with the issuing authority.")
        actions = [] if saved else [{"type": "start_analysis", "goals": ["requirements"], "label": "Run a requirements check"}]
        return " ".join(lines), {"citations": citations, "coverage_gap": search["coverage_gap"], "actions": actions, "executed_modules": ["business_understanding", REQUIREMENTS] if saved else []}

    def _saved_research(self, module: str, goal: str) -> tuple[str, dict[str, Any]]:
        saved = _latest_module_output(self.workspace, module)
        if saved is None:
            return (
                f"There is no saved {LABELS[module].lower()} for this business yet. Start an analysis to research it with sources.",
                {"actions": [{"type": "start_analysis", "goals": [goal], "label": f"Run {LABELS[module].lower()}"}], "citations": [], "executed_modules": []},
            )
        data = saved.output.get("data", {})
        lines, citations = [], []
        if module == MARKET:
            for finding in data.get("findings", [])[:4]:
                lines.append(f"• {finding['statement']} [{finding['label']}]")
                citations.extend({"type": "evidence", "id": e, "label": "Source"} for e in finding.get("evidence_ids", [])[:1])
            for gap in data.get("gaps", [])[:2]:
                lines.append(f"Limitation: {gap}")
        else:
            for comp in data.get("competitors", [])[:5]:
                unknown = ", ".join(comp.get("unknown_fields", [])[:4])
                lines.append(f"• {comp['name']} ({'added by you' if comp.get('origin') == 'user_added' else 'from sources'}); unknown: {unknown or 'none'}")
                citations.extend({"type": "evidence", "id": e, "label": comp["name"]} for e in comp.get("evidence_ids", [])[:1])
            for limitation in data.get("limitations", [])[:2]:
                lines.append(f"Limitation: {limitation}")
        if not lines:
            lines.append("The saved analysis has no findings; see its limitations in the report.")
        when = saved.finished_at.date().isoformat() if saved.finished_at else "earlier"
        header = f"From your saved {LABELS[module].lower()} ({saved.status}, {when}):"
        return header + "\n" + "\n".join(lines), {
            "citations": citations,
            "execution_id": str(saved.id),
            "actions": [{"type": "start_analysis", "goals": [goal], "label": "Refresh with a new analysis"}],
            "executed_modules": [],
        }

    def _handle_market(self, text: str, intent: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        return self._saved_research(MARKET, "market")

    def _handle_competitors(self, text: str, intent: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        return self._saved_research(COMPETITORS, "competitors")

    def _handle_roadmap(self, text: str, intent: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        version = current_approved(self.workspace)
        if version is None:
            return (
                "There is no saved plan yet. Start an analysis with the roadmap goal; it reuses any saved research for this profile version.",
                {"actions": [{"type": "start_analysis", "goals": ["roadmap"], "label": "Create a plan"}], "citations": []},
            )
        tasks = BusinessTask.objects.filter(workspace=self.workspace, roadmap_version=version).exclude(status=BusinessTask.Status.CANCELLED)
        counts = {phase: tasks.filter(phase=phase).count() for phase in ("days_1_30", "days_31_60", "days_61_90")}
        upcoming = tasks.exclude(status=BusinessTask.Status.COMPLETED).order_by("due_start_day")[:3]
        content = (
            f"Your current plan is version {version.version}: {counts['days_1_30']} tasks in days 1–30, {counts['days_31_60']} in days 31–60 and "
            f"{counts['days_61_90']} in days 61–90. Next up: " + "; ".join(t.title for t in upcoming) + ". "
            "If facts or results have changed, you can request a revised plan and approve or reject it."
        )
        return content, {
            "citations": [{"type": "task", "id": str(t.id), "label": t.title} for t in upcoming],
            "actions": [{"type": "request_revision", "label": "Request a revised plan"}, {"type": "open_roadmap", "label": "Open roadmap"}],
        }

    def _handle_diagnosis(self, text: str, intent: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        content = (
            "Before suggesting changes such as a price cut, I need the facts behind the drop. "
            + " ".join(f"{i + 1}) {q}" for i, q in enumerate(DIAGNOSIS_QUESTIONS))
            + " With these I can calculate contribution and wastage impact, compare with competitors where evidence exists, and propose a measurable two-week experiment."
        )
        return content, {
            "needs_input": True,
            "questions": DIAGNOSIS_QUESTIONS,
            "citations": [],
            "actions": [{"type": "open_financials", "label": "Record sales and costs"}],
            "experiment_template": {"hypothesis": "", "test": "", "measure": "orders, contribution, wastage, repeat purchase, feedback", "decision": "continue, modify or stop"},
        }

    def _handle_profile_update(self, text: str, intent: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        import copy

        from apps.agents.business_understanding.agent import BusinessUnderstandingAgent
        from apps.agents.business_understanding.onboarding import merge_answer
        from apps.businesses.display import summarise_changes

        profile = self.workspace.profile
        facts = copy.deepcopy(profile.facts)
        state = copy.deepcopy(profile.onboarding_state or {})
        llm = get_llm_provider()
        call = CallContext(budget=CallBudget(2), timeout=30.0, retries=1) if llm.is_available() else None
        extraction, info = BusinessUnderstandingAgent().extract(text, pending_fields=[], llm=llm, ctx=call)
        if call is not None:
            from apps.conversations.onboarding import _save_usage

            _save_usage(call, self.user, self.workspace)
        extraction.is_correction = True
        saved_pending = state.get("pending")
        state["pending"] = None
        outcome = merge_answer(facts, state, extraction=extraction, message_id="followup")
        state["pending"] = saved_pending
        if not outcome.changes:
            return "I couldn't find a specific profile fact to update in that message. You can edit any fact on the Business Profile page.", {
                "actions": [{"type": "open_profile", "label": "Open profile"}], "citations": [], "executed_modules": ["business_understanding"],
            }
        profile.facts = facts
        profile.onboarding_state = state
        profile.draft_revision += 1
        profile.save(update_fields=["facts", "onboarding_state", "draft_revision", "updated_at"])
        version = latest_version(self.workspace)
        tail = (
            f" Your confirmed profile (version {version.revision}) and existing reports are unchanged; confirm the new facts to create version {version.revision + 1} and rerun analysis."
            if version
            else " Confirm the profile to use it in analysis."
        )
        return f"Updated your draft profile — {summarise_changes(outcome.changes, facts)}." + tail, {
            "profile_changes": outcome.changes,
            "actions": [{"type": "open_profile", "label": "Review and confirm"}],
            "citations": [],
            "executed_modules": ["business_understanding"],
        }

    def _handle_general(self, text: str, intent: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        import time

        version = latest_version(self.workspace)
        llm = get_llm_provider()
        context_items = self._context_items(version)
        detected = getattr(self, "_detected_language", DetectedLanguage(locale="en-IN", script="latin"))

        if llm.is_available():
            from apps.agents.orchestrator import make_call_context

            base_call = make_call_context(self.user)
            call = CallContext(budget=CallBudget(2), timeout=base_call.timeout, retries=1, quota=base_call.quota)
            history = [
                {"role": m.role, "content": m.content[:600]}
                for m in self.conversation.messages.order_by("-created_at")[1:13]
            ][::-1]
            # Include workspace name & draft profile facts even when profile isn't confirmed yet.
            draft_facts = {}
            if hasattr(self.workspace, "profile") and self.workspace.profile.facts:
                draft_facts = {
                    k: v.get("value")
                    for k, v in self.workspace.profile.facts.items()
                    if isinstance(v, dict) and v.get("value") is not None
                }
            sys_prompt = (
                "You are GuidAI, an intelligent multilingual business guidance assistant.\n"
                "Understand the user's actual question before responding.\n"
                "Answer naturally in the same language and style as the user.\n"
                "Use simple, accessible language and appropriate business terminology.\n"
                "Remember previous messages in the conversation and respond consistently.\n"
                "Never repeat a predefined introduction unless it is directly relevant.\n"
                "Never invent market data, financial figures, competitors, legal requirements, or sources.\n"
                "If the business profile is incomplete, ask ONLY for information genuinely needed to answer the current question — "
                "do NOT repeatedly remind the user that their profile is unconfirmed.\n"
                "Generate meaningful, context-aware responses rather than translating static templates.\n\n"
                + multilingual_system_instruction(detected)
            )
            payload = {
                "question": text,
                "workspace": {"name": self.workspace.name, "currency": self.workspace.currency},
                "conversation_history": history,
                "draft_profile_facts": draft_facts,
                "saved_context": context_items,
                "output_schema": FollowupAnswerOutput.model_json_schema(),
            }
            t0 = time.perf_counter()
            try:
                result = llm.complete_json(
                    system=sys_prompt,
                    user=json.dumps(payload, ensure_ascii=False, default=str),
                    schema=FollowupAnswerOutput,
                    schema_name="followup_answer",
                    ctx=call,
                )
                latency_ms = int((time.perf_counter() - t0) * 1000)
                allowed = {item["id"] for item in context_items}
                citations = [
                    {"type": "context", "id": c, "label": next(i["label"] for i in context_items if i["id"] == c)}
                    for c in result.data.citations
                    if c in allowed
                ]
                answer = result.data.answer.strip()
                if result.data.follow_up_question:
                    fq = result.data.follow_up_question.strip()
                    if fq and fq not in answer:
                        answer = f"{answer} {fq}"
                from apps.conversations.onboarding import _save_usage

                _save_usage(call, self.user, self.workspace)
                actual_lang = (
                    detected.locale
                    if (detected.romanized or has_script(answer, detected.locale))
                    else "en-IN"
                )
                return answer, {
                    "citations": citations,
                    "response_language": actual_lang,
                    "native_rendered": True,
                    "romanized": detected.romanized,
                    "used_saved_data": bool(citations),
                    "fallback": False,
                    "latency_ms": latency_ms,
                    "llm": {"provider": result.provider, "model": result.model},
                }
            except ProviderError as exc:
                import logging

                logging.getLogger(__name__).warning("General chat LLM error: %s", exc)
                return (
                    "Sorry, the AI assistant is temporarily unavailable right now. Please try again in a moment.",
                    {
                        "citations": [],
                        "response_language": "en-IN",
                        "native_rendered": False,
                        "used_saved_data": False,
                        "fallback": True,
                        "error_code": exc.code,
                        "llm": {"provider": llm.name, "available": False, "error": exc.code},
                    },
                )

        # Honest error when no LLM is configured (no fake static profile lecture).
        return (
            "The AI assistant is currently unavailable because no language model is configured. Please check your provider settings.",
            {
                "citations": [],
                "response_language": "en-IN",
                "native_rendered": False,
                "used_saved_data": False,
                "fallback": True,
                "llm": llm.status(),
            },
        )

    # --- context helpers ---------------------------------------------------------------

    def _summary(self, version) -> str:
        if version is None:
            return f"{self.workspace.name} does not have a confirmed profile yet."
        data = version.data
        activity = (data.get("classification", {}).get("activity") or {})
        location = data.get("location") or {}
        place = ", ".join(filter(None, [location.get("city"), location.get("state")])) or "an unconfirmed location"
        return f"{self.workspace.name}: {activity.get('detail') or activity.get('primary') or 'business'} in {place}, stage {data.get('stage') or 'unknown'}."

    def _context_items(self, version) -> list[dict[str, Any]]:
        items = []
        if version:
            items.append({"id": f"profile:{version.revision}", "label": "Confirmed profile", "content": version.data})
        for module in (MARKET, COMPETITORS, FINANCE, REQUIREMENTS):
            saved = _latest_module_output(self.workspace, module)
            if saved:
                items.append({"id": f"execution:{saved.id}", "label": LABELS[module], "content": saved.output.get("data", {})})
        tasks = BusinessTask.objects.filter(workspace=self.workspace).exclude(status=BusinessTask.Status.CANCELLED)[:30]
        for task in tasks:
            items.append({"id": f"task:{task.id}", "label": task.title, "content": {"status": task.status, "priority": task.priority, "phase": task.phase}})
        return items


def money(value: Decimal | None, currency: str) -> str:
    return format_money(value, currency)
