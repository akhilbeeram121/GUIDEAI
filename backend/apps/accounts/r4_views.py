"""R4 APIs: Admin Audit Log, Role Management, Mentor Workspace Access, Comments & Recommendations."""

from __future__ import annotations

import uuid
from datetime import date

from django.contrib.auth import password_validation
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.views import APIView

from apps.accounts.audit_service import record_audit, sanitize_metadata
from apps.accounts.models import (
    AuditLog,
    MentorComment,
    MentorRecommendation,
    MentorWorkspaceAccess,
    User,
)
from apps.accounts.permissions import CanManageRoles, CanViewAuditLog, get_active_mentor_access
from apps.accounts.role_service import (
    ROLE_ADMIN,
    ROLE_MENTOR,
    VALID_ROLES,
    assign_role,
    get_user_roles,
    has_role,
    remove_role,
)
from apps.accounts.serializers import UserSerializer
from apps.businesses.models import Workspace
from apps.common.envelope import envelope
from apps.common.throttles import UserScopedThrottle


class AuditLogSerializer(serializers.ModelSerializer):
    actor_email = serializers.SerializerMethodField()
    actor_roles = serializers.SerializerMethodField()
    workspace_name = serializers.SerializerMethodField()
    metadata = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "actor_id",
            "actor_email",
            "actor_identifier",
            "actor_roles",
            "action",
            "outcome",
            "target_type",
            "target_id",
            "workspace_id",
            "workspace_name",
            "request_id",
            "ip_address",
            "metadata",
            "created_at",
        ]

    def get_actor_email(self, obj) -> str:
        return obj.actor.email if obj.actor else obj.actor_identifier

    def get_actor_roles(self, obj) -> list[str]:
        return get_user_roles(obj.actor) if obj.actor else []

    def get_workspace_name(self, obj) -> str | None:
        return obj.workspace.name if obj.workspace else None

    def get_metadata(self, obj) -> dict:
        return sanitize_metadata(obj.metadata or {})


class AdminAuditLogView(APIView):
    permission_classes = [CanViewAuditLog]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_audit"

    @extend_schema(summary="Admin-only read-only paginated security audit logs")
    def get(self, request):
        qs = AuditLog.objects.select_related("actor", "workspace").order_by("-created_at")
        params = request.query_params

        if params.get("actor"):
            actor_q = params["actor"].strip()
            qs = qs.filter(Q(actor__email__icontains=actor_q) | Q(actor_identifier__icontains=actor_q))
        if params.get("action"):
            qs = qs.filter(action__icontains=params["action"].strip())
        if params.get("outcome"):
            outcome = params["outcome"].strip()
            if outcome not in {AuditLog.Outcome.SUCCESS, AuditLog.Outcome.DENIED, AuditLog.Outcome.FAILED}:
                raise ValidationError({"outcome": ["Outcome must be success, denied, or failed."]})
            qs = qs.filter(outcome=outcome)
        if params.get("workspace"):
            try:
                ws_id = uuid.UUID(str(params["workspace"]))
            except ValueError as exc:
                raise ValidationError({"workspace": ["Invalid workspace UUID."]}) from exc
            qs = qs.filter(workspace_id=ws_id)
        if params.get("start_date"):
            try:
                start = date.fromisoformat(params["start_date"])
            except ValueError as exc:
                raise ValidationError({"start_date": ["Use YYYY-MM-DD format."]}) from exc
            qs = qs.filter(created_at__date__gte=start)
        if params.get("end_date"):
            try:
                end = date.fromisoformat(params["end_date"])
            except ValueError as exc:
                raise ValidationError({"end_date": ["Use YYYY-MM-DD format."]}) from exc
            qs = qs.filter(created_at__date__lte=end)

        try:
            page = max(1, int(params.get("page", 1)))
            page_size = min(100, max(1, int(params.get("page_size", 25))))
        except ValueError as exc:
            raise ValidationError({"page": ["page and page_size must be integers."]}) from exc

        total = qs.count()
        offset = (page - 1) * page_size
        items = qs[offset : offset + page_size]

        return envelope({
            "results": AuditLogSerializer(items, many=True).data,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": max(1, (total + page_size - 1) // page_size),
            },
        })


class AdminCreateUserSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    role = serializers.ChoiceField(choices=list(VALID_ROLES), default=ROLE_MENTOR)

    def validate_email(self, value: str) -> str:
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate(self, attrs):
        candidate = User(email=attrs["email"], full_name=attrs.get("full_name", ""))
        password_validation.validate_password(attrs["password"], user=candidate)
        return attrs


class AdminUserListView(APIView):
    permission_classes = [CanManageRoles]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_users"

    @extend_schema(summary="Admin-only paginated, searchable, filterable list of users")
    def get(self, request):
        params = request.query_params
        qs = (
            User.objects.prefetch_related("groups")
            .annotate(
                owned_business_count=Count("workspaces", distinct=True),
                active_mentor_assignments=Count(
                    "mentor_workspace_accesses",
                    filter=Q(mentor_workspace_accesses__status=MentorWorkspaceAccess.Status.ACTIVE),
                    distinct=True,
                ),
            )
            .distinct()
        )
        if params.get("q"):
            q = params["q"].strip()
            qs = qs.filter(Q(email__icontains=q) | Q(full_name__icontains=q))
        if params.get("role"):
            role = params["role"].strip()
            if role not in VALID_ROLES:
                raise ValidationError({"role": [f"Invalid role '{role}'."]})
            if role == ROLE_ADMIN:
                qs = qs.filter(Q(groups__name=ROLE_ADMIN) | Q(is_superuser=True))
            elif role == ROLE_MENTOR:
                qs = qs.filter(groups__name=ROLE_MENTOR)
            else:
                qs = qs.filter(Q(groups__name="entrepreneur") | Q(groups__isnull=True, is_staff=False, is_superuser=False))
        if params.get("status") == "active":
            qs = qs.filter(is_active=True)
        elif params.get("status") == "inactive":
            qs = qs.filter(is_active=False)

        sort_map = {
            "created_at": "created_at",
            "-created_at": "-created_at",
            "date_joined": "created_at",
            "-date_joined": "-created_at",
            "last_login": "last_login",
            "-last_login": "-last_login",
        }
        sort_key = sort_map.get(params.get("sort") or "-created_at")
        if sort_key is None:
            raise ValidationError({"sort": ["Unsupported sort field."]})
        qs = qs.order_by(sort_key)

        try:
            page = max(1, int(params.get("page", 1)))
            page_size = min(100, max(1, int(params.get("page_size", 25))))
        except ValueError as exc:
            raise ValidationError({"page": ["page and page_size must be integers."]}) from exc

        total = qs.count()
        items = qs[(page - 1) * page_size : page * page_size]

        results = []
        for u in items:
            parts = (u.full_name or "").strip().split(None, 1)
            first_name = parts[0] if parts else ""
            last_name = parts[1] if len(parts) > 1 else ""
            results.append({
                "id": str(u.id),
                "email": u.email,
                "first_name": first_name,
                "last_name": last_name,
                "full_name": u.full_name,
                "roles": get_user_roles(u),
                "is_active": u.is_active,
                "date_joined": u.created_at.isoformat(),
                "last_login": u.last_login.isoformat() if u.last_login else None,
                "owned_business_count": u.owned_business_count,
                "active_mentor_assignments": u.active_mentor_assignments,
            })

        return envelope({
            "results": results,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": max(1, (total + page_size - 1) // page_size),
            },
        })

    @extend_schema(request=AdminCreateUserSerializer, summary="Admin-only create a mentor (or role) account")
    def post(self, request):
        serializer = AdminCreateUserSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        v = serializer.validated_data
        role = v["role"]
        user = User.objects.create_user(
            email=v["email"],
            password=v["password"],
            full_name=v.get("full_name", ""),
        )
        roles = assign_role(user, role)
        record_audit(
            "role.assigned",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="user",
            target_id=user.id,
            request=request,
            metadata={"role": role, "target_email": user.email, "roles": roles, "created_by_admin": True},
        )
        return envelope({**UserSerializer(user).data, "is_active": user.is_active}, status=status.HTTP_201_CREATED)


class AdminRoleSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["assign", "remove"])
    role = serializers.ChoiceField(choices=list(VALID_ROLES))


class AdminUserRoleView(APIView):
    permission_classes = [CanManageRoles]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_users"

    @extend_schema(request=AdminRoleSerializer, summary="Admin-only role assignment or removal")
    def post(self, request, user_id):
        target = get_object_or_404(User, pk=user_id)
        serializer = AdminRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        action = serializer.validated_data["action"]
        role = serializer.validated_data["role"]

        if action == "remove" and role == ROLE_ADMIN and target.pk == request.user.pk:
            raise ValidationError({"role": ["You cannot remove your own admin role."]})

        if action == "assign":
            roles = assign_role(target, role)
            audit_action = "role.assigned"
        else:
            roles = remove_role(target, role)
            audit_action = "role.removed"

        record_audit(
            audit_action,
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="user",
            target_id=target.id,
            request=request,
            metadata={"role": role, "target_email": target.email, "roles": roles},
        )
        return envelope({**UserSerializer(target).data, "is_active": target.is_active})


class AdminUserRoleDeleteView(APIView):
    permission_classes = [CanManageRoles]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_users"

    @extend_schema(summary="Admin-only remove a specific role from a user")
    def delete(self, request, user_id, role):
        target = get_object_or_404(User, pk=user_id)
        if role not in VALID_ROLES:
            raise ValidationError({"role": [f"Invalid role '{role}'."]})
        if role == ROLE_ADMIN and target.pk == request.user.pk:
            raise ValidationError({"role": ["You cannot remove your own admin role."]})
        roles = remove_role(target, role)
        record_audit(
            "role.removed",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="user",
            target_id=target.id,
            request=request,
            metadata={"role": role, "target_email": target.email, "roles": roles},
        )
        return envelope({**UserSerializer(target).data, "is_active": target.is_active})


class AdminUserStatusSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()


class AdminUserStatusView(APIView):
    permission_classes = [CanManageRoles]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_users"

    @extend_schema(request=AdminUserStatusSerializer, summary="Admin-only activate or deactivate user")
    def post(self, request, user_id):
        target = get_object_or_404(User, pk=user_id)
        serializer = AdminUserStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        active = serializer.validated_data["is_active"]
        if not active and target.pk == request.user.pk:
            raise ValidationError({"is_active": ["You cannot deactivate your own admin account."]})
        if not active and has_role(target, ROLE_ADMIN):
            other_admins = User.objects.filter(is_active=True, groups__name=ROLE_ADMIN).exclude(pk=target.pk).count()
            if other_admins == 0:
                raise ValidationError({"is_active": ["Cannot deactivate the last active admin."]})
        target.is_active = active
        target.status = User.Status.ACTIVE if active else User.Status.DEACTIVATED
        target.save(update_fields=["is_active", "status"])
        record_audit(
            "account.activated" if active else "account.deactivated",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="user",
            target_id=target.id,
            request=request,
            metadata={"target_email": target.email, "is_active": active},
        )
        return envelope({**UserSerializer(target).data, "is_active": target.is_active})

    def patch(self, request, user_id):
        return self.post(request, user_id)


class MentorAccessSerializer(serializers.ModelSerializer):
    mentor_email = serializers.EmailField(source="mentor.email", read_only=True)
    mentor_name = serializers.CharField(source="mentor.full_name", read_only=True)

    class Meta:
        model = MentorWorkspaceAccess
        fields = [
            "id",
            "workspace_id",
            "mentor_id",
            "mentor_email",
            "mentor_name",
            "status",
            "can_view_profile",
            "can_view_reports",
            "can_view_financials",
            "can_view_tasks",
            "can_comment",
            "granted_at",
            "revoked_at",
        ]


class MentorAccessGrantSerializer(serializers.Serializer):
    mentor_email = serializers.EmailField(max_length=254)
    can_view_profile = serializers.BooleanField(default=True)
    can_view_reports = serializers.BooleanField(default=True)
    can_view_financials = serializers.BooleanField(default=False)
    can_view_tasks = serializers.BooleanField(default=True)
    can_comment = serializers.BooleanField(default=True)


