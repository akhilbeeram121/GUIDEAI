"""Account data export and deletion (PRD §21, §27.4 step 5)."""

from __future__ import annotations

from typing import Any

from django.contrib.sessions.models import Session
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.forms.models import model_to_dict
from django.utils import timezone

from apps.accounts.models import User


def _rows(queryset, exclude: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    rows = []
    for obj in queryset:
        data = model_to_dict(obj, exclude=list(exclude))
        data["id"] = str(obj.pk)
        for field in ("created_at", "updated_at", "accessed_at", "confirmed_at", "finished_at", "started_at", "recorded_at", "calculated_at"):
            if hasattr(obj, field):
                data[field] = getattr(obj, field)
        rows.append(data)
    return rows


def export_account(user: User) -> dict[str, Any]:
    from apps.agents.models import AgentExecution, AnalysisRun
    from apps.conversations.models import Conversation, Message
    from apps.evidence.models import Competitor, MarketFinding, ResearchEvidence
    from apps.finance.models import CashBook, FinancialAssumption, FinancialRecord, ProgressRecord
    from apps.integrations.models import ImportBatch, IntegrationConnection
    from apps.notifications.models import Notification, NotificationPreference, Reminder
    from apps.reports.models import BusinessReport
    from apps.requirements.models import BusinessRequirement
    from apps.tasks.models import BusinessTask, RoadmapVersion

    businesses = []
    for workspace in user.workspaces.all().select_related("profile"):
        businesses.append(
            {
                "workspace": {
                    "id": str(workspace.id),
                    "name": workspace.name,
                    "currency": workspace.currency,
                    "locale": workspace.locale,
                    "timezone": workspace.timezone,
                    "created_at": workspace.created_at,
                },
                "profile_facts": workspace.profile.facts,
                "profile_versions": _rows(workspace.profile_versions.all(), exclude=("workspace", "confirmed_by")),
                "conversations": [
                    {
                        "id": str(c.id),
                        "kind": c.kind,
                        "title": c.title,
                        "created_at": c.created_at,
                        "messages": _rows(Message.objects.filter(conversation=c), exclude=("conversation",)),
                    }
                    for c in Conversation.objects.filter(workspace=workspace)
                ],
                "analysis_runs": _rows(AnalysisRun.objects.filter(workspace=workspace), exclude=("workspace", "created_by", "profile_version")),
                "agent_executions": _rows(AgentExecution.objects.filter(workspace=workspace), exclude=("workspace", "run")),
                "evidence": _rows(ResearchEvidence.objects.filter(workspace=workspace), exclude=("workspace", "execution", "run")),
                "market_findings": _rows(MarketFinding.objects.filter(workspace=workspace), exclude=("workspace", "execution", "evidence")),
                "competitors": _rows(Competitor.objects.filter(workspace=workspace), exclude=("workspace", "evidence", "discovered_by")),
                "financial_assumptions": _rows(FinancialAssumption.objects.filter(workspace=workspace), exclude=("workspace",)),
                "financial_records": _rows(FinancialRecord.objects.filter(workspace=workspace), exclude=("workspace", "created_by")),
                "cash_book": _rows(CashBook.objects.filter(workspace=workspace), exclude=("workspace",)),
                "progress_records": _rows(ProgressRecord.objects.filter(workspace=workspace), exclude=("workspace",)),
                "requirements": _rows(BusinessRequirement.objects.filter(workspace=workspace), exclude=("workspace", "execution", "library_entry")),
                "roadmap_versions": _rows(RoadmapVersion.objects.filter(workspace=workspace), exclude=("workspace", "source_run", "source_execution", "decided_by")),
                "tasks": _rows(BusinessTask.objects.filter(workspace=workspace), exclude=("workspace", "roadmap_version", "dependencies")),
                "reports": _rows(BusinessReport.objects.filter(workspace=workspace), exclude=("workspace", "run", "profile_version")),
                "integrations": _rows(IntegrationConnection.objects.filter(workspace=workspace), exclude=("workspace", "credentials_encrypted", "created_by")),
                "import_batches": _rows(ImportBatch.objects.filter(workspace=workspace), exclude=("workspace", "connection", "created_by")),
                "reminders": _rows(Reminder.objects.filter(workspace=workspace), exclude=("workspace", "user", "task")),
                "notification_preferences": _rows(NotificationPreference.objects.filter(workspace=workspace), exclude=("workspace", "user")),
            }
        )
    return {
        "export_format": "guidai.account_export.v1",
        "exported_at": timezone.now(),
        "account": {"id": str(user.id), "email": user.email, "full_name": user.full_name, "created_at": user.created_at},
        "notifications": _rows(Notification.objects.filter(user=user), exclude=("user", "workspace", "reminder")),
        "businesses": businesses,
        "notes": "Integration credentials are never exported. Demo data is labelled with is_demo.",
    }


def export_json(user: User) -> str:
    import json

    return json.dumps(export_account(user), cls=DjangoJSONEncoder, ensure_ascii=False, indent=2)


def end_user_sessions(user: User) -> int:
    removed = 0
    for session in Session.objects.filter(expire_date__gte=timezone.now()):
        try:
            data = session.get_decoded()
        except Exception:  # noqa: BLE001 - corrupt sessions are simply removed
            data = {}
        if str(data.get("_auth_user_id")) == str(user.pk):
            session.delete()
            removed += 1
    return removed


@transaction.atomic
def delete_account(user: User) -> None:
    end_user_sessions(user)
    # Workspaces and all business-scoped records cascade from the user.
    user.delete()
