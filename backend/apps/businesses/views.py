from __future__ import annotations

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.views import APIView

from apps.accounts.audit_service import record_audit
from apps.accounts.models import AuditLog, MentorWorkspaceAccess
from apps.accounts.role_service import ROLE_ENTREPRENEUR, require_role
from apps.businesses.models import ProfileVersion, Workspace
from apps.businesses.profile_schema import GROUPS, field_catalog
from apps.businesses.serializers import (
    ProfileVersionSerializer,
    WorkspaceCreateSerializer,
    WorkspaceDetailSerializer,
    WorkspaceListSerializer,
    WorkspaceUpdateSerializer,
)
from apps.businesses.services import apply_corrections, confirm_profile, create_workspace, latest_version
from apps.common.envelope import envelope
from apps.common.scoping import WorkspaceScopedMixin


class ProfileSchemaView(APIView):
    @extend_schema(summary="Profile field catalogue (types, options and groups)")
    def get(self, request):
        return envelope({"groups": [{"key": k, "label": label} for k, label in GROUPS], "fields": field_catalog()})


class WorkspaceListView(APIView):
    @extend_schema(responses=WorkspaceListSerializer(many=True), summary="List your business workspaces")
    def get(self, request):
        shared_ids = MentorWorkspaceAccess.objects.filter(
            mentor=request.user, status=MentorWorkspaceAccess.Status.ACTIVE
        ).values_list("workspace_id", flat=True)
        qs = Workspace.objects.filter(Q(owner=request.user) | Q(id__in=shared_ids)).select_related("profile").distinct()
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return envelope(WorkspaceListSerializer(qs, many=True).data)

    @extend_schema(request=WorkspaceCreateSerializer, responses=WorkspaceDetailSerializer, summary="Create a business workspace (FR-001)")
    def post(self, request):
        require_role(request.user, ROLE_ENTREPRENEUR)
        serializer = WorkspaceCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        workspace = create_workspace(request.user, name=data["name"], currency=data["currency"], timezone_name=data["timezone"], locale=data["locale"])
        record_audit(
            "business.created",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="workspace",
            target_id=workspace.id,
            workspace=workspace,
            request=request,
        )
        return envelope(WorkspaceDetailSerializer(workspace).data, status=status.HTTP_201_CREATED)


class WorkspaceDetailView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=WorkspaceDetailSerializer, summary="Retrieve a workspace and its profile")
    def get(self, request, business_id):
        return envelope(WorkspaceDetailSerializer(self.get_workspace()).data)

    @extend_schema(request=WorkspaceUpdateSerializer, responses=WorkspaceDetailSerializer, summary="Update workspace settings or correct profile facts (FR-005)")
    def patch(self, request, business_id):
        workspace = self.get_workspace()
        serializer = WorkspaceUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        changed = []
        for field in ("name", "currency", "timezone", "locale", "status"):
            if field in data:
                setattr(workspace, field, data[field])
                changed.append(field)
        if changed:
            workspace.save(update_fields=changed + ["updated_at"])
        warnings = []
        if "facts" in data or "unknown" in data:
            changes = apply_corrections(workspace, values=data.get("facts", {}), unknown=data.get("unknown", []), user=request.user)
            if changes and latest_version(workspace):
                warnings.append("Profile changes are saved as a draft. Confirm them to create a new profile version; earlier reports are kept.")
        workspace.refresh_from_db()
        record_audit(
            "business.updated",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="workspace",
            target_id=workspace.id,
            workspace=workspace,
            request=request,
        )
        return envelope(WorkspaceDetailSerializer(workspace).data, warnings=warnings)

    @extend_schema(summary="Delete a workspace and all its data")
    def delete(self, request, business_id):
        workspace = self.get_workspace()
        wid = str(workspace.id)
        record_audit(
            "business.deleted",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="workspace",
            target_id=wid,
            request=request,
        )
        workspace.delete()
        return envelope({"deleted": True})


class ProfileConfirmView(WorkspaceScopedMixin, APIView):
    @extend_schema(request=None, responses=ProfileVersionSerializer, summary="Confirm the profile as a new immutable version")
    def post(self, request, business_id):
        version = confirm_profile(self.get_workspace(), request.user)
        return envelope(ProfileVersionSerializer(version).data, status=status.HTTP_201_CREATED)


