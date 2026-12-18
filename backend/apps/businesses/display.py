"""Human-readable rendering of profile facts for chat acknowledgements and reports."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from apps.businesses.profile_schema import FIELD_MAP
from apps.common.money import format_money


def display_value(key: str, value: Any, facts: dict[str, Any] | None = None) -> str:
    if value is None:
        return "unknown"
    field = FIELD_MAP.get(key)
    if field is None:
        return str(value)
    labels = dict(field.options)
    if field.kind == "enum":
        return labels.get(value, str(value))
    if field.kind == "multi_enum":
        return ", ".join(labels.get(v, str(v)) for v in value) or "none"
    if field.kind == "list":
        return ", ".join(str(v) for v in value) or "none"
    if field.kind == "money":
        currency = "INR"
        if facts and facts.get("budget.currency", {}).get("value"):
            currency = facts["budget.currency"]["value"]
        try:
            return format_money(Decimal(str(value)), currency, places=0)
        except Exception:  # noqa: BLE001
            return str(value)
    return str(value)


def summarise_changes(changes: list[dict[str, Any]], facts: dict[str, Any]) -> str:
    parts = []
    for change in changes:
        if change["key"] == "description":
            continue
        parts.append(f"{change['label'].lower()}: {display_value(change['key'], change['value'], facts)}")
    return "; ".join(parts)
