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


class BusinessViabilityAssessment(models.Model):
    """Deterministic, evidence-based viability score & decision linked to an AnalysisRun."""

    class Decision(models.TextChoices):
        YES = "yes", "Proceed with current plan"
        NO = "no", "Revise plan before investing"
        PENDING = "pending", "Decision pending"

    class Confidence(models.TextChoices):
        HIGH = "high_confidence", "High Confidence"
        MODERATE = "moderate_confidence", "Moderate Confidence"
        LOW = "low_confidence", "Low Confidence"
        INSUFFICIENT = "insufficient_evidence", "Insufficient Evidence"

    class EvaluationStatus(models.TextChoices):
        COMPLETED = "completed", "Completed"
        INCOMPLETE = "incomplete", "Incomplete"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="viability_assessments")
    analysis = models.ForeignKey("agents.AnalysisRun", on_delete=models.CASCADE, related_name="viability_assessments")
    report = models.ForeignKey("reports.BusinessReport", null=True, blank=True, on_delete=models.SET_NULL, related_name="viability_assessments")
    profile_version = models.ForeignKey("businesses.ProfileVersion", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    overall_score = models.FloatField(null=True, blank=True)
    classification = models.CharField(max_length=40, blank=True)
    market_score = models.FloatField(null=True, blank=True)
    financial_score = models.FloatField(null=True, blank=True)
    competition_score = models.FloatField(null=True, blank=True)
    operational_score = models.FloatField(null=True, blank=True)
    compliance_score = models.FloatField(null=True, blank=True)
    risk_score = models.FloatField(null=True, blank=True)

    category_details = models.JSONField(default=dict)
    evidence_confidence = models.CharField(max_length=32, choices=Confidence.choices, default=Confidence.INSUFFICIENT)
    confidence_details = models.JSONField(default=dict)
    decision = models.CharField(max_length=24, choices=Decision.choices, default=Decision.PENDING)
    decision_summary = models.TextField(blank=True)
    decision_reasons = models.JSONField(default=list)
    strengths = models.JSONField(default=list)
    weaknesses = models.JSONField(default=list)
    recommended_improvements = models.JSONField(default=list)
    critical_blockers = models.JSONField(default=list)
    missing_information = models.JSONField(default=list)
    evidence_references = models.JSONField(default=list)
    scoring_version = models.CharField(max_length=32, default="viability.v1")
    evaluation_status = models.CharField(max_length=24, choices=EvaluationStatus.choices, default=EvaluationStatus.INCOMPLETE)
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["analysis", "scoring_version"], name="uniq_viability_analysis_version"),
        ]
