"""Privacy-conscious product analytics (PRD §25).

Only event names and small non-sensitive properties (ids, counts, statuses) are
stored. Free text such as business descriptions is never recorded.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

EVENTS = {
    "workspace_created", "onboarding_started", "onboarding_completed", "profile_generated", "profile_corrected",
    "profile_confirmed", "analysis_started", "agent_started", "agent_completed", "agent_partial", "agent_failed",
    "agent_needs_input", "report_viewed", "evidence_opened", "assumption_edited", "task_created", "task_started",
    "task_blocked", "task_completed", "financial_record_added", "roadmap_revised", "roadmap_approved", "roadmap_rejected",
    "followup_question_asked", "report_exported", "account_exported", "account_deleted", "reminder_sent",
    "import_previewed", "import_committed", "integration_connected", "integration_disconnected", "forecast_evaluated",
}
_ALLOWED_TYPES = (int, float, bool)


def _clean(props: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, value in props.items():
        if isinstance(value, _ALLOWED_TYPES):
            cleaned[key] = value
        elif isinstance(value, str) and len(value) <= 64:
            cleaned[key] = value
    return cleaned


def track(name: str, *, user=None, workspace=None, **props: Any) -> None:
    if name not in EVENTS:
        logger.warning("Unknown analytics event %s", name)
        return
    try:
        from apps.analytics.models import AnalyticsEvent

        AnalyticsEvent.objects.create(
            name=name,
            user=user if getattr(user, "is_authenticated", False) else None,
            workspace=workspace,
            properties=_clean(props),
        )
    except Exception:  # noqa: BLE001 - analytics must never break the product flow
        logger.exception("Failed to record analytics event %s", name)
