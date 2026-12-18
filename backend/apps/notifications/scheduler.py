"""Time-zone-aware reminder scheduler (FR-020; PRD §27.5 step 1).

* Reminders fire at a local wall-clock time in the reminder's time zone.
* Each occurrence creates at most one notification (unique ``dedupe_key``), so
  running the scheduler twice at the same time produces one reminder.
* Disabled reminders and opted-out users produce nothing.
* Official requirement records older than the review interval are flagged.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.analytics.events import track
from apps.notifications.models import Notification, NotificationPreference, Reminder


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except Exception:  # noqa: BLE001
        return ZoneInfo("UTC")


def compute_next_fire(reminder: Reminder, after: datetime) -> datetime | None:
    tz = _zone(reminder.timezone)
    local_after = after.astimezone(tz)
    for offset in range(0, 8):
        day = local_after.date() + timedelta(days=offset)
        if reminder.weekdays and day.weekday() not in reminder.weekdays:
            continue
        local_dt = datetime.combine(day, reminder.local_time, tzinfo=tz)
        if local_dt > local_after:
            return local_dt.astimezone(UTC)
    return None


def schedule(reminder: Reminder, now: datetime | None = None) -> Reminder:
    now = now or timezone.now()
    reminder.next_fire_at = compute_next_fire(reminder, now - timedelta(seconds=1)) if reminder.enabled else None
    reminder.save(update_fields=["next_fire_at", "updated_at"])
    return reminder


def preference_for(user, workspace) -> NotificationPreference:
    pref, _ = NotificationPreference.objects.get_or_create(user=user, workspace=workspace, defaults={"timezone": workspace.timezone})
    return pref


def _task_digest(reminder: Reminder, occurrence: date) -> tuple[str, str, str] | None:
    from apps.tasks.models import BusinessTask
    from apps.tasks.services import current_approved, roadmap_day

    version = current_approved(reminder.workspace)
    day = roadmap_day(version, occurrence)
    open_tasks = BusinessTask.objects.filter(workspace=reminder.workspace).exclude(status__in=["completed", "cancelled"])
    due = []
    for task in open_tasks:
        if task.due_date and task.due_date <= occurrence + timedelta(days=6):
            due.append(task)
        elif day and task.due_start_day and task.due_end_day and task.due_start_day <= day + 6 and task.due_end_day >= day:
            due.append(task)
    if not due:
        return None
    titles = "; ".join(t.title for t in due[:5])
    return (f"{len(due)} task(s) due this week — {reminder.workspace.name}", f"Due or overdue: {titles}.", f"/app/b/{reminder.workspace_id}/tasks")


def _single_task(reminder: Reminder, occurrence: date) -> tuple[str, str, str] | None:
    task = reminder.task
    if task is None or task.status in {"completed", "cancelled"}:
        return None
    window = f" (days {task.due_start_day}–{task.due_end_day})" if task.due_start_day else ""
    return (f"Reminder: {task.title}", f"Status: {task.get_status_display()}{window}.", f"/app/b/{reminder.workspace_id}/tasks")


def _weekly_review(reminder: Reminder, occurrence: date) -> tuple[str, str, str] | None:
    from apps.tasks.models import BusinessTask

    open_count = BusinessTask.objects.filter(workspace=reminder.workspace).exclude(status__in=["completed", "cancelled"]).count()
    return (
        f"Weekly review — {reminder.workspace.name}",
        f"Compare actual sales and costs with your plan, and update {open_count} open task(s).",
        f"/app/b/{reminder.workspace_id}/performance",
    )


def _requirement_review(reminder: Reminder, occurrence: date) -> tuple[str, str, str] | None:
    stale = stale_requirements(reminder.workspace, occurrence)
    if not stale:
        return None
    names = "; ".join(f"{r.name} (verified {r.verified_at})" for r in stale[:5])
    return (
        f"Requirement records need review — {reminder.workspace.name}",
        f"These official records are older than {settings.GUIDAI['REQUIREMENTS']['STALE_AFTER_DAYS']} days: {names}. Re-verify before relying on them.",
        f"/app/b/{reminder.workspace_id}/requirements",
    )


BUILDERS = {
    Reminder.Kind.TASK_DIGEST: _task_digest,
    Reminder.Kind.TASK: _single_task,
    Reminder.Kind.WEEKLY_REVIEW: _weekly_review,
    Reminder.Kind.REQUIREMENT_REVIEW: _requirement_review,
}


def _allowed(reminder: Reminder, pref: NotificationPreference) -> bool:
    if not pref.in_app_enabled:
        return False
    if reminder.kind in {Reminder.Kind.TASK_DIGEST, Reminder.Kind.TASK}:
        return pref.task_reminders
    return pref.review_reminders


def stale_requirements(workspace, today: date):
    from apps.agents.models import AgentExecution
    from apps.requirements.models import BusinessRequirement

    execution = (
        AgentExecution.objects.filter(workspace=workspace, agent_key="business_requirements", is_current=True)
        .exclude(run=None)
        .order_by("-finished_at")
        .first()
    )
    if execution is None:
        return []
    cutoff = today - timedelta(days=settings.GUIDAI["REQUIREMENTS"]["STALE_AFTER_DAYS"])
    return list(BusinessRequirement.objects.filter(execution=execution, verified_at__lt=cutoff))


def flag_stale_requirements(today: date | None = None) -> int:
    from apps.requirements.models import BusinessRequirement

    today = today or timezone.localdate()
    cutoff = today - timedelta(days=settings.GUIDAI["REQUIREMENTS"]["STALE_AFTER_DAYS"])
    return BusinessRequirement.objects.filter(verified_at__lt=cutoff, is_stale=False).update(is_stale=True)


def dispatch_due(now: datetime | None = None) -> dict[str, Any]:
    now = now or timezone.now()
    due = list(Reminder.objects.filter(enabled=True, next_fire_at__isnull=False, next_fire_at__lte=now).select_related("workspace", "user", "task"))
    created = skipped = 0
    for reminder in due:
        occurrence_local = reminder.next_fire_at.astimezone(_zone(reminder.timezone))
        occurrence = occurrence_local.date()
        pref = preference_for(reminder.user, reminder.workspace)
        content = BUILDERS[reminder.kind](reminder, occurrence) if _allowed(reminder, pref) else None
        if content is not None:
            title, body, link = content
            try:
                with transaction.atomic():
                    _, was_created = Notification.objects.get_or_create(
                        dedupe_key=f"reminder:{reminder.id}:{occurrence.isoformat()}",
                        defaults={"user": reminder.user, "workspace": reminder.workspace, "reminder": reminder, "kind": reminder.kind, "title": title[:200], "body": body, "link": link},
                    )
            except IntegrityError:
                was_created = False
            if was_created:
                created += 1
                track("reminder_sent", user=reminder.user, workspace=reminder.workspace, kind=reminder.kind)
        else:
            skipped += 1
        reminder.last_fired_at = now
        reminder.next_fire_at = compute_next_fire(reminder, max(now, reminder.next_fire_at))
        reminder.save(update_fields=["last_fired_at", "next_fire_at", "updated_at"])
    flagged = flag_stale_requirements(timezone.localdate(now))
    return {"due": len(due), "created": created, "skipped": skipped, "stale_requirements_flagged": flagged, "ran_at": now.isoformat()}
