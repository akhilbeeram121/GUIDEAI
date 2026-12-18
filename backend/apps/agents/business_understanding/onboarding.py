"""Deterministic onboarding engine: question selection and fact merging (FR-002, FR-003, FR-005).

Guarantees:
* The six question groups are asked in order, skipping facts already known.
* A question key is never asked twice (except when the user explicitly goes back).
* Unknown answers are stored as ``unknown`` and are not asked again.
* Conflicting values are surfaced as a question instead of silently overwritten.
* Explicit corrections and answers to the pending question override earlier values.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from django.utils import timezone

from apps.agents.business_understanding.extractor import ExtractionResult
from apps.businesses.profile_schema import (
    CORE_FIELDS,
    FIELD_MAP,
    GROUP_KEYS,
    GROUPS,
    FactValidationError,
    fact_value,
    is_answered,
    is_known,
    make_fact,
    normalise_value,
)
from apps.businesses.questions import FIELD_QUESTIONS, GROUP_QUESTIONS, UNIT_COST_QUESTION, QuestionDef, options_for

PHYSICAL_PREMISES = {"available", "not_yet"}


def _activity(facts: dict[str, Any]) -> str | None:
    return fact_value(facts, "activity.primary")


FOLLOWUP_RULES: list[tuple[str, Callable[[dict[str, Any]], bool]]] = [
    ("business_models", lambda f: is_answered(f, "target_customers")),
    ("revenue_models", lambda f: is_known(f, "activity.primary")),
    (
        "premises.size_sqft",
        lambda f: fact_value(f, "premises.status") in PHYSICAL_PREMISES
        and _activity(f) in {"food", "retail", "manufacturing", "services"},
    ),
    (
        "equipment",
        lambda f: _activity(f) in {"food", "manufacturing"}
        and fact_value(f, "premises.status") in {"available", "not_yet", "home_based"},
    ),
    ("capacity", lambda f: _activity(f) in {"food", "manufacturing"}),
    (
        "opening_hours",
        lambda f: fact_value(f, "premises.status") in PHYSICAL_PREMISES and _activity(f) in {"food", "retail", "services"},
    ),
    ("performance.sales_trend", lambda f: fact_value(f, "stage") in {"new", "existing", "expanding"}),
    ("performance.monthly_sales", lambda f: fact_value(f, "stage") in {"new", "existing", "expanding"}),
    ("performance.issue", lambda f: fact_value(f, "performance.sales_trend") == "declining"),
]


def question_payload(qdef: QuestionDef, facts: dict[str, Any], workspace_currency: str = "INR", *, correction: bool = False) -> dict[str, Any]:
    city = fact_value(facts, "location.city") or "your city"
    options = options_for(qdef.options_field)
    if qdef.options_field == "budget.currency":
        options.sort(key=lambda o: 0 if o["value"] == workspace_currency else 1)
        options = options[:5]
    return {
        "key": qdef.key,
        "text": qdef.text.replace("{city}", city),
        "why": qdef.why,
        "fields": list(qdef.fields),
        "group": qdef.group,
        "input_hint": qdef.input_hint,
        "options": options,
        "options_field": qdef.options_field,
        "multi": qdef.multi,
        "allow_unknown": True,
        "correction": correction,
    }


def conflict_payload(conflict: dict[str, Any]) -> dict[str, Any]:
    field_def = FIELD_MAP[conflict["key"]]
    values = [conflict["existing"]] + [v for v in conflict["proposed"] if v != conflict["existing"]]
    options = [{"value": str(v), "label": str(v)} for v in values if v is not None]
    return {
        "key": f"conflict:{conflict['id']}",
        "text": f"I have two different values for {field_def.label.lower()}: "
        + " and ".join(str(v) for v in values if v is not None)
        + ". Which one is current?",
        "why": "Conflicting facts would make the analysis unreliable, so I need you to choose.",
        "fields": [conflict["key"]],
        "group": field_def.group,
        "input_hint": "Pick one value or type the correct one.",
        "options": options,
        "options_field": None,
        "multi": False,
        "allow_unknown": True,
        "conflict_id": conflict["id"],
        "correction": True,
    }


def next_question(
    facts: dict[str, Any], state: dict[str, Any], *, workspace_currency: str = "INR", has_unit_costs: bool = False
) -> dict[str, Any] | None:
    asked = set(state.get("asked", []))
    for conflict in state.get("conflicts", []):
        if not conflict.get("resolved"):
            return conflict_payload(conflict)
    for group in GROUP_KEYS:
        core = [k for k in CORE_FIELDS if FIELD_MAP[k].group == group]
        missing = [k for k in core if not is_answered(facts, k)]
        if not missing:
            continue
        group_q = GROUP_QUESTIONS[group]
        if group_q.key not in asked:
            return question_payload(group_q, facts, workspace_currency)
        for key in missing:
            field_q = FIELD_QUESTIONS.get(key)
            if field_q and field_q.key not in asked:
                return question_payload(field_q, facts, workspace_currency)
    for key, condition in FOLLOWUP_RULES:
        if is_answered(facts, key):
            continue
        field_q = FIELD_QUESTIONS.get(key)
        if field_q is None or field_q.key in asked:
            continue
        if condition(facts):
            return question_payload(field_q, facts, workspace_currency)
    if (
        not has_unit_costs
        and UNIT_COST_QUESTION.key not in asked
        and _activity(facts) in {"food", "retail", "manufacturing", "wholesale", "distribution"}
        and is_known(facts, "products")
    ):
        return question_payload(UNIT_COST_QUESTION, facts, workspace_currency)
    return None


def progress(facts: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    groups = []
    completed = 0
    asked = set(state.get("asked", []))
    for key, label in GROUPS:
        core = [k for k in CORE_FIELDS if FIELD_MAP[k].group == key]
        answered = sum(1 for k in core if is_answered(facts, k))
        if answered == len(core):
            status = "complete"
            completed += 1
        elif answered or GROUP_QUESTIONS[key].key in asked:
            status = "partial"
        else:
            status = "pending"
        groups.append({"key": key, "label": label, "status": status, "answered": answered, "total": len(core)})
    return {"groups": groups, "completed": completed, "total": len(GROUPS), "percent": round(completed / len(GROUPS) * 100)}


@dataclass
class MergeOutcome:
    changes: list[dict[str, Any]] = field(default_factory=list)
    new_conflicts: list[dict[str, Any]] = field(default_factory=list)
    resolved_conflicts: list[str] = field(default_factory=list)
    rejected: list[dict[str, str]] = field(default_factory=list)
    unknown_marked: list[str] = field(default_factory=list)


def _equal(a: Any, b: Any) -> bool:
    if isinstance(a, list) and isinstance(b, list):
        return [str(x).lower() for x in a] == [str(x).lower() for x in b]
    return str(a).strip().lower() == str(b).strip().lower()


def _set(facts: dict[str, Any], key: str, value: Any, outcome: MergeOutcome, **fact_kwargs: Any) -> None:
    previous = facts.get(key)
    facts[key] = make_fact(value, **fact_kwargs)
    outcome.changes.append(
        {
            "key": key,
            "label": FIELD_MAP[key].label,
            "previous": previous.get("value") if previous else None,
            "value": value,
            "status": facts[key]["status"],
        }
    )


def merge_answer(
    facts: dict[str, Any],
    state: dict[str, Any],
    *,
    extraction: ExtractionResult,
    message_id: str,
    structured: dict[str, Any] | None = None,
    action: str | None = None,
) -> MergeOutcome:
    """Apply one user turn to the facts map. Mutates ``facts`` and ``state``."""
    outcome = MergeOutcome()
    pending = state.get("pending") or {}
    pending_fields = list(pending.get("fields") or [])
    correction_mode = bool(pending.get("correction"))

    # 1. Conflict resolution.
    conflict_id = pending.get("conflict_id")
    if conflict_id:
        conflict = next((c for c in state.get("conflicts", []) if c["id"] == conflict_id), None)
        if conflict is not None:
            chosen = None
            if structured and structured.get("value") is not None:
                chosen = structured["value"]
            elif extraction.get(conflict["key"]) is not None:
                chosen = extraction.get(conflict["key"]).value
            elif action == "unknown" or extraction.unknown_keys:
                chosen = None
            if chosen is not None or action == "unknown" or extraction.unknown_keys:
                if chosen is None:
                    _set(facts, conflict["key"], None, outcome, status="unknown", source="conversation", method="conflict_resolution", message_id=message_id)
                else:
                    try:
                        value = normalise_value(conflict["key"], chosen)
                        _set(facts, conflict["key"], value, outcome, source="conversation", method="conflict_resolution", message_id=message_id, quote=str(chosen))
                    except FactValidationError as exc:
                        outcome.rejected.append({"key": exc.key, "message": exc.message})
                        return outcome
                conflict["resolved"] = True
                outcome.resolved_conflicts.append(conflict_id)
        return outcome

    # 2. Explicit unknown / skip.
    if action in {"unknown", "skip"} or extraction.unknown_keys:
        for key in pending_fields:
            if not is_known(facts, key):
                facts[key] = make_fact(None, status="unknown", source="conversation", method="user_unknown", message_id=message_id)
                outcome.unknown_marked.append(key)
        if not structured:
            return outcome

    for key in extraction.explicit_none_keys:
        facts[key] = make_fact([], source="conversation", method="user_none", message_id=message_id, quote="none")
        outcome.changes.append({"key": key, "label": FIELD_MAP[key].label, "previous": None, "value": [], "status": "known"})

    # 3. Structured quick-reply answer.
    if structured and structured.get("field") in FIELD_MAP:
        key = structured["field"]
        try:
            value = normalise_value(key, structured.get("value"))
            if value is not None:
                _set(facts, key, value, outcome, source="conversation", method="quick_reply", message_id=message_id, quote=str(structured.get("value")))
        except FactValidationError as exc:
            outcome.rejected.append({"key": exc.key, "message": exc.message})

    # 4. Extracted candidates.
    for candidate in extraction.candidates:
        if candidate.key not in FIELD_MAP:
            continue
        if structured and structured.get("field") == candidate.key:
            continue
        try:
            value = normalise_value(candidate.key, candidate.value)
        except FactValidationError as exc:
            outcome.rejected.append({"key": exc.key, "message": exc.message})
            continue
        if value is None:
            continue
        existing = facts.get(candidate.key)
        override = extraction.is_correction or correction_mode or candidate.key in pending_fields
        kwargs = dict(
            source="conversation",
            method=candidate.method,
            message_id=message_id,
            quote=candidate.quote,
            confidence=candidate.confidence,
        )
        if not existing or existing.get("status") != "known" or existing.get("value") in (None, "", []):
            _set(facts, candidate.key, value, outcome, **kwargs)
            continue
        if _equal(existing.get("value"), value):
            continue
        kind = FIELD_MAP[candidate.key].kind
        if kind in {"list", "multi_enum"} and not override:
            merged = list(existing["value"]) + [v for v in value if str(v).lower() not in {str(x).lower() for x in existing["value"]}]
            if merged != existing["value"]:
                _set(facts, candidate.key, merged, outcome, **kwargs)
            continue
        if override and existing.get("source") != "correction":
            _set(facts, candidate.key, value, outcome, **kwargs)
            continue
        if override and extraction.is_correction:
            _set(facts, candidate.key, value, outcome, **kwargs)
            continue
        if candidate.key in {"activity.detail", "description", "location.country"}:
            # Low-impact descriptive fields: keep the earlier user statement.
            continue
        conflict = {
            "id": uuid.uuid4().hex[:10],
            "key": candidate.key,
            "existing": existing.get("value"),
            "proposed": [value],
            "quote": candidate.quote,
            "resolved": False,
            "created_at": timezone.now().isoformat(),
        }
        state.setdefault("conflicts", []).append(conflict)
        outcome.new_conflicts.append(conflict)

    # 5. Conflicting values within the same message.
    for raw in extraction.conflicts:
        key = raw.get("key")
        if key not in FIELD_MAP:
            continue
        values = []
        for value in raw.get("values", []):
            try:
                values.append(normalise_value(key, value))
            except FactValidationError:
                continue
        if len(values) < 2:
            continue
        existing = fact_value(facts, key)
        conflict = {
            "id": uuid.uuid4().hex[:10],
            "key": key,
            "existing": existing if existing is not None else values[0],
            "proposed": values if existing is not None else values[1:],
            "quote": raw.get("quote", ""),
            "resolved": False,
            "created_at": timezone.now().isoformat(),
        }
        state.setdefault("conflicts", []).append(conflict)
        outcome.new_conflicts.append(conflict)
    return outcome


def mark_asked(state: dict[str, Any], question: dict[str, Any] | None) -> None:
    state["pending"] = question
    if question is None:
        return
    asked = state.setdefault("asked", [])
    if question["key"] not in asked:
        asked.append(question["key"])
    history = state.setdefault("history", [])
    if not history or history[-1] != question["key"]:
        history.append(question["key"])


def previous_question(state: dict[str, Any], facts: dict[str, Any], workspace_currency: str) -> dict[str, Any] | None:
    """Return the question before the pending one, marked as a correction (edit/back control)."""
    history = list(state.get("history", []))
    pending_key = (state.get("pending") or {}).get("key")
    if pending_key and history and history[-1] == pending_key:
        history = history[:-1]
    while history:
        key = history.pop()
        qdef = _lookup_question(key)
        if qdef is not None:
            state["history"] = history
            return question_payload(qdef, facts, workspace_currency, correction=True)
    return None


def _lookup_question(key: str) -> QuestionDef | None:
    for qdef in list(GROUP_QUESTIONS.values()) + list(FIELD_QUESTIONS.values()) + [UNIT_COST_QUESTION]:
        if qdef.key == key:
            return qdef
    return None