class MentorAccessUpdateSerializer(serializers.Serializer):
    can_view_profile = serializers.BooleanField(required=False)
    can_view_reports = serializers.BooleanField(required=False)
    can_view_financials = serializers.BooleanField(required=False)
    can_view_tasks = serializers.BooleanField(required=False)
    can_comment = serializers.BooleanField(required=False)


class MentorAccessListView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "mentor"

    def _get_workspace_for_owner_or_mentor(self, request, business_id) -> Workspace:
        ws = get_object_or_404(Workspace, id=business_id)
        if ws.owner_id == request.user.id:
            return ws
        if get_active_mentor_access(request.user, ws) is not None:
            return ws
        raise Http404("Not found.")

    @extend_schema(responses=MentorAccessSerializer(many=True), summary="List mentor access grants for a workspace")
    def get(self, request, business_id):
        ws = self._get_workspace_for_owner_or_mentor(request, business_id)
        qs = MentorWorkspaceAccess.objects.filter(workspace=ws).select_related("mentor")
        if ws.owner_id != request.user.id:
            qs = qs.filter(mentor=request.user, status=MentorWorkspaceAccess.Status.ACTIVE)
        return envelope(MentorAccessSerializer(qs, many=True).data)

    @extend_schema(request=MentorAccessGrantSerializer, responses=MentorAccessSerializer, summary="Grant mentor access to a workspace")
    def post(self, request, business_id):
        ws = get_object_or_404(Workspace, id=business_id)
        if ws.owner_id != request.user.id:
            if get_active_mentor_access(request.user, ws) is not None:
                record_audit(
                    "mentor.access_denied",
                    outcome=AuditLog.Outcome.DENIED,
                    actor=request.user,
                    target_type="mentor_access",
                    target_id=ws.id,
                    workspace=ws,
                    request=request,
                    metadata={"reason": "mentor_cannot_grant_access"},
                )
                raise PermissionDenied("Only the workspace owner can grant mentor access.")
            raise Http404("Not found.")

        serializer = MentorAccessGrantSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        mentor = User.objects.filter(email__iexact=data["mentor_email"].strip().lower(), is_active=True).first()
        if mentor is None or not has_role(mentor, ROLE_MENTOR):
            raise ValidationError({"mentor_email": ["Target user must be an active user with the mentor role."]})
        if mentor.pk == request.user.pk:
            raise ValidationError({"mentor_email": ["You already own this workspace."]})
        if MentorWorkspaceAccess.objects.filter(workspace=ws, mentor=mentor, status=MentorWorkspaceAccess.Status.ACTIVE).exists():
            raise ValidationError({"mentor_email": ["This mentor already has active access to this workspace."]})

        access = MentorWorkspaceAccess.objects.create(
            workspace=ws,
            mentor=mentor,
            granted_by=request.user,
            status=MentorWorkspaceAccess.Status.ACTIVE,
            can_view_profile=data["can_view_profile"],
            can_view_reports=data["can_view_reports"],
            can_view_financials=data["can_view_financials"],
            can_view_tasks=data["can_view_tasks"],
            can_comment=data["can_comment"],
        )
        record_audit(
            "mentor.access_granted",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="mentor_access",
            target_id=access.id,
            workspace=ws,
            request=request,
            metadata={"mentor_email": mentor.email, "can_view_financials": access.can_view_financials},
        )
        return envelope(MentorAccessSerializer(access).data, status=status.HTTP_201_CREATED)


class MentorAccessDetailView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "mentor"

    @extend_schema(request=MentorAccessUpdateSerializer, responses=MentorAccessSerializer, summary="Update mentor permissions")
    def patch(self, request, access_id):
        access = get_object_or_404(MentorWorkspaceAccess.objects.select_related("workspace", "mentor"), pk=access_id)
        if access.workspace.owner_id != request.user.id:
            if access.mentor_id == request.user.id:
                raise PermissionDenied("Mentors cannot escalate or modify their own permissions.")
            raise Http404("Not found.")
        serializer = MentorAccessUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        for field, val in serializer.validated_data.items():
            setattr(access, field, val)
        access.save()
        return envelope(MentorAccessSerializer(access).data)


