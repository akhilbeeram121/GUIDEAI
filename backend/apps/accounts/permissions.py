"""Reusable DRF role and workspace-access permissions (R4)."""

from __future__ import annotations

from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.audit_service import record_audit
from apps.accounts.models import AuditLog, MentorWorkspaceAccess
from apps.accounts.role_service import ROLE_ADMIN, ROLE_ENTREPRENEUR, ROLE_MENTOR, has_role


def get_active_mentor_access(user, workspace) -> MentorWorkspaceAccess | None:
    if not user or not getattr(user, "is_authenticated", False) or workspace is None:
        return None
    if not has_role(user, ROLE_MENTOR):
        return None
    return MentorWorkspaceAccess.objects.filter(
        workspace=workspace,
        mentor=user,
        status=MentorWorkspaceAccess.Status.ACTIVE,
    ).first()


class IsEntrepreneur(BasePermission):
    message = "Only entrepreneurs can perform this action."

    def has_permission(self, request, view) -> bool:
        return bool(request.user and request.user.is_authenticated and has_role(request.user, ROLE_ENTREPRENEUR))


class IsMentor(BasePermission):
    message = "Only mentors can perform this action."

    def has_permission(self, request, view) -> bool:
        return bool(request.user and request.user.is_authenticated and has_role(request.user, ROLE_MENTOR))


class IsAdminRole(BasePermission):
    message = "Admin role is required."

    def has_permission(self, request, view) -> bool:
        allowed = bool(request.user and request.user.is_authenticated and has_role(request.user, ROLE_ADMIN))
        if not allowed and request.user and request.user.is_authenticated:
            record_audit(
                "access.denied",
                outcome=AuditLog.Outcome.DENIED,
                actor=request.user,
                target_type="admin_endpoint",
                target_id=request.path,
                request=request,
                metadata={"method": request.method, "reason": "admin_role_required"},
            )
        return allowed


class CanManageRoles(IsAdminRole):
    message = "Only admin users can manage roles."


class CanViewAuditLog(IsAdminRole):
    message = "Only admin users can view audit logs."


class IsWorkspaceOwner(BasePermission):
    message = "Only the workspace owner can perform this action."

    def has_object_permission(self, request, view, obj) -> bool:
        workspace = getattr(obj, "workspace", obj)
        return bool(workspace and getattr(workspace, "owner_id", None) == request.user.id)


class HasActiveMentorAccess(BasePermission):
    message = "Active mentor access is required."

    def has_object_permission(self, request, view, obj) -> bool:
        workspace = getattr(obj, "workspace", obj)
        return get_active_mentor_access(request.user, workspace) is not None


class CanViewWorkspace(BasePermission):
    message = "You do not have permission to view this workspace."

    def has_object_permission(self, request, view, obj) -> bool:
        workspace = getattr(obj, "workspace", obj)
        if getattr(workspace, "owner_id", None) == request.user.id:
            return True
        return get_active_mentor_access(request.user, workspace) is not None


class CanEditWorkspace(BasePermission):
    message = "Only the workspace owner can modify this workspace."

    def has_object_permission(self, request, view, obj) -> bool:
        if request.method in SAFE_METHODS:
            return CanViewWorkspace().has_object_permission(request, view, obj)
        workspace = getattr(obj, "workspace", obj)
        is_owner = bool(workspace and getattr(workspace, "owner_id", None) == request.user.id)
        if not is_owner:
            record_audit(
                "access.denied",
                outcome=AuditLog.Outcome.DENIED,
                actor=request.user,
                target_type="workspace",
                target_id=getattr(workspace, "id", ""),
                workspace=workspace if hasattr(workspace, "owner_id") else None,
                request=request,
                metadata={"method": request.method, "path": request.path, "reason": "owner_required"},
            )
        return is_owner


class CanViewFinancialData(BasePermission):
    message = "You do not have permission to view financial data for this workspace."

    def has_object_permission(self, request, view, obj) -> bool:
        workspace = getattr(obj, "workspace", obj)
        if getattr(workspace, "owner_id", None) == request.user.id:
            return True
        access = get_active_mentor_access(request.user, workspace)
        if access and access.can_view_financials and request.method in SAFE_METHODS:
            return True
        if access is not None:
            record_audit(
                "access.denied",
                outcome=AuditLog.Outcome.DENIED,
                actor=request.user,
                target_type="financial_data",
                target_id=getattr(workspace, "id", ""),
                workspace=workspace,
                request=request,
                metadata={"method": request.method, "path": request.path, "reason": "financial_permission_denied"},
            )
        return False


class CanAddMentorComment(BasePermission):
    message = "Mentor comment permission is required."

    def has_object_permission(self, request, view, obj) -> bool:
        workspace = getattr(obj, "workspace", obj)
        if getattr(workspace, "owner_id", None) == request.user.id:
            return True
        access = get_active_mentor_access(request.user, workspace)
        return bool(access and access.can_comment)
