"""Roadmap versioning, plan application, diffs and dependency validation (FR-012, FR-015, FR-017)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from apps.agents.strategy_roadmap.planner import find_cycle
from apps.tasks.models import BusinessTask, RoadmapVersion

DIFF_FIELDS = ("title", "priority", "phase", "due_start_day", "due_end_day", "success_criteria")


def current_approved(workspace) -> RoadmapVersion | None:
    return workspace.roadmap_versions.filter(status=RoadmapVersion.Status.APPROVED).order_by("-version").first()


def roadmap_day(version: RoadmapVersion | None, today: date) -> int | None:
    if version is None or version.start_date is None:
        return None
    return max(1, (today - version.start_date).days + 1)


def task_to_dict(task: BusinessTask) -> dict[str, Any]:
    return {
        "id": str(task.id),
        "spec_key": task.spec_key,
        "title": task.title,
        "status": task.status,
        "priority": task.priority,
        "phase": task.phase,
        "due_start_day": task.due_start_day,
        "due_end_day": task.due_end_day,
        "blocked_reason": task.blocked_reason,
        "origin": task.origin,
    }


def create_version(workspace, *, plan: dict[str, Any], run=None, execution=None, is_demo: bool = False, rationale: str = "") -> RoadmapVersion:
    for _ in range(3):
        try:
            with transaction.atomic():
                number = (workspace.roadmap_versions.aggregate(m=Max("version"))["m"] or 0) + 1
                return RoadmapVersion.objects.create(
                    workspace=workspace,
                    version=number,
                    status=RoadmapVersion.Status.PROPOSED,
                    source_run=run,
                    source_execution=execution,
                    plan=plan,
                    rationale=rationale,
                    is_demo=is_demo,
                )
        except IntegrityError:
            continue
    raise RuntimeError("Could not allocate a roadmap version number.")


def diff_plan(workspace, plan: dict[str, Any]) -> dict[str, Any]:
    current = {t.spec_key: t for t in workspace.tasks.filter(origin=BusinessTask.Origin.ROADMAP).exclude(spec_key="")}
    proposed = {t["spec_key"]: t for t in plan.get("tasks", [])}
    added, changed, unchanged, preserved = [], [], 0, []
    for key, spec in proposed.items():
        existing = current.get(key)
        if existing is None:
            added.append({"spec_key": key, "title": spec["title"], "phase": spec["phase"], "priority": spec["priority"]})
            continue
        if existing.status == BusinessTask.Status.COMPLETED:
            preserved.append({"spec_key": key, "title": existing.title})
            continue
        changes = {}
        for field_name in DIFF_FIELDS:
            old = getattr(existing, field_name)
            new = spec.get(field_name)
            if str(old) != str(new):
                changes[field_name] = [old, new]
        if changes:
            changed.append({"spec_key": key, "task_id": str(existing.id), "title": existing.title, "changes": changes})
        else:
            unchanged += 1
    removed = [
        {"spec_key": key, "task_id": str(task.id), "title": task.title, "status": task.status}
        for key, task in current.items()
        if key not in proposed and task.status not in {BusinessTask.Status.COMPLETED, BusinessTask.Status.CANCELLED}
    ]
    for key, task in current.items():
        if task.status == BusinessTask.Status.COMPLETED and key not in proposed:
            preserved.append({"spec_key": key, "title": task.title})
    return {"added": added, "changed": changed, "removed": removed, "unchanged": unchanged, "preserved_completed": preserved}


def has_progress(workspace, version: RoadmapVersion) -> bool:
    """True when the owner has started, blocked, completed or cancelled any task of this version."""
    return workspace.tasks.filter(roadmap_version=version).exclude(status=BusinessTask.Status.NOT_STARTED).exists()


@transaction.atomic
def approve_version(version: RoadmapVersion, user=None, note: str = "") -> RoadmapVersion:
    workspace = version.workspace
    if version.status != RoadmapVersion.Status.PROPOSED:
        raise ValueError("Only proposed roadmap versions can be approved.")
    previous = current_approved(workspace)
    today = timezone.localdate()
    version.start_date = previous.start_date if previous and previous.start_date else today
    _apply_plan(workspace, version)
    if previous:
        previous.status = RoadmapVersion.Status.SUPERSEDED
        previous.save(update_fields=["status"])
    version.status = RoadmapVersion.Status.APPROVED
    version.decided_at = timezone.now()
    version.decided_by = user
    version.decision_note = note
    version.save(update_fields=["status", "decided_at", "decided_by", "decision_note", "start_date"])
    return version


@transaction.atomic
def reject_version(version: RoadmapVersion, user=None, note: str = "") -> RoadmapVersion:
    if version.status != RoadmapVersion.Status.PROPOSED:
        raise ValueError("Only proposed roadmap versions can be rejected.")
    version.status = RoadmapVersion.Status.REJECTED
    version.decided_at = timezone.now()
    version.decided_by = user
    version.decision_note = note
    version.save(update_fields=["status", "decided_at", "decided_by", "decision_note"])
    return version


def _apply_plan(workspace, version: RoadmapVersion) -> None:
    plan = version.plan
    existing = {t.spec_key: t for t in workspace.tasks.filter(origin=BusinessTask.Origin.ROADMAP).exclude(spec_key="")}
    temp_to_task: dict[str, BusinessTask] = {}
    start = version.start_date or timezone.localdate()
    for order, spec in enumerate(plan.get("tasks", [])):
        task = existing.get(spec["spec_key"])
        if task is not None and task.status == BusinessTask.Status.COMPLETED:
            temp_to_task[spec["temp_id"]] = task
            continue
        fields = {
            "title": spec["title"],
            "description": spec.get("description", ""),
            "rationale": spec["rationale"],
            "priority": spec["priority"],
            "priority_reason": spec.get("priority_reason", ""),
            "phase": spec["phase"],
            "due_start_day": spec["due_start_day"],
            "due_end_day": spec["due_end_day"],
            "due_date": start + timedelta(days=spec["due_end_day"] - 1),
            "effort": spec.get("effort", ""),
            "success_criteria": spec["success_criteria"],
            "source_refs": spec.get("source_refs", []),
            "roadmap_version": version,
            "order": order,
        }
        if task is None:
            task = BusinessTask.objects.create(workspace=workspace, spec_key=spec["spec_key"], origin=BusinessTask.Origin.ROADMAP, **fields)
        else:
            for key, value in fields.items():
                setattr(task, key, value)
            if task.status == BusinessTask.Status.CANCELLED:
                task.status = BusinessTask.Status.NOT_STARTED
            task.save()
        temp_to_task[spec["temp_id"]] = task
    for spec in plan.get("tasks", []):
        task = temp_to_task.get(spec["temp_id"])
        if task is None or task.status == BusinessTask.Status.COMPLETED:
            continue
        task.dependencies.set([temp_to_task[d] for d in spec.get("dependencies", []) if d in temp_to_task])
    planned_keys = {spec["spec_key"] for spec in plan.get("tasks", [])}
    for key, task in existing.items():
        if key not in planned_keys and task.status not in {BusinessTask.Status.COMPLETED, BusinessTask.Status.CANCELLED}:
            task.status = BusinessTask.Status.CANCELLED
            task.notes = (task.notes + f"\nRemoved in roadmap version {version.version}.").strip()
            task.save(update_fields=["status", "notes", "updated_at"])


def creates_cycle(task: BusinessTask, dependency_ids: list[str]) -> bool:
    graph: dict[str, list[str]] = {}
    for item in BusinessTask.objects.filter(workspace=task.workspace).prefetch_related("dependencies"):
        graph[str(item.id)] = [str(d.id) for d in item.dependencies.all()]
    graph[str(task.id)] = [str(d) for d in dependency_ids]
    return bool(find_cycle(graph))