class MentorAccessRevokeView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "mentor"

    @extend_schema(summary="Revoke mentor access (preserves history)")
    def post(self, request, access_id):
        access = get_object_or_404(MentorWorkspaceAccess.objects.select_related("workspace", "mentor"), pk=access_id)
        if access.workspace.owner_id != request.user.id:
            if access.mentor_id == request.user.id:
                raise PermissionDenied("Only the workspace owner can revoke mentor access.")
            raise Http404("Not found.")
        if access.status != MentorWorkspaceAccess.Status.REVOKED:
            access.status = MentorWorkspaceAccess.Status.REVOKED
            access.revoked_at = timezone.now()
            access.save(update_fields=["status", "revoked_at", "updated_at"])
            record_audit(
                "mentor.access_revoked",
                outcome=AuditLog.Outcome.SUCCESS,
                actor=request.user,
                target_type="mentor_access",
                target_id=access.id,
                workspace=access.workspace,
                request=request,
                metadata={"mentor_email": access.mentor.email},
            )
        return envelope(MentorAccessSerializer(access).data)

    def delete(self, request, access_id):
        return self.post(request, access_id)


class MentorCommentSerializer(serializers.ModelSerializer):
    mentor_email = serializers.EmailField(source="mentor.email", read_only=True)

    class Meta:
        model = MentorComment
        fields = ["id", "workspace_id", "mentor_email", "target_type", "target_id", "comment", "status", "created_at", "resolved_at"]


class MentorCommentCreateSerializer(serializers.Serializer):
    target_type = serializers.ChoiceField(choices=MentorComment.TargetType.choices, default=MentorComment.TargetType.ROADMAP)
    target_id = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    comment = serializers.CharField(min_length=2, max_length=2000)


class MentorCommentListView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "mentor"

    def _resolve_ws(self, request, business_id) -> tuple[Workspace, MentorWorkspaceAccess | None]:
        ws = get_object_or_404(Workspace, id=business_id)
        if ws.owner_id == request.user.id:
            return ws, None
        access = get_active_mentor_access(request.user, ws)
        if access is not None:
            return ws, access
        raise Http404("Not found.")

    @extend_schema(responses=MentorCommentSerializer(many=True), summary="List mentor comments on a workspace")
    def get(self, request, business_id):
        ws, _ = self._resolve_ws(request, business_id)
        qs = MentorComment.objects.filter(workspace=ws).select_related("mentor")
        return envelope(MentorCommentSerializer(qs, many=True).data)

    @extend_schema(request=MentorCommentCreateSerializer, responses=MentorCommentSerializer, summary="Add a mentor comment")
    def post(self, request, business_id):
        ws, access = self._resolve_ws(request, business_id)
        if access is not None and not access.can_comment:
            raise PermissionDenied("Comment permission is disabled for your mentor access.")
        if access is None and ws.owner_id != request.user.id:
            raise Http404("Not found.")
        serializer = MentorCommentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comment = MentorComment.objects.create(
            workspace=ws,
            mentor=request.user,
            target_type=serializer.validated_data["target_type"],
            target_id=serializer.validated_data.get("target_id", ""),
            comment=serializer.validated_data["comment"].strip(),
        )
        record_audit(
            "mentor.comment_added",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="mentor_comment",
            target_id=comment.id,
            workspace=ws,
            request=request,
            metadata={"target_type": comment.target_type},
        )
        return envelope(MentorCommentSerializer(comment).data, status=status.HTTP_201_CREATED)


