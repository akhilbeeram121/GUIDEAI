"""Admin mentor invitations, direct mentor creation, and safe mentor management APIs (R4)."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import password_validation
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.accounts.audit_service import record_audit
from apps.accounts.models import (
    AuditLog,
    MentorInvitation,
    MentorWorkspaceAccess,
    User,
    UserSecurityProfile,
)
from apps.accounts.permissions import IsAdminRole
from apps.accounts.role_service import ROLE_MENTOR, assign_role, get_user_roles, has_role
from apps.accounts.serializers import UserSerializer
from apps.businesses.models import Workspace
from apps.common.envelope import envelope
from apps.common.throttles import AuthRateThrottle, UserScopedThrottle


class InvitationAcceptThrottle(AuthRateThrottle):
    scope = "invitation_accept"


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _split_name(full_name: str) -> tuple[str, str]:
    parts = (full_name or "").strip().split(None, 1)
    if not parts:
        return "", ""
    return parts[0], parts[1] if len(parts) > 1 else ""


def _inv_dict(inv: MentorInvitation) -> dict:
    return {
        "id": str(inv.id),
        "email": inv.email,
        "first_name": inv.first_name,
        "last_name": inv.last_name,
        "status": inv.status,
        "expires_at": inv.expires_at.isoformat(),
        "accepted_at": inv.accepted_at.isoformat() if inv.accepted_at else None,
        "created_at": inv.created_at.isoformat(),
        "invited_by_email": inv.invited_by.email if inv.invited_by else None,
    }


class InviteMentorSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    first_name = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    last_name = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")


class AcceptInvitationSerializer(serializers.Serializer):
    token = serializers.CharField(min_length=16, max_length=256)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)
    password_confirmation = serializers.CharField(write_only=True, min_length=8, max_length=128)

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirmation"]:
            raise serializers.ValidationError({"password_confirmation": ["Passwords do not match."]})
        return attrs


class DirectMentorCreateSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    first_name = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    last_name = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    temporary_password = serializers.CharField(write_only=True, min_length=8, max_length=128)

    def validate_email(self, value: str) -> str:
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate(self, attrs):
        full_name = f"{attrs.get('first_name', '')} {attrs.get('last_name', '')}".strip()
        candidate = User(email=attrs["email"], full_name=full_name)
        password_validation.validate_password(attrs["temporary_password"], user=candidate)
        return attrs


class AdminAssignMentorSerializer(serializers.Serializer):
    workspace_id = serializers.UUIDField()
    mentor_id = serializers.UUIDField()
    reason = serializers.CharField(min_length=5, max_length=300)
    can_view_profile = serializers.BooleanField(default=True)
    can_view_reports = serializers.BooleanField(default=True)
    can_view_financials = serializers.BooleanField(default=False)
    can_view_tasks = serializers.BooleanField(default=True)
    can_comment = serializers.BooleanField(default=True)


class MentorInviteCreateView(APIView):
    permission_classes = [IsAdminRole]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_invitations"

    @extend_schema(request=InviteMentorSerializer, summary="Admin-only create a single-use mentor invitation")
    def post(self, request):
        serializer = InviteMentorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        v = serializer.validated_data
        email = v["email"].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError({"email": ["An account with this email already exists and cannot be invited as a new mentor."]})

        # Revoke any earlier pending invitations for this email
        MentorInvitation.objects.filter(email__iexact=email, status=MentorInvitation.Status.PENDING).update(
            status=MentorInvitation.Status.REVOKED
        )

        raw_token = secrets.token_urlsafe(32)
        inv = MentorInvitation.objects.create(
            email=email,
            first_name=v.get("first_name", "").strip(),
            last_name=v.get("last_name", "").strip(),
            invited_by=request.user,
            token_hash=_hash_token(raw_token),
            status=MentorInvitation.Status.PENDING,
            expires_at=timezone.now() + timedelta(hours=48),
        )

        record_audit(
            "mentor.invitation_created",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="mentor_invitation",
            target_id=inv.id,
            request=request,
            metadata={"email": email, "expires_at": inv.expires_at.isoformat()},
        )

        payload = _inv_dict(inv)
        if settings.DEBUG:
            payload["development_setup_url"] = f"/mentor-invite/accept?token={raw_token}"
            payload["development_notice"] = "Development-only setup link (shown once)."
        return envelope(payload, status=status.HTTP_201_CREATED)


class MentorInvitationListView(APIView):
    permission_classes = [IsAdminRole]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_invitations"

    @extend_schema(summary="Admin-only list of mentor invitations")
    def get(self, request):
        now = timezone.now()
        MentorInvitation.objects.filter(status=MentorInvitation.Status.PENDING, expires_at__lt=now).update(
            status=MentorInvitation.Status.EXPIRED
        )
        qs = MentorInvitation.objects.select_related("invited_by").order_by("-created_at")
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return envelope([_inv_dict(i) for i in qs[:100]])


class MentorInvitationResendView(APIView):
    permission_classes = [IsAdminRole]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_invitations"

    @extend_schema(summary="Admin-only resend a mentor invitation with a fresh single-use token")
    def post(self, request, invitation_id):
        inv = get_object_or_404(MentorInvitation, pk=invitation_id)
        if inv.status == MentorInvitation.Status.ACCEPTED:
            raise ValidationError({"status": ["Accepted invitations cannot be resent."]})
        raw_token = secrets.token_urlsafe(32)
        inv.token_hash = _hash_token(raw_token)
        inv.status = MentorInvitation.Status.PENDING
        inv.expires_at = timezone.now() + timedelta(hours=48)
        inv.save(update_fields=["token_hash", "status", "expires_at"])

        record_audit(
            "mentor.invitation_resent",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="mentor_invitation",
            target_id=inv.id,
            request=request,
            metadata={"email": inv.email},
        )
        payload = _inv_dict(inv)
        if settings.DEBUG:
            payload["development_setup_url"] = f"/mentor-invite/accept?token={raw_token}"
            payload["development_notice"] = "Development-only setup link (shown once)."
        return envelope(payload)


class MentorInvitationRevokeView(APIView):
    permission_classes = [IsAdminRole]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_invitations"

    @extend_schema(summary="Admin-only revoke a pending mentor invitation")
    def post(self, request, invitation_id):
        inv = get_object_or_404(MentorInvitation, pk=invitation_id)
        if inv.status == MentorInvitation.Status.ACCEPTED:
            raise ValidationError({"status": ["Accepted invitations cannot be revoked."]})
        inv.status = MentorInvitation.Status.REVOKED
        inv.save(update_fields=["status"])
        record_audit(
            "mentor.invitation_revoked",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="mentor_invitation",
            target_id=inv.id,
            request=request,
            metadata={"email": inv.email},
        )
        return envelope(_inv_dict(inv))


class MentorInvitationAcceptView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [InvitationAcceptThrottle]

    @extend_schema(request=AcceptInvitationSerializer, summary="Accept a single-use mentor invitation and set password")
    @transaction.atomic
    def post(self, request):
        serializer = AcceptInvitationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw_token = serializer.validated_data["token"]
        password = serializer.validated_data["password"]

        inv = MentorInvitation.objects.select_for_update().filter(token_hash=_hash_token(raw_token)).first()
        if inv is None:
            raise ValidationError({"token": ["Invalid or unknown invitation token."]})
        if inv.status == MentorInvitation.Status.REVOKED:
            raise ValidationError({"token": ["This invitation has been revoked."]})
        if inv.status == MentorInvitation.Status.ACCEPTED:
            raise ValidationError({"token": ["This invitation has already been used."]})
        if inv.expires_at < timezone.now() or inv.status == MentorInvitation.Status.EXPIRED:
            if inv.status != MentorInvitation.Status.EXPIRED:
                inv.status = MentorInvitation.Status.EXPIRED
                inv.save(update_fields=["status"])
                record_audit(
                    "mentor.invitation_expired",
                    outcome=AuditLog.Outcome.FAILED,
                    actor_identifier=inv.email,
                    target_type="mentor_invitation",
                    target_id=inv.id,
                    request=request,
                )
            raise ValidationError({"token": ["This invitation has expired."]})

        if User.objects.filter(email__iexact=inv.email).exists():
            raise ValidationError({"email": ["An account with this email already exists."]})

        full_name = f"{inv.first_name} {inv.last_name}".strip()
        candidate = User(email=inv.email, full_name=full_name)
        password_validation.validate_password(password, user=candidate)

        user = User.objects.create_user(email=inv.email, password=password, full_name=full_name)
        assign_role(user, ROLE_MENTOR)
        inv.status = MentorInvitation.Status.ACCEPTED
        inv.accepted_at = timezone.now()
        inv.save(update_fields=["status", "accepted_at"])

        record_audit(
            "mentor.invitation_accepted",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=user,
            target_type="mentor_invitation",
            target_id=inv.id,
            request=request,
            metadata={"email": user.email},
        )
        return envelope({"user": UserSerializer(user).data, "accepted": True}, status=status.HTTP_201_CREATED)


class AdminMentorCreateView(APIView):
    permission_classes = [IsAdminRole]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_mentors"

    @extend_schema(request=DirectMentorCreateSerializer, summary="Admin-only direct mentor creation with temporary password")
    @transaction.atomic
    def post(self, request):
        serializer = DirectMentorCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        v = serializer.validated_data
        full_name = f"{v.get('first_name', '')} {v.get('last_name', '')}".strip()

        user = User.objects.create_user(
            email=v["email"],
            password=v["temporary_password"],
            full_name=full_name,
        )
        assign_role(user, ROLE_MENTOR)
        UserSecurityProfile.objects.update_or_create(user=user, defaults={"must_change_password": True})

        record_audit(
            "mentor.account_created",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="user",
            target_id=user.id,
            request=request,
            metadata={"email": user.email, "must_change_password": True},
        )
        return envelope(
            {**UserSerializer(user).data, "is_active": user.is_active, "must_change_password": True},
            status=status.HTTP_201_CREATED,
        )


class AdminMentorListView(APIView):
    permission_classes = [IsAdminRole]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_mentors"

    @extend_schema(summary="Admin-only paginated list of mentors and assignment counts")
    def get(self, request):
        qs = (
            User.objects.filter(groups__name=ROLE_MENTOR)
            .prefetch_related("groups")
            .annotate(
                active_assignments=Count(
                    "mentor_workspace_accesses",
                    filter=Q(mentor_workspace_accesses__status=MentorWorkspaceAccess.Status.ACTIVE),
                    distinct=True,
                )
            )
            .order_by("-created_at")
            .distinct()
        )
        if request.query_params.get("q"):
            q = request.query_params["q"].strip()
            qs = qs.filter(Q(email__icontains=q) | Q(full_name__icontains=q))
        if request.query_params.get("status") == "active":
            qs = qs.filter(is_active=True)
        elif request.query_params.get("status") == "inactive":
            qs = qs.filter(is_active=False)

        try:
            page = max(1, int(request.query_params.get("page", 1)))
            page_size = min(100, max(1, int(request.query_params.get("page_size", 25))))
        except ValueError as exc:
            raise ValidationError({"page": ["page and page_size must be integers."]}) from exc

        total = qs.count()
        items = qs[(page - 1) * page_size : page * page_size]

        results = []
        for u in items:
            first, last = _split_name(u.full_name)
            results.append({
                "id": str(u.id),
                "email": u.email,
                "first_name": first,
                "last_name": last,
                "full_name": u.full_name,
                "is_active": u.is_active,
                "date_joined": u.created_at.isoformat(),
                "last_login": u.last_login.isoformat() if u.last_login else None,
                "active_assignments": u.active_assignments,
                "roles": get_user_roles(u),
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


class AdminMentorDetailView(APIView):
    permission_classes = [IsAdminRole]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_mentors"

    @extend_schema(summary="Admin-only safe mentor details and workspace assignment summaries")
    def get(self, request, mentor_id):
        mentor = get_object_or_404(User.objects.prefetch_related("groups"), pk=mentor_id)
        if not has_role(mentor, ROLE_MENTOR):
            raise ValidationError({"mentor_id": ["User does not have the mentor role."]})

        grants = (
            MentorWorkspaceAccess.objects.filter(mentor=mentor)
            .select_related("workspace", "workspace__owner")
            .order_by("-granted_at")
        )
        assignments = [
            {
                "access_id": str(g.id),
                "workspace_id": str(g.workspace_id),
                "business_name": g.workspace.name,
                "owner_name": g.workspace.owner.full_name or g.workspace.owner.email,
                "owner_email": g.workspace.owner.email,
                "can_view_profile": g.can_view_profile,
                "can_view_reports": g.can_view_reports,
                "can_view_financials": g.can_view_financials,
                "can_view_tasks": g.can_view_tasks,
                "can_comment": g.can_comment,
                "granted_at": g.granted_at.isoformat(),
                "revoked_at": g.revoked_at.isoformat() if g.revoked_at else None,
                "status": g.status,
            }
            for g in grants
        ]
        first, last = _split_name(mentor.full_name)
        return envelope({
            "id": str(mentor.id),
            "email": mentor.email,
            "first_name": first,
            "last_name": last,
            "full_name": mentor.full_name,
            "is_active": mentor.is_active,
            "roles": get_user_roles(mentor),
            "date_joined": mentor.created_at.isoformat(),
            "last_login": mentor.last_login.isoformat() if mentor.last_login else None,
            "active_assignment_count": sum(1 for a in assignments if a["status"] == MentorWorkspaceAccess.Status.ACTIVE),
            "assignments": assignments,
        })


class AdminMentorAssignmentCreateView(APIView):
    permission_classes = [IsAdminRole]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_mentors"

    @extend_schema(request=AdminAssignMentorSerializer, summary="Admin-only audited mentor workspace assignment")
    def post(self, request):
        serializer = AdminAssignMentorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        v = serializer.validated_data
        ws = get_object_or_404(Workspace, pk=v["workspace_id"])
        mentor = get_object_or_404(User, pk=v["mentor_id"], is_active=True)
        if not has_role(mentor, ROLE_MENTOR):
            raise ValidationError({"mentor_id": ["Target user must have the mentor role."]})
        if MentorWorkspaceAccess.objects.filter(workspace=ws, mentor=mentor, status=MentorWorkspaceAccess.Status.ACTIVE).exists():
            raise ValidationError({"mentor_id": ["Mentor already has active access to this workspace."]})

        access = MentorWorkspaceAccess.objects.create(
            workspace=ws,
            mentor=mentor,
            granted_by=request.user,
            status=MentorWorkspaceAccess.Status.ACTIVE,
            can_view_profile=v["can_view_profile"],
            can_view_reports=v["can_view_reports"],
            can_view_financials=v["can_view_financials"],
            can_view_tasks=v["can_view_tasks"],
            can_comment=v["can_comment"],
        )
        record_audit(
            "mentor.assignment_created",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="mentor_access",
            target_id=access.id,
            workspace=ws,
            request=request,
            metadata={"mentor_email": mentor.email, "reason": v["reason"]},
        )
        return envelope({"access_id": str(access.id), "status": access.status}, status=status.HTTP_201_CREATED)


class AdminMentorAssignmentRevokeView(APIView):
    permission_classes = [IsAdminRole]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_mentors"

    @extend_schema(summary="Admin-only revoke a mentor workspace assignment")
    def post(self, request, access_id):
        access = get_object_or_404(MentorWorkspaceAccess.objects.select_related("workspace", "mentor"), pk=access_id)
        if access.status != MentorWorkspaceAccess.Status.REVOKED:
            access.status = MentorWorkspaceAccess.Status.REVOKED
            access.revoked_at = timezone.now()
            access.save(update_fields=["status", "revoked_at", "updated_at"])
            record_audit(
                "mentor.assignment_revoked",
                outcome=AuditLog.Outcome.SUCCESS,
                actor=request.user,
                target_type="mentor_access",
                target_id=access.id,
                workspace=access.workspace,
                request=request,
                metadata={"mentor_email": access.mentor.email},
            )
        return envelope({"access_id": str(access.id), "status": access.status})


class AdminWorkspaceSummaryListView(APIView):
    permission_classes = [IsAdminRole]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_mentors"

    @extend_schema(summary="Admin-only safe list of workspaces for mentor assignment")
    def get(self, request):
        qs = Workspace.objects.select_related("owner").order_by("-created_at")[:200]
        return envelope([
            {
                "id": str(w.id),
                "name": w.name,
                "owner_email": w.owner.email,
            }
            for w in qs
        ])
