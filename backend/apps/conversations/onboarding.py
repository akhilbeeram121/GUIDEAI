"""Conversational onboarding service (FR-002, FR-003, FR-004; PRD §8.1)."""

from __future__ import annotations

import copy
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.accessibility.language import (
    DetectedLanguage,
    detect_message_language,
    has_script,
    multilingual_system_instruction,
)
from apps.agents.business_understanding.agent import BusinessUnderstandingAgent
from apps.agents.business_understanding.onboarding import mark_asked, merge_answer, next_question, previous_question, progress
from apps.agents.models import ProviderUsage
from apps.agents.providers.base import CallBudget, CallContext
from apps.agents.providers.llm import get_llm_provider
from apps.analytics.events import track
from apps.businesses.display import display_value, summarise_changes
from apps.businesses.models import Workspace
from apps.businesses.profile_schema import FIELD_MAP, fact_value
from apps.conversations.models import Conversation, Message
from apps.finance.models import FinancialAssumption
from apps.finance.parsing import parse_unit_economics

WELCOME = (
    "Hi! I'm GuidAI. I'll ask a few short questions to build your business profile — one at a time. "
    "Answer in your own words; you can say “not sure” to any question and correct anything later."
)
AGENT = BusinessUnderstandingAgent()


def onboarding_conversation(workspace: Workspace) -> Conversation:
    conversation = workspace.conversations.filter(kind=Conversation.Kind.ONBOARDING).order_by("created_at").first()
    if conversation is None:
        conversation = start_onboarding(workspace)
    return conversation


def _has_unit_costs(workspace: Workspace) -> bool:
    return FinancialAssumption.objects.filter(workspace=workspace, category__in=["price", "variable_cost"]).exists()


def start_onboarding(workspace: Workspace) -> Conversation:
    conversation = Conversation.objects.create(workspace=workspace, kind=Conversation.Kind.ONBOARDING, title="Business briefing")
    profile = workspace.profile
    state = copy.deepcopy(profile.onboarding_state or {})
    question = next_question(profile.facts, state, workspace_currency=workspace.currency, has_unit_costs=_has_unit_costs(workspace))
    mark_asked(state, question)
    profile.onboarding_state = state
    profile.save(update_fields=["onboarding_state", "updated_at"])
    Message.objects.create(conversation=conversation, role=Message.Role.ASSISTANT, content=WELCOME, metadata={"kind": "welcome"})
    if question:
        Message.objects.create(
            conversation=conversation,
            role=Message.Role.ASSISTANT,
            content=question["text"],
            metadata={"kind": "question", "question": question, "progress": progress(profile.facts, state)},
        )
    workspace.onboarding_status = Workspace.OnboardingStatus.IN_PROGRESS
    workspace.save(update_fields=["onboarding_status", "updated_at"])
    return conversation


def _small_call_context() -> CallContext:
    return CallContext(budget=CallBudget(2), timeout=30.0, retries=1)


def _save_usage(call: CallContext, user, workspace) -> None:
    rows = [
        ProviderUsage(
            user=user,
            workspace=workspace,
            kind=u.get("kind", "llm"),
            provider=str(u.get("provider", ""))[:60],
            model=str(u.get("model", ""))[:120],
            success=bool(u.get("success")),
            prompt_tokens=int(u.get("prompt_tokens", 0) or 0),
            completion_tokens=int(u.get("completion_tokens", 0) or 0),
            duration_ms=int(u.get("duration_ms", 0) or 0),
            error_code=str(u.get("error_code", ""))[:60],
        )
        for u in call.usage_records
    ]
    if rows:
        ProviderUsage.objects.bulk_create(rows)


def _save_unit_costs(workspace: Workspace, text: str, facts: dict[str, Any], message_id: str) -> list[dict[str, Any]]:
    parsed = parse_unit_economics(text)
    if parsed.price is None and parsed.variable_cost is None:
        return []
    products = fact_value(facts, "products") or []
    product = products[0] if products else (parsed.unit_label or "Main product")
    for candidate in products:
        if parsed.unit_label and parsed.unit_label in candidate.lower():
            product = candidate
            break
    unit = f"per {parsed.unit_label}" if parsed.unit_label else "per unit"
    saved = []
    for category, value, label in (("price", parsed.price, "Selling price"), ("variable_cost", parsed.variable_cost, "Variable cost")):
        if value is None:
            continue
        assumption, _ = FinancialAssumption.objects.update_or_create(
            workspace=workspace,
            category=category,
            product=product,
            label=f"{label} — {product}",
            defaults={
                "amount": value,
                "unit": unit,
                "source_type": FinancialAssumption.SourceType.USER,
                "source_note": f"Stated during onboarding (message {message_id[:8]})",
            },
        )
        saved.append({"category": category, "product": product, "amount": str(value), "id": str(assumption.id)})
    return saved


