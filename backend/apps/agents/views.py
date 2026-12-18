from __future__ import annotations

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.agents.models import AgentExecution, AnalysisRun, ProviderUsage, RuntimeFlag
from apps.agents.orchestrator import SEARCH_FAILURE_FLAG, create_run, retry_modules
from apps.agents.prompts import available_prompts
from apps.agents.providers.llm import get_llm_provider
from apps.agents.providers.search import get_search_provider
from apps.agents.registry import describe_agents
from apps.agents.serializers import (
    AgentExecutionSerializer,
    AgentExecutionSummarySerializer,
    AnalysisRunCreateSerializer,
    AnalysisRunSerializer,
    RetrySerializer,
)
from apps.businesses.models import ProfileVersion
from apps.businesses.services import latest_version
from apps.common.envelope import envelope
from apps.common.scoping import WorkspaceScopedMixin


class AnalysisRunListCreateView(WorkspaceScopedMixin, APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "analysis"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    @extend_schema(responses=AnalysisRunSerializer(many=True), summary="Analysis execution history")
    def get(self, request, business_id):
        runs = self.get_workspace().analysis_runs.select_related("profile_version").prefetch_related("executions")[:50]
        return envelope(AnalysisRunSerializer(runs, many=True).data)

    @extend_schema(
        request=AnalysisRunCreateSerializer,
        responses={202: AnalysisRunSerializer},
        parameters=[OpenApiParameter("Idempotency-Key", str, OpenApiParameter.HEADER, required=False)],
        summary="Start an analysis run (returns 202 with run id)",
    )
    def post(self, request, business_id):
        workspace = self.get_workspace()
        serializer = AnalysisRunCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data.get("profile_version_id"):
            version = ProfileVersion.objects.filter(id=data["profile_version_id"], workspace=workspace).first()
            if version is None:
                raise ValidationError({"profile_version_id": ["Unknown profile version for this business."]})
        else:
            version = latest_version(workspace)
            if version is None:
                raise ValidationError({"profile_version_id": ["Confirm the business profile before starting analysis."]})
        key = request.headers.get("Idempotency-Key", "").strip() or None
        if key and len(key) > 128:
            raise ValidationError({"Idempotency-Key": ["Must be 128 characters or fewer."]})
        run, created = create_run(
            workspace=workspace, user=request.user, profile_version=version, goals=data["goals"], question=data.get("question", ""), request_key=key
        )
        run.refresh_from_db()
        warnings = [] if created else ["An identical request with this Idempotency-Key already exists; returning that run."]
        return envelope(AnalysisRunSerializer(run).data, status=status.HTTP_202_ACCEPTED, warnings=warnings)


class AnalysisRunDetailView(APIView):
    @extend_schema(responses=AnalysisRunSerializer, summary="Run status, module states, partial outputs and errors")
    def get(self, request, run_id):
        run = get_object_or_404(AnalysisRun.objects.select_related("profile_version"), id=run_id, workspace__owner=request.user)
        return envelope(AnalysisRunSerializer(run, context={"include_output": True}).data)


class AnalysisRunRetryView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "analysis"

    @extend_schema(request=RetrySerializer, responses={202: AnalysisRunSerializer}, summary="Retry selected modules (and their dependants only)")
    def post(self, request, run_id):
        run = get_object_or_404(AnalysisRun, id=run_id, workspace__owner=request.user)
        serializer = RetrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        retry_modules(run, serializer.validated_data["modules"], request.user)
        run.refresh_from_db()
        return envelope(AnalysisRunSerializer(run).data, status=status.HTTP_202_ACCEPTED)


class ExecutionHistoryView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=AgentExecutionSummarySerializer(many=True), summary="All agent executions (every attempt)")
    def get(self, request, business_id):
        qs = AgentExecution.objects.filter(workspace=self.get_workspace()).order_by("-created_at")
        if request.query_params.get("agent"):
            qs = qs.filter(agent_key=request.query_params["agent"])
        return envelope(AgentExecutionSummarySerializer(qs[:200], many=True).data)


class ExecutionDetailView(APIView):
    @extend_schema(responses=AgentExecutionSerializer, summary="One agent execution with output")
    def get(self, request, execution_id):
        execution = get_object_or_404(AgentExecution, id=execution_id, workspace__owner=request.user)
        return envelope(AgentExecutionSerializer(execution).data)


class AgentRegistryView(APIView):
    @extend_schema(summary="The six specialist agents and their contracts")
    def get(self, request):
        return envelope({"agents": describe_agents(), "prompts": available_prompts(), "orchestrator": "Coordination layer (not a specialist agent)."})


class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(summary="Liveness check")
    def get(self, request):
        return envelope({"status": "ok", "time": timezone.now().isoformat()})


class SystemStatusView(APIView):
    @extend_schema(summary="Provider configuration status (no secrets) and usage today")
    def get(self, request):
        from apps.jobs.models import BackgroundJob
        from apps.requirements.services import coverage_info

        cfg = settings.GUIDAI
        start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
        usage = ProviderUsage.objects.filter(user=request.user, created_at__gte=start)
        search = get_search_provider()
        return envelope(
            {
                "demo_mode": cfg["DEMO_MODE"],
                "paid_calls_enabled": cfg["ENABLE_PAID_CALLS"],
                "llm": get_llm_provider().status(),
                "search": search.status(),
                "search_failure_simulated": cfg["DEMO_MODE"] and RuntimeFlag.get_bool(SEARCH_FAILURE_FLAG),
                "dev_tools": cfg["DEV_TOOLS"],
                "limits": {
                    "external_calls_per_run": cfg["RUN"]["MAX_EXTERNAL_CALLS_PER_RUN"],
                    "timeout_seconds": cfg["RUN"]["EXTERNAL_CALL_TIMEOUT_SECONDS"],
                    "transient_retries": cfg["RUN"]["TRANSIENT_RETRIES"],
                    "daily_llm_calls": cfg["USAGE"]["DAILY_LLM_CALLS_PER_USER"],
                    "daily_search_calls": cfg["USAGE"]["DAILY_SEARCH_CALLS_PER_USER"],
                },
                "usage_today": {
                    "llm_calls": usage.filter(kind="llm").count(),
                    "search_calls": usage.filter(kind="search").count(),
                    "tokens": sum(u.prompt_tokens + u.completion_tokens for u in usage.filter(kind="llm")),
                },
                "requirements_coverage": coverage_info(),
                "worker": {
                    "queued_jobs": BackgroundJob.objects.filter(status="queued").count(),
                    "running_jobs": BackgroundJob.objects.filter(status="running").count(),
                    "eager_mode": cfg["JOBS"]["EAGER"],
                },
                "sandbox_connector_enabled": cfg["ENABLE_SANDBOX_CONNECTOR"],
            }
        )


class DevSearchFailureView(APIView):
    """Development-only toggle used to verify failure recovery (PRD §27.3 step 4). Disabled outside demo/test mode."""

    @extend_schema(summary="[Dev only] Simulate a search outage in demo mode")
    def post(self, request):
        if not settings.GUIDAI["DEV_TOOLS"]:
            raise NotFound()
        enabled = bool(request.data.get("enabled"))
        RuntimeFlag.set_bool(SEARCH_FAILURE_FLAG, enabled)
        return envelope({"search_failure_simulated": enabled})
