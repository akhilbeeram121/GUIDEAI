from __future__ import annotations

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from apps.accounts.audit_service import record_audit
from apps.accounts.models import AuditLog
from apps.agents.orchestrator import request_roadmap_revision
from apps.analytics.events import track
from apps.businesses.services import latest_version
from apps.common.envelope import envelope
from apps.common.exceptions import Conflict
from apps.common.scoping import WorkspaceScopedMixin, owned
from apps.tasks.models import BusinessTask, RoadmapVersion
from apps.tasks.services import approve_version, creates_cycle, current_approved, diff_plan, reject_version, roadmap_day


class TaskSerializer(serializers.ModelSerializer):
    dependencies = serializers.SerializerMethodField()
    dependents = serializers.SerializerMethodField()

    class Meta:
        model = BusinessTask
        fields = [
            "id", "spec_key", "title", "description", "rationale", "priority", "priority_reason", "status", "blocked_reason", "phase",
            "due_start_day", "due_end_day", "due_date", "effort", "success_criteria", "source_refs", "notes", "origin", "order",
            "dependencies", "dependents", "roadmap_version", "created_at", "updated_at", "started_at", "completed_at",
        ]

    def get_dependencies(self, obj) -> list[dict]:
        return [{"id": str(d.id), "title": d.title, "status": d.status} for d in obj.dependencies.all()]

    def get_dependents(self, obj) -> list[dict]:
        return [{"id": str(d.id), "title": d.title, "status": d.status} for d in obj.dependents.all()]


class TaskWriteSerializer(serializers.Serializer):
    title = serializers.CharField(min_length=3, max_length=200, required=False)
    description = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    rationale = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    priority = serializers.ChoiceField(choices=BusinessTask.Priority.choices, required=False)
    priority_reason = serializers.CharField(max_length=300, required=False, allow_blank=True)
    status = serializers.ChoiceField(choices=BusinessTask.Status.choices, required=False)
    blocked_reason = serializers.CharField(max_length=500, required=False, allow_blank=True)
    phase = serializers.ChoiceField(choices=BusinessTask.Phase.choices, required=False)
    due_start_day = serializers.IntegerField(min_value=1, max_value=365, required=False, allow_null=True)
    due_end_day = serializers.IntegerField(min_value=1, max_value=365, required=False, allow_null=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    effort = serializers.CharField(max_length=120, required=False, allow_blank=True)
    success_criteria = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    notes = serializers.CharField(max_length=4000, required=False, allow_blank=True)
    dependency_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=20)

    def validate(self, attrs):
        start = attrs.get("due_start_day")
        end = attrs.get("due_end_day")
        if start and end and end < start:
            raise serializers.ValidationError({"due_end_day": ["The end of the due window must not be before its start."]})
        return attrs


def _apply(task: BusinessTask, data: dict, request) -> BusinessTask:
    workspace = task.workspace
    previous_status = task.status
    for field in ("title", "description", "rationale", "priority", "priority_reason", "phase", "due_start_day", "due_end_day", "due_date", "effort", "success_criteria", "notes", "blocked_reason"):
        if field in data:
            setattr(task, field, data[field])
    if "status" in data:
        new_status = data["status"]
        if new_status == BusinessTask.Status.BLOCKED and not (data.get("blocked_reason") or task.blocked_reason).strip():
            raise ValidationError({"blocked_reason": ["Explain what is blocking this task."]})
        if new_status != BusinessTask.Status.BLOCKED and "blocked_reason" not in data:
            task.blocked_reason = ""
        if new_status == BusinessTask.Status.IN_PROGRESS and not task.started_at:
            task.started_at = timezone.now()
        if new_status == BusinessTask.Status.COMPLETED:
            task.completed_at = timezone.now()
        elif previous_status == BusinessTask.Status.COMPLETED:
            task.completed_at = None
        task.status = new_status
    if "dependency_ids" in data:
        ids = [str(i) for i in data["dependency_ids"]]
        if str(task.id) in ids:
            raise ValidationError({"dependency_ids": ["A task cannot depend on itself."]})
        found = list(BusinessTask.objects.filter(workspace=workspace, id__in=ids))
        if len(found) != len(set(ids)):
            raise ValidationError({"dependency_ids": ["Dependencies must be tasks of the same business."]})
        if task.pk and creates_cycle(task, ids):
            raise ValidationError({"dependency_ids": ["This would create a circular dependency."]})
    task.save()
    if "dependency_ids" in data:
        task.dependencies.set(found)
    event = {"in_progress": "task_started", "blocked": "task_blocked", "completed": "task_completed"}.get(task.status)
    if event and task.status != previous_status:
        track(event, user=request.user, workspace=workspace)
    return task


