from __future__ import annotations

from zoneinfo import available_timezones

from rest_framework import serializers

from apps.businesses.models import ProfileVersion, Workspace
from apps.businesses.profile_schema import canonical_dict, completeness
from apps.common.money import SUPPORTED_CURRENCIES

_TIMEZONES = None


def _valid_timezones() -> set[str]:
    global _TIMEZONES
    if _TIMEZONES is None:
        _TIMEZONES = available_timezones()
    return _TIMEZONES


class WorkspaceCreateSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=2, max_length=120)
    currency = serializers.ChoiceField(choices=SUPPORTED_CURRENCIES, default="INR")
    timezone = serializers.CharField(max_length=64, default="Asia/Kolkata")
    locale = serializers.CharField(max_length=16, default="en-IN")

    def validate_name(self, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise serializers.ValidationError("Enter a business name of at least 2 characters.")
        return value

    def validate_timezone(self, value: str) -> str:
        if value not in _valid_timezones():
            raise serializers.ValidationError("Choose a valid IANA time zone, for example Asia/Kolkata.")
        return value


class WorkspaceUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=2, max_length=120, required=False)
    currency = serializers.ChoiceField(choices=SUPPORTED_CURRENCIES, required=False)
    timezone = serializers.CharField(max_length=64, required=False)
    locale = serializers.CharField(max_length=16, required=False)
    status = serializers.ChoiceField(choices=Workspace.Status.choices, required=False)
    facts = serializers.DictField(child=serializers.JSONField(allow_null=True), required=False)
    unknown = serializers.ListField(child=serializers.CharField(max_length=60), required=False)

    def validate_timezone(self, value: str) -> str:
        if value not in _valid_timezones():
            raise serializers.ValidationError("Choose a valid IANA time zone, for example Asia/Kolkata.")
        return value


class WorkspaceListSerializer(serializers.ModelSerializer):
    short_id = serializers.CharField(read_only=True)
    completeness = serializers.SerializerMethodField()
    latest_revision = serializers.SerializerMethodField()
    location = serializers.SerializerMethodField()

    class Meta:
        model = Workspace
        fields = ["id", "short_id", "name", "currency", "locale", "timezone", "status", "onboarding_status", "created_at", "updated_at", "completeness", "latest_revision", "location"]

    def get_completeness(self, obj) -> float:
        return completeness(obj.profile.facts) if hasattr(obj, "profile") else 0.0

    def get_latest_revision(self, obj) -> int | None:
        version = obj.profile_versions.order_by("-revision").first()
        return version.revision if version else None

    def get_location(self, obj) -> str:
        from apps.businesses.dashboard import workspace_location_label

        return workspace_location_label(obj)


class WorkspaceDetailSerializer(WorkspaceListSerializer):
    profile = serializers.SerializerMethodField()

    class Meta(WorkspaceListSerializer.Meta):
        fields = WorkspaceListSerializer.Meta.fields + ["profile"]

    def get_profile(self, obj) -> dict:
        from apps.businesses.services import profile_state

        facts = obj.profile.facts
        return {"facts": facts, "canonical": canonical_dict(facts), "state": profile_state(obj)}


class ProfileVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileVersion
        fields = ["id", "revision", "data", "facts", "completeness", "change_summary", "confirmed_at"]
