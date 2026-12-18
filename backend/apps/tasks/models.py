from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class RoadmapVersion(models.Model):
    """A versioned roadmap plan (PRD §16, FR-012, FR-017). Revisions are proposals until approved."""

    class Status(models.TextChoices):
        PROPOSED = "proposed", "Proposed"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SUPERSEDED = "superseded", "Superseded"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="roadmap_versions")
    version = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROPOSED)
    source_run = models.ForeignKey("agents.AnalysisRun", null=True, blank=True, on_delete=models.SET_NULL, related_name="roadmap_versions")
    source_execution = models.ForeignKey("agents.AgentExecution", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    plan = models.JSONField(default=dict)
    rationale = models.TextField(blank=True)
    diff = models.JSONField(default=dict, blank=True)
    start_date = models.DateField(null=True, blank=True)
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decision_note = models.TextField(blank=True)

    class Meta:
        ordering = ["-version"]
        constraints = [models.UniqueConstraint(fields=["workspace", "version"], name="uniq_roadmap_version")]


class BusinessTask(models.Model):
    """An execution task (PRD §16.2 task fields; FR-015)."""

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not started"
        IN_PROGRESS = "in_progress", "In progress"
        BLOCKED = "blocked", "Blocked"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class Priority(models.TextChoices):
        CRITICAL = "critical", "Critical"
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    class Phase(models.TextChoices):
        DAYS_1_30 = "days_1_30", "Days 1–30"
        DAYS_31_60 = "days_31_60", "Days 31–60"
        DAYS_61_90 = "days_61_90", "Days 61–90"
        UNSCHEDULED = "unscheduled", "Unscheduled"

    class Origin(models.TextChoices):
        ROADMAP = "roadmap", "Roadmap"
        USER = "user", "Created by you"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="tasks")
    roadmap_version = models.ForeignKey(RoadmapVersion, null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks")
    spec_key = models.CharField(max_length=120, blank=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    rationale = models.TextField(blank=True)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.MEDIUM)
    priority_reason = models.CharField(max_length=300, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOT_STARTED)
    blocked_reason = models.CharField(max_length=500, blank=True)
    phase = models.CharField(max_length=20, choices=Phase.choices, default=Phase.UNSCHEDULED)
    due_start_day = models.PositiveIntegerField(null=True, blank=True)
    due_end_day = models.PositiveIntegerField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    effort = models.CharField(max_length=120, blank=True)
    success_criteria = models.TextField(blank=True)
    source_refs = models.JSONField(default=list, blank=True)
    notes = models.TextField(blank=True)
    origin = models.CharField(max_length=20, choices=Origin.choices, default=Origin.USER)
    order = models.PositiveIntegerField(default=0)
    dependencies = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="dependents")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["phase", "order", "created_at"]
        indexes = [models.Index(fields=["workspace", "status"]), models.Index(fields=["workspace", "spec_key"])]

    def __str__(self) -> str:
        return self.title
