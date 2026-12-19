"""Ownership and mentor-access scoping helpers (PRD §17.1, §21, R4).

Objects owned by someone else (or unshared with a mentor) are reported as 404 —
the same as missing objects — so IDs cannot be probed.
Mentors with active access receive 403 on write operations or disallowed sections.
"""

from __future__ import annotations

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS

from apps.accounts.audit_service import record_audit
from apps.accounts.models import AuditLog
from apps.accounts.permissions import get_active_mentor_access
from apps.businesses.models import Workspace


def _enforce_mentor_or_404(request, workspace: Workspace, *, require_owner: bool = False, require_financials: bool = False, require_reports: bool = False, require_tasks: bool = False) -> Workspace:
    if workspace.owner_id == request.user.id:
        return workspace
    access = get_active_mentor_access(request.user, workspace)
    if access is None:
        # Either another owner's workspace or revoked/unshared mentor -> 404
        from django.http import Http404

        raise Http404("Not found.")
    if require_owner or request.method not in SAFE_METHODS:
        record_audit(
            "access.denied",
            outcome=AuditLog.Outcome.DENIED,
            actor=request.user,
            target_type="workspace",
            target_id=workspace.id,
            workspace=workspace,
            request=request,
            metadata={"method": request.method, "path": request.path, "reason": "mentor_read_only"},
        )
        raise PermissionDenied("Mentors have read-only access and cannot modify this workspace.")
    if require_financials and not access.can_view_financials:
        record_audit(
            "access.denied",
            outcome=AuditLog.Outcome.DENIED,
            actor=request.user,
            target_type="financial_data",
            target_id=workspace.id,
            workspace=workspace,
            request=request,
            metadata={"method": request.method, "path": request.path, "reason": "financial_access_disabled"},
        )
        raise PermissionDenied("Mentor does not have permission to view financial data for this workspace.")
    if require_reports and not access.can_view_reports:
        record_audit(
            "access.denied",
            outcome=AuditLog.Outcome.DENIED,
            actor=request.user,
            target_type="report",
            target_id=workspace.id,
            workspace=workspace,
            request=request,
            metadata={"method": request.method, "path": request.path, "reason": "report_access_disabled"},
        )
        raise PermissionDenied("Mentor does not have permission to view reports for this workspace.")
    if require_tasks and not access.can_view_tasks:
        record_audit(
            "access.denied",
            outcome=AuditLog.Outcome.DENIED,
            actor=request.user,
            target_type="task",
            target_id=workspace.id,
            workspace=workspace,
            request=request,
            metadata={"method": request.method, "path": request.path, "reason": "task_access_disabled"},
        )
        raise PermissionDenied("Mentor does not have permission to view tasks for this workspace.")
    return workspace


def owned_workspace(
    request,
    workspace_id,
    *,
    require_owner: bool = False,
    require_financials: bool = False,
    require_reports: bool = False,
    require_tasks: bool = False,
) -> Workspace:
    workspace = get_object_or_404(Workspace.objects.select_related("profile"), id=workspace_id)
    return _enforce_mentor_or_404(
        request,
        workspace,
        require_owner=require_owner,
        require_financials=require_financials,
        require_reports=require_reports,
        require_tasks=require_tasks,
    )


class WorkspaceScopedMixin:
    workspace_url_kwarg = "business_id"
    require_owner = False
    require_financials = False
    require_reports = False
    require_tasks = False

    def get_workspace(self) -> Workspace:
        if not hasattr(self, "_workspace"):
            self._workspace = owned_workspace(
                self.request,
                self.kwargs[self.workspace_url_kwarg],
                require_owner=self.require_owner,
                require_financials=self.require_financials,
                require_reports=self.require_reports,
                require_tasks=self.require_tasks,
            )
        return self._workspace


def owned(
    model,
    request,
    pk,
    *,
    require_owner: bool = False,
    require_financials: bool = False,
    require_reports: bool = False,
    require_tasks: bool = False,
    **extra,
):
    obj = get_object_or_404(model, pk=pk, **extra)
    workspace = getattr(obj, "workspace", None)
    if workspace is not None:
        _enforce_mentor_or_404(
            request,
            workspace,
            require_owner=require_owner,
            require_financials=require_financials,
            require_reports=require_reports,
            require_tasks=require_tasks,
        )
    return obj