@transaction.atomic
def handle_turn(conversation: Conversation, user, *, content: str, structured: dict[str, Any] | None = None, action: str | None = None) -> dict[str, Any]:
    workspace = conversation.workspace
    profile = workspace.profile
    facts = copy.deepcopy(profile.facts)
    state = copy.deepcopy(profile.onboarding_state or {})
    pending = state.get("pending") or {}

    if action == "back":
        question = previous_question(state, facts, workspace.currency)
        if question is None:
            reply = Message.objects.create(
                conversation=conversation, role=Message.Role.ASSISTANT, content="This is the first question, so there is nothing to go back to.",
                metadata={"kind": "info", "question": pending or None, "progress": progress(facts, state)},
            )
            return _payload(conversation, None, reply, facts, state, workspace)
        # The question on screen was never answered: un-mark it so it is asked again after the correction.
        if pending.get("key") and pending["key"] != question["key"]:
            state["asked"] = [key for key in state.get("asked", []) if key != pending["key"]]
        state["pending"] = question
        state.setdefault("history", []).append(question["key"])
        profile.onboarding_state = state
        profile.save(update_fields=["onboarding_state", "updated_at"])
        reply = Message.objects.create(
            conversation=conversation,
            role=Message.Role.ASSISTANT,
            content=f"Sure — let's revisit this. {question['text']} Your new answer will replace the earlier one.",
            metadata={"kind": "question", "question": question, "progress": progress(facts, state)},
        )
        return _payload(conversation, None, reply, facts, state, workspace)

    text = (content or "").strip()
    if structured and not text:
        field = FIELD_MAP.get(structured.get("field", ""))
        if field:
            text = display_value(field.key, structured.get("value"))
        elif structured.get("value") is not None:
            text = str(structured.get("value"))
    if action in {"unknown", "skip"} and not text:
        text = "Not sure yet."
    prev_lang = (conversation.context or {}).get("last_language")
    detected = detect_message_language(
        text,
        fallback_locale=workspace.locale or "en-IN",
        previous_locale=prev_lang,
    )
    conversation.context = {
        **(conversation.context or {}),
        "last_language": detected.locale,
        "last_romanized": detected.romanized,
    }
    user_message = Message.objects.create(
        conversation=conversation, role=Message.Role.USER, content=text[:4000],
        metadata={
            "structured": structured,
            "action": action,
            "question_key": pending.get("key"),
            "detected_language": detected.locale,
            "romanized": detected.romanized,
            "script": detected.script,
        },
    )
    if not facts and not state.get("started"):
        state["started"] = True
        track("onboarding_started", user=user, workspace=workspace)

    llm = get_llm_provider()
    call = _small_call_context() if llm.is_available() else None
    history = [{"role": m.role, "content": m.content[:500]} for m in conversation.messages.order_by("-created_at")[:6]][::-1]
    if structured or action in {"unknown", "skip"}:
        from apps.agents.business_understanding.extractor import ExtractionResult, extract_facts

        extraction = extract_facts(text, pending_fields=pending.get("fields") or []) if not structured and action not in {"unknown", "skip"} else ExtractionResult()
        info = {"method": "quick_reply" if structured else "user_unknown"}
    else:
        extraction, info = AGENT.extract(text, pending_fields=pending.get("fields") or [], llm=llm, ctx=call, history=history)
    outcome = merge_answer(facts, state, extraction=extraction, message_id=str(user_message.id), structured=structured, action=action)

    saved_costs: list[dict[str, Any]] = []
    if pending.get("key") == "followup:unit_costs" and action not in {"unknown", "skip"} and not extraction.unknown_keys:
        saved_costs = _save_unit_costs(workspace, text, facts, str(user_message.id))

    question = next_question(facts, state, workspace_currency=workspace.currency, has_unit_costs=_has_unit_costs(workspace))
    mark_asked(state, question)
    if question is None:
        state["completed_at"] = timezone.now().isoformat()
        workspace.onboarding_status = Workspace.OnboardingStatus.AWAITING_REVIEW
        track("onboarding_completed", user=user, workspace=workspace)
        track("profile_generated", user=user, workspace=workspace)
    elif workspace.onboarding_status != Workspace.OnboardingStatus.CONFIRMED:
        workspace.onboarding_status = Workspace.OnboardingStatus.IN_PROGRESS
    profile.facts = facts
    profile.onboarding_state = state
    if outcome.changes or outcome.unknown_marked:
        profile.draft_revision += 1
    profile.save(update_fields=["facts", "onboarding_state", "draft_revision", "updated_at"])
    workspace.save(update_fields=["onboarding_status", "updated_at"])
    if call is not None:
        _save_usage(call, user, workspace)

    parts = []
    captured = summarise_changes(outcome.changes, facts)
    if captured:
        parts.append(f"Noted — {captured}.")
    if outcome.unknown_marked:
        parts.append("I've marked that as unknown for now; you can add it later.")
    if saved_costs:
        figures = ", ".join(f"{c['category'].replace('_', ' ')} {c['amount']} for {c['product']}" for c in saved_costs)
        parts.append(f"Saved as editable financial assumptions: {figures}.")
    for rejected in outcome.rejected:
        parts.append(f"I couldn't use the value for {FIELD_MAP[rejected['key']].label.lower()}: {rejected['message']}")
    if outcome.new_conflicts:
        parts.append("I noticed conflicting information, so I need to check with you.")
    if not parts and not outcome.resolved_conflicts:
        parts.append("Thanks.")
    if question:
        parts.append(question["text"])
    else:
        parts.append("I have enough for a first profile. Please review it — correct anything that's wrong — and confirm it before analysis.")
    reply_content = " ".join(parts)
    response_lang = "en-IN"
    native_rendered = False
    if not detected.locale.startswith("en") and llm.is_available():
        natural, ok = _render_onboarding_reply(
            reply_content,
            user_text=text,
            detected=detected,
            llm=llm,
            user=user,
            workspace=workspace,
        )
        if ok:
            reply_content = natural
            response_lang = detected.locale
            native_rendered = True

    reply = Message.objects.create(
        conversation=conversation,
        role=Message.Role.ASSISTANT,
        content=reply_content,
        metadata={
            "kind": "question" if question else "complete",
            "question": question,
            "captured": outcome.changes,
            "unknown": outcome.unknown_marked,
            "conflicts": outcome.new_conflicts,
            "rejected": outcome.rejected,
            "saved_assumptions": saved_costs,
            "extraction": info,
            "progress": progress(facts, state),
            "detected_language": detected.locale,
            "response_language": response_lang,
            "native_rendered": native_rendered,
            "romanized": detected.romanized,
        },
    )
    conversation.save(update_fields=["context", "updated_at"])
    return _payload(conversation, user_message, reply, facts, state, workspace)


