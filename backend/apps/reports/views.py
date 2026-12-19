from __future__ import annotations

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.audit_service import record_audit
from apps.accounts.models import AuditLog
from apps.analytics.events import track
from apps.businesses.services import latest_version
from apps.common.envelope import envelope
from apps.common.scoping import WorkspaceScopedMixin, owned
from apps.common.throttles import UserScopedThrottle
from apps.reports.compare import compare_reports
from apps.reports.models import BusinessReport
from apps.reports.pdf import render_report_pdf


class ReportListSerializer(serializers.ModelSerializer):
    run_id = serializers.UUIDField(source="run.id", read_only=True, allow_null=True)
    profile_revision = serializers.IntegerField(source="profile_version.revision", read_only=True, allow_null=True)

    class Meta:
        model = BusinessReport
        fields = ["id", "version", "status", "title", "is_demo", "created_at", "run_id", "profile_revision"]


class ReportDetailSerializer(ReportListSerializer):
    stale = serializers.SerializerMethodField()

    class Meta(ReportListSerializer.Meta):
        fields = ReportListSerializer.Meta.fields + ["sections", "warnings", "assumptions", "stale"]

    def get_stale(self, obj) -> bool:
        version = latest_version(obj.workspace)
        return bool(version and obj.profile_version_id and obj.profile_version_id != version.id)


def _owned_report(request, report_id) -> BusinessReport:
    return owned(
        BusinessReport.objects.select_related("workspace", "profile_version", "run"),
        request,
        report_id,
        require_reports=True,
    )


class ReportListView(WorkspaceScopedMixin, APIView):
    require_reports = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "reports"

    @extend_schema(responses=ReportListSerializer(many=True), summary="Report versions (history is never overwritten)")
    def get(self, request, business_id):
        qs = BusinessReport.objects.filter(workspace=self.get_workspace()).select_related("run", "profile_version")
        return envelope(ReportListSerializer(qs, many=True).data)


class LatestReportView(WorkspaceScopedMixin, APIView):
    require_reports = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "reports"

    @extend_schema(responses=ReportDetailSerializer, summary="Latest saved report")
    def get(self, request, business_id):
        report = BusinessReport.objects.filter(workspace=self.get_workspace()).order_by("-version").first()
        if report is None:
            raise NotFound("No report has been saved for this business yet.")
        track("report_viewed", user=request.user, workspace=report.workspace, version=report.version)
        return envelope(ReportDetailSerializer(report).data)


class ReportDetailView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "reports"

    @extend_schema(responses=ReportDetailSerializer, summary="One report version")
    def get(self, request, report_id):
        report = _owned_report(request, report_id)
        track("report_viewed", user=request.user, workspace=report.workspace, version=report.version)
        return envelope(ReportDetailSerializer(report).data)


class ReportPdfView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "exports"

    @extend_schema(responses={(200, "application/pdf"): bytes}, summary="Download the report as PDF")
    def get(self, request, report_id):
        report = _owned_report(request, report_id)
        pdf = render_report_pdf(report, report.workspace)
        track("report_exported", user=request.user, workspace=report.workspace, version=report.version)
        record_audit(
            "report.exported",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="report",
            target_id=report.id,
            workspace=report.workspace,
            request=request,
            metadata={"version": report.version, "format": "pdf"},
        )
        response = HttpResponse(pdf, content_type="application/pdf")
        safe_name = "".join(c if c.isalnum() else "-" for c in report.workspace.name)[:40].strip("-") or "business"
        response["Content-Disposition"] = f'attachment; filename="guidai-{safe_name}-report-v{report.version}.pdf"'
        response["Cache-Control"] = "no-store"
        return response


class ReportCompareView(APIView):
    @extend_schema(
        parameters=[OpenApiParameter("base", str, required=True), OpenApiParameter("target", str, required=True)],
        summary="Compare two report versions of the same business",
    )
    def get(self, request):
        base_id = request.query_params.get("base")
        target_id = request.query_params.get("target")
        if not base_id or not target_id:
            raise ValidationError({"base": ["Provide base and target report ids."]})
        import uuid

        try:
            uuid.UUID(str(base_id))
            uuid.UUID(str(target_id))
        except ValueError:
            raise NotFound("Report not found.")
        base = _owned_report(request, base_id)
        target = _owned_report(request, target_id)
        if base.workspace_id != target.workspace_id:
            raise ValidationError({"target": ["Both reports must belong to the same business."]})
        return envelope(compare_reports(base, target))
