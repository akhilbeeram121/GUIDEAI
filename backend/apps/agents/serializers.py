from __future__ import annotations

from rest_framework import serializers

from apps.agents.models import AgentExecution, AnalysisRun
from apps.agents.registry import ALL_GOALS, LABELS, MODULE_ORDER


class AgentExecutionSerializer(serializers.ModelSerializer):
    label = serializers.SerializerMethodField()

    class Meta:
        model = AgentExecution
        fields = [
            "id", "run", "agent_key", "label", "status", "attempt", "is_current", "input_version", "output", "error", "warnings",
            "missing_inputs", "prompt_version", "schema_version", "provider", "external_calls", "is_demo", "created_at",
            "started_at", "finished_at", "duration_ms",
        ]

    def get_label(self, obj) -> str:
        return LABELS.get(obj.agent_key, obj.agent_key)


class AgentExecutionSummarySerializer(AgentExecutionSerializer):
    class Meta(AgentExecutionSerializer.Meta):
        fields = [f for f in AgentExecutionSerializer.Meta.fields if f != "output"]


class AnalysisRunSerializer(serializers.ModelSerializer):
    business_id = serializers.UUIDField(source="workspace_id", read_only=True)
    profile_revision = serializers.IntegerField(source="profile_version.revision", read_only=True)
    modules = serializers.SerializerMethodField()
    report_id = serializers.SerializerMethodField()

    class Meta:
        model = AnalysisRun
        fields = [
            "id", "business_id", "profile_version", "profile_revision", "goals", "question", "trigger", "status", "routing", "summary",
            "external_calls_used", "pass_count", "is_demo", "created_at", "started_at", "finished_at", "modules", "report_id",
        ]

    def get_modules(self, obj) -> list[dict]:
        include_output = self.context.get("include_output", False)
        executions = sorted(obj.executions.filter(is_current=True), key=lambda e: MODULE_ORDER.index(e.agent_key))
        serializer = AgentExecutionSerializer if include_output else AgentExecutionSummarySerializer
        return serializer(executions, many=True).data

    def get_report_id(self, obj) -> str | None:
        report = obj.reports.order_by("-version").first()
        return str(report.id) if report else None


class AnalysisRunCreateSerializer(serializers.Serializer):
    profile_version_id = serializers.UUIDField(required=False)
    goals = serializers.ListField(child=serializers.ChoiceField(choices=ALL_GOALS), min_length=1)
    question = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")


class RetrySerializer(serializers.Serializer):
    modules = serializers.ListField(child=serializers.ChoiceField(choices=MODULE_ORDER), min_length=1)
