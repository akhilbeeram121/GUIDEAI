from __future__ import annotations

from django.contrib.auth import password_validation
from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.role_service import get_user_roles


class UserSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    primary_role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "status", "created_at", "is_staff", "roles", "primary_role"]
        read_only_fields = fields

    def get_roles(self, obj) -> list[str]:
        return get_user_roles(obj)

    def get_primary_role(self, obj) -> str:
        roles = get_user_roles(obj)
        for preferred in ("admin", "mentor", "entrepreneur"):
            if preferred in roles:
                return preferred
        return roles[0] if roles else "entrepreneur"


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True)

    def validate_email(self, value: str) -> str:
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate(self, attrs):
        forbidden = {"role", "roles", "is_staff", "is_superuser"} & set(getattr(self, "initial_data", {}) or {})
        if forbidden:
            raise serializers.ValidationError({"role": ["Public registration cannot assign roles or privileges."]})
        candidate = User(email=attrs["email"], full_name=attrs.get("full_name", ""))
        password_validation.validate_password(attrs["password"], user=candidate)
        return attrs


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, max_length=128)


class ProfileUpdateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, allow_blank=True)


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8, max_length=128)


class AccountDeleteSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True)
    confirm = serializers.CharField()

    def validate_confirm(self, value: str) -> str:
        if value != "DELETE":
            raise serializers.ValidationError('Type DELETE to confirm account deletion.')
        return value