class MentorCommentDetailView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "mentor"

    @extend_schema(summary="Resolve a mentor comment (owner only)")
    def patch(self, request, comment_id):
        comment = get_object_or_404(MentorComment.objects.select_related("workspace", "mentor"), pk=comment_id)
        if comment.workspace.owner_id != request.user.id:
            if get_active_mentor_access(request.user, comment.workspace) is not None:
                raise PermissionDenied("Only the workspace owner can resolve mentor comments.")
            raise Http404("Not found.")
        comment.status = MentorComment.Status.RESOLVED
        comment.resolved_at = timezone.now()
        comment.save(update_fields=["status", "resolved_at"])
        return envelope(MentorCommentSerializer(comment).data)


class MentorRecommendationSerializer(serializers.ModelSerializer):
    mentor_email = serializers.EmailField(source="mentor.email", read_only=True)

    class Meta:
        model = MentorRecommendation
        fields = [
            "id",
            "workspace_id",
            "mentor_email",
            "title",
            "rationale",
            "proposed_changes",
            "status",
            "created_at",
            "reviewed_at",
        ]


class MentorRecommendationCreateSerializer(serializers.Serializer):
    title = serializers.CharField(min_length=3, max_length=200)
    rationale = serializers.CharField(min_length=3, max_length=2000)
    proposed_changes = serializers.JSONField(required=False, default=dict)


class MentorRecommendationReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["accept", "reject"])


class MentorRecommendationListView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "mentor"

    def _resolve_ws(self, request, business_id) -> tuple[Workspace, MentorWorkspaceAccess | None]:
        ws = get_object_or_404(Workspace, id=business_id)
        if ws.owner_id == request.user.id:
            return ws, None
        access = get_active_mentor_access(request.user, ws)
        if access is not None:
            return ws, access
        raise Http404("Not found.")

    @extend_schema(responses=MentorRecommendationSerializer(many=True), summary="List mentor roadmap recommendations")
    def get(self, request, business_id):
        ws, _ = self._resolve_ws(request, business_id)
        qs = MentorRecommendation.objects.filter(workspace=ws).select_related("mentor")
        return envelope(MentorRecommendationSerializer(qs, many=True).data)

    @extend_schema(request=MentorRecommendationCreateSerializer, responses=MentorRecommendationSerializer, summary="Propose a mentor recommendation")
    def post(self, request, business_id):
        ws, access = self._resolve_ws(request, business_id)
        if not has_role(request.user, ROLE_MENTOR) or access is None:
            raise PermissionDenied("Only an actively assigned mentor can submit a mentor recommendation.")
        serializer = MentorRecommendationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rec = MentorRecommendation.objects.create(
            workspace=ws,
            mentor=request.user,
            title=serializer.validated_data["title"].strip(),
            rationale=serializer.validated_data["rationale"].strip(),
            proposed_changes=serializer.validated_data.get("proposed_changes") or {},
        )
        record_audit(
            "mentor.recommendation_proposed",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="mentor_recommendation",
            target_id=rec.id,
            workspace=ws,
            request=request,
        )
        return envelope(MentorRecommendationSerializer(rec).data, status=status.HTTP_201_CREATED)


class MentorRecommendationReviewView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "mentor"

    @extend_schema(request=MentorRecommendationReviewSerializer, responses=MentorRecommendationSerializer, summary="Accept or reject a mentor recommendation (owner only)")
    def post(self, request, rec_id):
        rec = get_object_or_404(MentorRecommendation.objects.select_related("workspace", "mentor"), pk=rec_id)
        if rec.workspace.owner_id != request.user.id:
            if get_active_mentor_access(request.user, rec.workspace) is not None:
                raise PermissionDenied("Only the workspace owner can accept or reject mentor recommendations.")
            raise Http404("Not found.")
        serializer = MentorRecommendationReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.validated_data["decision"]
        rec.status = MentorRecommendation.Status.ACCEPTED if decision == "accept" else MentorRecommendation.Status.REJECTED
        rec.reviewed_by = request.user
        rec.reviewed_at = timezone.now()
        rec.save(update_fields=["status", "reviewed_by", "reviewed_at"])
        record_audit(
            f"mentor.recommendation_{rec.status}",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="mentor_recommendation",
            target_id=rec.id,
            workspace=rec.workspace,
            request=request,
        )
        return envelope(MentorRecommendationSerializer(rec).data)
