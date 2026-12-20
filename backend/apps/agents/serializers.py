from __future__ import annotations

from rest_framework import serializers

from apps.agents.models import AgentExecution, AnalysisRun
from apps.agents.registry import ALL_GOALS, LABELS, MODULE_ORDER
from apps.businesses.services import latest_version


def _classify_execution_error(obj: AgentExecution) -> tuple[str | None, str | None]:
    if obj.status in {"not_started", "queued", "running", "completed", "skipped"}:
        return None, None
    err = obj.error if isinstance(obj.error, dict) else {}
    code = str(err.get("code") or err.get("error_code") or "").lower()
    msg = str(err.get("message") or "").lower()

    if obj.status == "needs_input" or obj.missing_inputs or "missing_input" in code:
        return "MISSING_REQUIRED_INPUT", "fix_missing_details"
    if "blocked" in code or "dependency" in code or "waiting for" in msg:
        return "DEPENDENCY_FAILURE", "wait_for_dependencies"
    if "invalid" in code or "validation" in code:
        return "INVALID_INPUT", "fix_missing_details"
    if any(k in code for k in ("unauthorized", "forbidden", "auth", "permission")):
        return "AUTHENTICATION_OR_PERMISSION_ERROR", "reauthenticate"
    if any(k in code for k in ("not_configured", "paid_calls", "api_key", "config", "search_unavailable")):
        return "PROVIDER_CONFIGURATION_ERROR", "contact_admin"
    if any(k in code for k in ("no_verified", "insufficient", "no_data")):
        return "NO_VERIFIED_DATA", "review_limitations"
    if any(k in code for k in ("timeout", "rate_limit", "429", "502", "503", "504", "connect", "network", "temporary")) or any(
        k in msg for k in ("timed out", "timeout", "rate limit", "temporarily", "connection")
    ):
        return "TEMPORARY_API_FAILURE", "retry_agent"
    return "TEMPORARY_API_FAILURE", "retry_agent"


class AgentExecutionSerializer(serializers.ModelSerializer):
    label = serializers.SerializerMethodField()
    error_category = serializers.SerializerMethodField()
    recovery_action = serializers.SerializerMethodField()

    class Meta:
        model = AgentExecution
        fields = [
            "id", "run", "agent_key", "label", "status", "attempt", "is_current", "input_version", "output", "error",
            "error_category", "recovery_action", "warnings",
            "missing_inputs", "prompt_version", "schema_version", "provider", "external_calls", "is_demo", "created_at",
            "started_at", "finished_at", "duration_ms",
        ]

    def get_label(self, obj) -> str:
        return LABELS.get(obj.agent_key, obj.agent_key)

    def get_error_category(self, obj) -> str | None:
        category, _ = _classify_execution_error(obj)
        return category

    def get_recovery_action(self, obj) -> str | None:
        _, action = _classify_execution_error(obj)
        return action


class AgentExecutionSummarySerializer(AgentExecutionSerializer):
    class Meta(AgentExecutionSerializer.Meta):
        fields = [f for f in AgentExecutionSerializer.Meta.fields if f != "output"]


class AnalysisRunSerializer(serializers.ModelSerializer):
    business_id = serializers.UUIDField(source="workspace_id", read_only=True)
    profile_revision = serializers.IntegerField(source="profile_version.revision", read_only=True)
    modules = serializers.SerializerMethodField()
    report_id = serializers.SerializerMethodField()
    is_outdated = serializers.SerializerMethodField()

    class Meta:
        model = AnalysisRun
        fields = [
            "id", "business_id", "profile_version", "profile_revision", "goals", "question", "trigger", "status", "routing", "summary",
            "external_calls_used", "pass_count", "is_demo", "is_outdated", "created_at", "started_at", "finished_at", "modules", "report_id",
        ]

    def get_modules(self, obj) -> list[dict]:
        include_output = self.context.get("include_output", False)
        executions = sorted(obj.executions.filter(is_current=True), key=lambda e: MODULE_ORDER.index(e.agent_key))
        serializer = AgentExecutionSerializer if include_output else AgentExecutionSummarySerializer
        return serializer(executions, many=True).data

    def get_report_id(self, obj) -> str | None:
        report = obj.reports.order_by("-version").first()
        return str(report.id) if report else None

    def get_is_outdated(self, obj) -> bool:
        latest = latest_version(obj.workspace)
        if latest is not None and latest.id != obj.profile_version_id:
            return True
        return False


class AnalysisRunCreateSerializer(serializers.Serializer):
    profile_version_id = serializers.UUIDField(required=False)
    goals = serializers.ListField(child=serializers.ChoiceField(choices=ALL_GOALS), min_length=1)
    question = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")


class RetrySerializer(serializers.Serializer):
    modules = serializers.ListField(child=serializers.ChoiceField(choices=MODULE_ORDER), min_length=1)
