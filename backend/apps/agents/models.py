from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class ExecutionStatus(models.TextChoices):
    """PRD §12.3 execution statuses."""

    NOT_STARTED = "not_started", "Not started"
    QUEUED = "queued", "Queued"
    RUNNING = "running", "Running"
    COMPLETED = "completed", "Completed"
    PARTIAL = "partial", "Partial"
    FAILED = "failed", "Failed"
    NEEDS_INPUT = "needs_input", "Needs input"


TERMINAL_STATUSES = {ExecutionStatus.COMPLETED, ExecutionStatus.PARTIAL, ExecutionStatus.FAILED, ExecutionStatus.NEEDS_INPUT}


class AnalysisRun(models.Model):
    """One orchestrated analysis request (PRD §18.3 AnalysisRun)."""

    class Trigger(models.TextChoices):
        USER = "user", "Started by user"
        CHAT = "chat", "Started from conversation"
        REVISION = "revision", "Roadmap revision"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="analysis_runs")
    profile_version = models.ForeignKey("businesses.ProfileVersion", on_delete=models.RESTRICT, related_name="analysis_runs")
    goals = models.JSONField(default=list)
    question = models.TextField(blank=True)
    trigger = models.CharField(max_length=20, choices=Trigger.choices, default=Trigger.USER)
    status = models.CharField(max_length=20, choices=ExecutionStatus.choices, default=ExecutionStatus.QUEUED)
    request_key = models.CharField(max_length=128, null=True, blank=True)
    payload_hash = models.CharField(max_length=64, blank=True)
    routing = models.JSONField(default=dict, blank=True)
    summary = models.JSONField(default=dict, blank=True)
    external_calls_used = models.PositiveIntegerField(default=0)
    pass_count = models.PositiveIntegerField(default=0)
    is_demo = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "request_key"],
                condition=models.Q(request_key__isnull=False),
                name="uniq_run_request_key",
            )
        ]


class AgentExecution(models.Model):
    """One attempt of one specialist module within a run (PRD §17 AgentExecution, §12.5)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(AnalysisRun, null=True, blank=True, on_delete=models.CASCADE, related_name="executions")
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="agent_executions")
    agent_key = models.CharField(max_length=60)
    status = models.CharField(max_length=20, choices=ExecutionStatus.choices, default=ExecutionStatus.QUEUED)
    attempt = models.PositiveIntegerField(default=1)
    is_current = models.BooleanField(default=True)
    input_version = models.CharField(max_length=120, blank=True)
    input = models.JSONField(default=dict, blank=True)
    output = models.JSONField(default=dict, blank=True)
    error = models.JSONField(default=dict, blank=True)
    warnings = models.JSONField(default=list, blank=True)
    missing_inputs = models.JSONField(default=list, blank=True)
    prompt_version = models.CharField(max_length=60, blank=True)
    schema_version = models.CharField(max_length=60, blank=True)
    provider = models.JSONField(default=dict, blank=True)
    external_calls = models.PositiveIntegerField(default=0)
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["run", "agent_key", "is_current"]), models.Index(fields=["workspace", "agent_key"])]


class ProviderUsage(models.Model):
    """External call accounting for token and API usage controls (PRD §12.4, §21)."""

    class Kind(models.TextChoices):
        LLM = "llm", "LLM"
        SEARCH = "search", "Search"
        FETCH = "fetch", "Fetch"

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    workspace = models.ForeignKey("businesses.Workspace", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    provider = models.CharField(max_length=60)
    model = models.CharField(max_length=120, blank=True)
    success = models.BooleanField(default=True)
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)
    duration_ms = models.PositiveIntegerField(default=0)
    error_code = models.CharField(max_length=60, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "kind", "created_at"])]


class EvaluationRun(models.Model):
    """Result of the AI evaluation pipeline (PRD §23.3–23.4)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mode = models.CharField(max_length=40)
    dataset_version = models.CharField(max_length=40)
    results = models.JSONField(default=list)
    summary = models.JSONField(default=dict)
    passed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class RuntimeFlag(models.Model):
    """Small key/value flags shared by web and worker processes.

    Used only by development tools (for example simulating a search outage in demo
    mode, PRD §27.3 step 4). Flags have no effect outside demo/test mode.
    """

    key = models.CharField(max_length=80, unique=True)
    value = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_bool(cls, key: str) -> bool:
        flag = cls.objects.filter(key=key).first()
        return bool(flag and flag.value.get("enabled"))

    @classmethod
    def set_bool(cls, key: str, enabled: bool) -> None:
        cls.objects.update_or_create(key=key, defaults={"value": {"enabled": enabled}})
