from __future__ import annotations

import uuid

from django.db import models


class BusinessReport(models.Model):
    """Versioned analysis snapshot (PRD §17 BusinessReport; FR-013, FR-018). Never overwritten."""

    class Status(models.TextChoices):
        COMPLETE = "complete", "Complete"
        PARTIAL = "partial", "Partial"
        NEEDS_INPUT = "needs_input", "Needs input"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="reports")
    run = models.ForeignKey("agents.AnalysisRun", null=True, blank=True, on_delete=models.SET_NULL, related_name="reports")
    profile_version = models.ForeignKey("businesses.ProfileVersion", null=True, blank=True, on_delete=models.SET_NULL, related_name="reports")
    version = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices)
    title = models.CharField(max_length=200)
    sections = models.JSONField(default=dict)
    warnings = models.JSONField(default=list)
    assumptions = models.JSONField(default=list)
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        constraints = [models.UniqueConstraint(fields=["workspace", "version"], name="uniq_report_version")]
