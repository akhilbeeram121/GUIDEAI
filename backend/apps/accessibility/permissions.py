"""Permission & ownership helpers for GuidAI accessibility endpoints."""

from __future__ import annotations

from django.shortcuts import get_object_or_404

from apps.common.scoping import owned_workspace
from apps.reports.models import BusinessReport


def resolve_owned_workspace(request, business_id):
    if not business_id:
        return None
    return owned_workspace(request, business_id)


def resolve_owned_report(request, report_id) -> BusinessReport:
    return get_object_or_404(
        BusinessReport.objects.select_related("workspace", "profile_version", "run"),
        id=report_id,
        workspace__owner=request.user,
    )