class ProfileVersionListView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=ProfileVersionSerializer(many=True), summary="Profile version history")
    def get(self, request, business_id):
        return envelope(ProfileVersionSerializer(self.get_workspace().profile_versions.all(), many=True).data)


class ProfileVersionDetailView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=ProfileVersionSerializer, summary="One profile version")
    def get(self, request, business_id, version_id):
        version = get_object_or_404(ProfileVersion, id=version_id, workspace=self.get_workspace())
        return envelope(ProfileVersionSerializer(version).data)


class OverviewView(WorkspaceScopedMixin, APIView):
    @extend_schema(summary="Business overview: summary, latest insights, risks and next actions")
    def get(self, request, business_id):
        from apps.agents.models import AnalysisRun
        from apps.finance.models import FinancialRecord
        from apps.reports.models import BusinessReport
        from apps.tasks.models import BusinessTask
        from apps.tasks.services import current_approved, roadmap_day

        workspace = self.get_workspace()
        version = latest_version(workspace)
        report = BusinessReport.objects.filter(workspace=workspace).order_by("-version").first()
        run = AnalysisRun.objects.filter(workspace=workspace).order_by("-created_at").first()
        tasks = BusinessTask.objects.filter(workspace=workspace)
        counts = tasks.aggregate(
            total=Count("id", filter=~Q(status="cancelled")),
            completed=Count("id", filter=Q(status="completed")),
            blocked=Count("id", filter=Q(status="blocked")),
            in_progress=Count("id", filter=Q(status="in_progress")),
        )
        approved = current_approved(workspace)
        today = timezone.localdate()
        day = roadmap_day(approved, today)
        order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        open_tasks = sorted(
            tasks.exclude(status__in=["completed", "cancelled"]),
            key=lambda t: (t.status != "in_progress", order[t.priority], t.due_end_day or 99),
        )
        next_actions = [
            {"id": str(t.id), "title": t.title, "priority": t.priority, "status": t.status, "due_start_day": t.due_start_day, "due_end_day": t.due_end_day}
            for t in open_tasks[:4]
        ]
        insights, risks = [], []
        if report:
            sections = report.sections
            market = sections.get("market") or {}
            for finding in (market.get("findings") or [])[:3]:
                insights.append({"type": "finding", "text": finding["statement"], "label": finding["label"], "evidence_ids": finding.get("evidence_ids", [])})
            for product in ((sections.get("financials") or {}).get("products") or [])[:2]:
                for line in product.get("explanations", [])[:2]:
                    insights.append({"type": "calculation", "text": line})
            requirements = (sections.get("requirements") or {}).get("requirements") or []
            for req in requirements:
                if req["status"] in {"mandatory_verified", "needs_confirmation"}:
                    risks.append({"type": "requirement", "text": f"{req['name']}: {req['status_label']}", "url": req["official_url"]})
            risks.extend({"type": "warning", "text": w} for w in report.warnings[:4])
        stale = bool(report and version and report.profile_version_id != version.id)
        sales = FinancialRecord.objects.filter(workspace=workspace, kind="sale", nature="actual").count()
        from apps.businesses.dashboard import build_dashboard_context

        dashboard = build_dashboard_context(request, workspace, version, approved, counts)
        return envelope(
            {
                "workspace": WorkspaceListSerializer(workspace).data,
                "profile_version": {"id": str(version.id), "revision": version.revision, "data": version.data} if version else None,
                "latest_report": {"id": str(report.id), "version": report.version, "status": report.status, "created_at": report.created_at, "is_demo": report.is_demo, "stale": stale} if report else None,
                "latest_run": {"id": str(run.id), "status": run.status, "created_at": run.created_at, "goals": run.goals} if run else None,
                "insights": insights[:5],
                "risks": risks[:6],
                "next_actions": next_actions,
                "tasks": counts,
                "roadmap": {"version": approved.version, "day": day, "start_date": approved.start_date} if approved else None,
                "records": {"sales_recorded": sales},
                **dashboard,
            }
        )