def _render_onboarding_reply(
    canonical_reply: str,
    *,
    user_text: str,
    detected: DetectedLanguage,
    llm,
    user,
    workspace,
) -> tuple[str, bool]:
    """Rewrite the canonical onboarding reply naturally in the user's language and script."""
    from pydantic import BaseModel, Field

    from apps.agents.providers.base import ProviderError

    class _NaturalOnboardingReply(BaseModel):
        reply: str = Field(min_length=1, max_length=2000)

    call = _small_call_context()
    try:
        result = llm.complete_json(
            system=(
                f"{multilingual_system_instruction(detected)}\n"
                "Rewrite the assistant reply below so it sounds like a warm, natural human business "
                "advisor acknowledging what the user said and asking the single next question. "
                "Keep all factual details, saved numbers, warnings, and questions accurate."
            ),
            user=f"User just said: {user_text}\n\nCanonical assistant reply to express naturally:\n{canonical_reply}",
            schema=_NaturalOnboardingReply,
            schema_name="NaturalOnboardingReply",
            ctx=call,
        )
        out = result.data.reply.strip()
        script_ok = bool(out) if detected.romanized else has_script(out, detected.locale)
        if script_ok:
            _save_usage(call, user, workspace)
            return out, True
    except ProviderError:
        pass
    return canonical_reply, False


def _payload(conversation, user_message, reply, facts, state, workspace) -> dict[str, Any]:
    from apps.conversations.serializers import MessageSerializer

    return {
        "conversation_id": str(conversation.id),
        "user_message": MessageSerializer(user_message).data if user_message else None,
        "assistant_message": MessageSerializer(reply).data,
        "next_question": state.get("pending"),
        "progress": progress(facts, state),
        "onboarding_status": workspace.onboarding_status,
        "facts": facts,
    }


def money_value(value: Decimal | None) -> str | None:
    return None if value is None else str(value)
