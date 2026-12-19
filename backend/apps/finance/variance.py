"""Deterministic Plan-versus-Actual variance engine (R3)."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from django.conf import settings


def _d(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


def _q2(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def get_warning_threshold_pct() -> Decimal:
    raw = getattr(settings, "PLAN_ACTUAL_WARNING_THRESHOLD_PCT", 15)
    return Decimal(str(raw))


def calculate_plan_vs_actual(
    planned_value: Any,
    actual_value: Any,
    direction: str,
    lower_target: Any = None,
    upper_target: Any = None,
    threshold_pct: Any = None,
) -> dict[str, Any]:
    """Compute deterministic plan-vs-actual variance and >15% gap flags using Decimal."""
    threshold = _d(threshold_pct) if threshold_pct is not None else get_warning_threshold_pct()
    threshold_str = _q2(threshold)
    planned = _d(planned_value)
    actual = _d(actual_value)
    lower = _d(lower_target)
    upper = _d(upper_target)

    if actual is None:
        return {
            "planned_value": _q2(planned) if planned is not None else None,
            "actual_value": None,
            "variance_value": None,
            "variance_percentage": None,
            "direction": direction,
            "threshold_percentage": threshold_str,
            "status": "not_available",
            "flagged": False,
            "explanation": "No actual records are available for this month yet.",
        }

    if direction == "target_range":
        if lower is None or upper is None:
            return {
                "planned_value": _q2(planned) if planned is not None else None,
                "actual_value": _q2(actual),
                "variance_value": None,
                "variance_percentage": None,
                "direction": direction,
                "threshold_percentage": threshold_str,
                "status": "not_available",
                "flagged": False,
                "explanation": "Target range requires both lower_target and upper_target.",
            }
        if actual < lower:
            dist = lower - actual
            pct = (dist / lower * Decimal("100")) if lower > 0 else Decimal("0")
            status = "critical" if pct > Decimal("25") else "warning"
            return {
                "planned_value": f"{_q2(lower)} – {_q2(upper)}",
                "actual_value": _q2(actual),
                "variance_value": _q2(actual - lower),
                "variance_percentage": _q2(pct),
                "direction": direction,
                "threshold_percentage": threshold_str,
                "status": status,
                "flagged": True,
                "explanation": f"Actual ({_q2(actual)}) is below the lower target ({_q2(lower)}) by {_q2(dist)} ({_q2(pct)}%).",
            }
        if actual > upper:
            dist = actual - upper
            pct = (dist / upper * Decimal("100")) if upper > 0 else Decimal("0")
            status = "critical" if pct > Decimal("25") else "warning"
            return {
                "planned_value": f"{_q2(lower)} – {_q2(upper)}",
                "actual_value": _q2(actual),
                "variance_value": _q2(dist),
                "variance_percentage": _q2(pct),
                "direction": direction,
                "threshold_percentage": threshold_str,
                "status": status,
                "flagged": True,
                "explanation": f"Actual ({_q2(actual)}) is above the upper target ({_q2(upper)}) by {_q2(dist)} ({_q2(pct)}%).",
            }
        return {
            "planned_value": f"{_q2(lower)} – {_q2(upper)}",
            "actual_value": _q2(actual),
            "variance_value": "0.00",
            "variance_percentage": "0.00",
            "direction": direction,
            "threshold_percentage": threshold_str,
            "status": "on_track",
            "flagged": False,
            "explanation": f"Actual ({_q2(actual)}) is within the target range ({_q2(lower)} – {_q2(upper)}).",
        }

    if planned is None or planned == 0:
        return {
            "planned_value": _q2(planned) if planned is not None else None,
            "actual_value": _q2(actual),
            "variance_value": _q2(actual) if planned == 0 else None,
            "variance_percentage": None,
            "direction": direction,
            "threshold_percentage": threshold_str,
            "status": "not_available",
            "flagged": False,
            "explanation": "Planned value is zero or not set; percentage variance cannot be calculated.",
        }

    variance_value = actual - planned

    if direction == "lower_is_better":
        overspend_pct = ((actual - planned) / planned) * Decimal("100")
        flagged = overspend_pct > threshold
        if overspend_pct > Decimal("25"):
            status = "critical"
        elif flagged:
            status = "warning"
        else:
            status = "on_track"

        if overspend_pct > 0:
            explanation = (
                f"Actual ({_q2(actual)}) is {_q2(overspend_pct)}% above planned ({_q2(planned)})."
                + (f" Exceeds the {threshold_str}% threshold." if flagged else f" Within the {threshold_str}% threshold.")
            )
        else:
            explanation = f"Actual ({_q2(actual)}) is on or below the planned limit ({_q2(planned)})."

        return {
            "planned_value": _q2(planned),
            "actual_value": _q2(actual),
            "variance_value": _q2(variance_value),
            "variance_percentage": _q2(overspend_pct),
            "direction": direction,
            "threshold_percentage": threshold_str,
            "status": status,
            "flagged": flagged,
            "explanation": explanation,
        }

    # Default: higher_is_better
    gap_pct = ((planned - actual) / planned) * Decimal("100")
    flagged = gap_pct > threshold
    if gap_pct > Decimal("25"):
        status = "critical"
    elif flagged:
        status = "warning"
    else:
        status = "on_track"

    if gap_pct > 0:
        explanation = (
            f"Actual ({_q2(actual)}) is {_q2(gap_pct)}% below planned ({_q2(planned)})."
            + (f" Exceeds the {threshold_str}% threshold." if flagged else f" Within the {threshold_str}% threshold.")
        )
    else:
        explanation = f"Actual ({_q2(actual)}) meets or exceeds the planned target ({_q2(planned)})."

    return {
        "planned_value": _q2(planned),
        "actual_value": _q2(actual),
        "variance_value": _q2(variance_value),
        "variance_percentage": _q2(gap_pct),
        "direction": direction,
        "threshold_percentage": threshold_str,
        "status": status,
        "flagged": flagged,
        "explanation": explanation,
    }