class TaskListView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=TaskSerializer(many=True), summary="List tasks (FR-015)")
    def get(self, request, business_id):
        qs = BusinessTask.objects.filter(workspace=self.get_workspace()).prefetch_related("dependencies", "dependents")
        params = request.query_params
        if params.get("status"):
            qs = qs.filter(status__in=params["status"].split(","))
        if params.get("phase"):
            qs = qs.filter(phase=params["phase"])
        if params.get("include_cancelled") != "true" and not params.get("status"):
            qs = qs.exclude(status=BusinessTask.Status.CANCELLED)
        return envelope(TaskSerializer(qs, many=True).data)

    @extend_schema(request=TaskWriteSerializer, responses=TaskSerializer, summary="Create a task")
    def post(self, request, business_id):
        workspace = self.get_workspace()
        serializer = TaskWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if not data.get("title"):
            raise ValidationError({"title": ["A task needs a title."]})
        task = BusinessTask(workspace=workspace, origin=BusinessTask.Origin.USER, title=data["title"], source_refs=[{"type": "user_instruction", "id": "manual", "label": "Created by you"}])
        task.save()
        try:
            _apply(task, data, request)
        except ValidationError:
            task.delete()
            raise
        track("task_created", user=request.user, workspace=workspace)
        return envelope(TaskSerializer(task).data, status=status.HTTP_201_CREATED)


class TaskDetailView(APIView):
    @extend_schema(responses=TaskSerializer, summary="One task")
    def get(self, request, task_id):
        return envelope(TaskSerializer(owned(BusinessTask, request, task_id, require_tasks=True)).data)

    @extend_schema(request=TaskWriteSerializer, responses=TaskSerializer, summary="Update status, due window, notes or dependencies")
    def patch(self, request, task_id):
        task = owned(BusinessTask, request, task_id, require_tasks=True)
        serializer = TaskWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        _apply(task, serializer.validated_data, request)
        task.refresh_from_db()
        record_audit(
            "task.updated",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="task",
            target_id=task.id,
            workspace=task.workspace,
            request=request,
            metadata={"status": task.status},
        )
        return envelope(TaskSerializer(task).data)

    @extend_schema(summary="Delete a task you created (roadmap tasks are cancelled instead)")
    def delete(self, request, task_id):
        task = owned(BusinessTask, request, task_id)
        if task.origin == BusinessTask.Origin.ROADMAP:
            task.status = BusinessTask.Status.CANCELLED
            task.save(update_fields=["status", "updated_at"])
            return envelope({"cancelled": True})
        task.delete()
        return envelope({"deleted": True})


class RoadmapVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = RoadmapVersion
        fields = ["id", "version", "status", "plan", "rationale", "diff", "start_date", "is_demo", "created_at", "decided_at", "decision_note", "source_run"]


class RoadmapView(WorkspaceScopedMixin, APIView):
    @extend_schema(summary="Current approved roadmap with tasks, plus pending proposals")
    def get(self, request, business_id):
        workspace = self.get_workspace()
        approved = current_approved(workspace)
        proposals = workspace.roadmap_versions.filter(status=RoadmapVersion.Status.PROPOSED)
        tasks = BusinessTask.objects.filter(workspace=workspace).exclude(status=BusinessTask.Status.CANCELLED).prefetch_related("dependencies", "dependents")
        today = timezone.localdate()
        return envelope(
            {
                "current": RoadmapVersionSerializer(approved).data if approved else None,
                "day": roadmap_day(approved, today),
                "tasks": TaskSerializer(tasks, many=True).data,
                "proposals": RoadmapVersionSerializer(proposals, many=True).data,
            }
        )


class RoadmapVersionListView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=RoadmapVersionSerializer(many=True), summary="All roadmap versions")
    def get(self, request, business_id):
        return envelope(RoadmapVersionSerializer(self.get_workspace().roadmap_versions.all(), many=True).data)


class RoadmapRevisionView(WorkspaceScopedMixin, APIView):
    @extend_schema(summary="Request a revised plan (FR-017). The proposal must be approved before it changes tasks.")
    def post(self, request, business_id):
        workspace = self.get_workspace()
        version = latest_version(workspace)
        if version is None:
            raise ValidationError({"profile": ["Confirm the business profile first."]})
        if workspace.roadmap_versions.filter(status=RoadmapVersion.Status.PROPOSED).exists():
            raise Conflict("A proposed revision is already waiting for your decision.")
        note = str(request.data.get("note", ""))[:500]
        run = request_roadmap_revision(workspace, request.user, version, note)
        return envelope({"run_id": str(run.id), "status": run.status}, status=status.HTTP_202_ACCEPTED)


class RoadmapVersionDetailView(APIView):
    @extend_schema(responses=RoadmapVersionSerializer, summary="One roadmap version")
    def get(self, request, version_id):
        version = owned(RoadmapVersion, request, version_id)
        data = RoadmapVersionSerializer(version).data
        if version.status == RoadmapVersion.Status.PROPOSED:
            data["diff"] = diff_plan(version.workspace, version.plan)
        return envelope(data)


class RoadmapDecisionView(APIView):
    decision = "approve"

    @extend_schema(summary="Approve or reject a proposed roadmap version")
    def post(self, request, version_id):
        version = get_object_or_404(RoadmapVersion, id=version_id, workspace__owner=request.user)
        note = str(request.data.get("note", ""))[:500]
        try:
            if self.decision == "approve":
                approve_version(version, request.user, note)
                track("roadmap_approved", user=request.user, workspace=version.workspace, version=version.version)
            else:
                reject_version(version, request.user, note)
                track("roadmap_rejected", user=request.user, workspace=version.workspace, version=version.version)
        except ValueError as exc:
            raise Conflict(str(exc))
        version.refresh_from_db()
        return envelope(RoadmapVersionSerializer(version).data)
