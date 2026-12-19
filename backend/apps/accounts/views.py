from __future__ import annotations

from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.http import HttpResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.accounts.audit_service import record_audit
from apps.accounts.models import AuditLog
from apps.accounts.role_service import ROLE_ENTREPRENEUR, assign_role
from apps.accounts.serializers import (
    AccountDeleteSerializer,
    LoginSerializer,
    PasswordChangeSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    UserSerializer,
)
from apps.accounts.services import delete_account, export_json
from apps.analytics.events import track
from apps.common.envelope import envelope
from apps.common.throttles import AuthLoginThrottle, AuthRegisterThrottle, UserScopedThrottle


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(summary="Set the CSRF cookie and return the token")
    def get(self, request):
        return envelope({"csrf_token": get_token(request)})


@method_decorator(csrf_protect, name="dispatch")
class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthRegisterThrottle]

    @extend_schema(request=RegisterSerializer, responses=UserSerializer, summary="Create an account and sign in")
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        from apps.accounts.models import User

        user = User.objects.create_user(
            email=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
            full_name=serializer.validated_data.get("full_name", ""),
        )
        assign_role(user, ROLE_ENTREPRENEUR)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        record_audit(
            "auth.register",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=user,
            target_type="user",
            target_id=user.id,
            request=request,
            metadata={"role": ROLE_ENTREPRENEUR},
        )
        return envelope(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthLoginThrottle]

    @extend_schema(request=LoginSerializer, responses=UserSerializer, summary="Sign in with email and password")
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower()
        user = authenticate(request, username=email, password=serializer.validated_data["password"])
        if user is None or not user.is_active:
            record_audit(
                "auth.login_failed",
                outcome=AuditLog.Outcome.FAILED,
                actor_identifier=email,
                target_type="user",
                target_id=email,
                request=request,
                metadata={"reason": "invalid_credentials_or_inactive"},
            )
            raise AuthenticationFailed("Email or password is incorrect.")
        login(request, user)
        record_audit(
            "auth.login_success",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=user,
            target_type="user",
            target_id=user.id,
            request=request,
        )
        return envelope(UserSerializer(user).data)


class LogoutView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses=None, summary="Sign out")
    def post(self, request):
        if getattr(request.user, "is_authenticated", False):
            record_audit(
                "auth.logout",
                outcome=AuditLog.Outcome.SUCCESS,
                actor=request.user,
                target_type="user",
                target_id=request.user.id,
                request=request,
            )
        logout(request)
        return envelope({"signed_out": True})


class MeView(APIView):
    @extend_schema(responses=UserSerializer, summary="Current user")
    def get(self, request):
        return envelope(UserSerializer(request.user).data)

    @extend_schema(request=ProfileUpdateSerializer, responses=UserSerializer, summary="Update account name")
    def patch(self, request):
        serializer = ProfileUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request.user.full_name = serializer.validated_data["full_name"]
        request.user.save(update_fields=["full_name"])
        return envelope(UserSerializer(request.user).data)


class PasswordChangeView(APIView):
    @extend_schema(request=PasswordChangeSerializer, responses=None, summary="Change password")
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data["current_password"]):
            raise ValidationError({"current_password": ["Current password is incorrect."]})
        from django.contrib.auth import password_validation

        password_validation.validate_password(serializer.validated_data["new_password"], user=request.user)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        update_session_auth_hash(request, request.user)
        return envelope({"changed": True})


class AccountExportView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "export"

    @extend_schema(responses={(200, "application/json"): dict}, summary="Download all account data as JSON")
    def get(self, request):
        payload = export_json(request.user)
        track("account_exported", user=request.user)
        filename = f"guidai-account-export-{timezone.now():%Y%m%d-%H%M%S}.json"
        response = HttpResponse(payload, content_type="application/json; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Cache-Control"] = "no-store"
        return response


class AccountDeleteView(APIView):
    @extend_schema(request=AccountDeleteSerializer, responses=None, summary="Permanently delete the account and all business data")
    def post(self, request):
        serializer = AccountDeleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data["password"]):
            raise ValidationError({"password": ["Password is incorrect."]})
        user = request.user
        track("account_deleted")
        logout(request)
        delete_account(user)
        return envelope({"deleted": True})
