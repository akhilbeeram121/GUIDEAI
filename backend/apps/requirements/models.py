from __future__ import annotations

import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class ApplicabilityLabel(models.TextChoices):
    """PRD §15.2 applicability labels."""

    MANDATORY_VERIFIED = "mandatory_verified", "Mandatory — verified"
    CONDITIONAL = "conditional", "Conditional"
    RECOMMENDED = "recommended", "Recommended"
    NOT_APPLICABLE = "not_applicable", "Not applicable based on current information"
    NEEDS_CONFIRMATION = "needs_confirmation", "Needs confirmation"


class RequirementLibraryEntry(models.Model):
    """A reviewed requirement or scheme record with its official source (Phase 2 reviewed library)."""

    class Kind(models.TextChoices):
        REGISTRATION = "registration", "Registration / licence"
        TAX = "tax", "Tax registration"
        LABOUR = "labour", "Labour law"
        LABELLING = "labelling", "Labelling / packaging"
        LOCAL_PERMIT = "local_permit", "Local permit"
        SCHEME = "scheme", "Government scheme"

    class Level(models.TextChoices):
        CENTRAL = "central", "Central (national)"
        STATE = "state", "State"
        LOCAL = "local", "Local / municipal"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    key = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    level = models.CharField(max_length=20, choices=Level.choices)
    country = models.CharField(max_length=60, default="India")
    state = models.CharField(max_length=80, blank=True)
    city = models.CharField(max_length=80, blank=True)
    activities = models.JSONField(default=list, help_text='Activity keys this entry covers, or ["*"].')
    evaluator = models.CharField(max_length=60, help_text="Deterministic applicability rule in apps.requirements.rules.")
    summary = models.TextField()
    conditions = models.JSONField(default=list)
    documents = models.JSONField(default=list)
    process = models.TextField(blank=True)
    official_url = models.URLField(max_length=500)
    source_title = models.CharField(max_length=300)
    source_url = models.URLField(max_length=500)
    source_publisher = models.CharField(max_length=200)
    fees_time = models.TextField(blank=True, help_text="Only values stated in the cited source.")
    warnings = models.JSONField(default=list)
    rule_params = models.JSONField(default=dict, blank=True)
    reviewed_at = models.DateField(help_text="Date the official source was last checked.")
    reviewed_by = models.CharField(max_length=120, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    last_check_status = models.CharField(max_length=60, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["level", "name"]

    def __str__(self) -> str:
        return self.name

    @property
    def review_due_on(self):
        return self.reviewed_at + timedelta(days=settings.GUIDAI["REQUIREMENTS"]["STALE_AFTER_DAYS"])

    def is_stale(self, today=None) -> bool:
        today = today or timezone.localdate()
        return today > self.review_due_on


class LibraryPassage(models.Model):
    """Indexed passage of a reviewed library entry used for retrieval (RAG)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entry = models.ForeignKey(RequirementLibraryEntry, on_delete=models.CASCADE, related_name="passages")
    ordinal = models.PositiveIntegerField()
    heading = models.CharField(max_length=120)
    text = models.TextField()

    class Meta:
        ordering = ["entry", "ordinal"]
        constraints = [models.UniqueConstraint(fields=["entry", "ordinal"], name="uniq_passage_ordinal")]


class BusinessRequirement(models.Model):
    """A requirement evaluated for one business (PRD §15.3, §17 BusinessRequirement, FR-011)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="requirements")
    execution = models.ForeignKey("agents.AgentExecution", null=True, blank=True, on_delete=models.SET_NULL, related_name="requirements")
    library_entry = models.ForeignKey(RequirementLibraryEntry, null=True, blank=True, on_delete=models.SET_NULL, related_name="business_requirements")
    kind = models.CharField(max_length=20, default="registration")
    name = models.CharField(max_length=200)
    jurisdiction = models.CharField(max_length=200)
    status = models.CharField(max_length=30, choices=ApplicabilityLabel.choices)
    reason = models.TextField()
    conditions = models.JSONField(default=list)
    documents = models.JSONField(default=list)
    process = models.TextField(blank=True)
    official_url = models.URLField(max_length=500, blank=True)
    source_title = models.CharField(max_length=300, blank=True)
    verified_at = models.DateField(null=True, blank=True)
    fees_time = models.TextField(blank=True)
    warnings = models.JSONField(default=list)
    missing_facts = models.JSONField(default=list)
    next_action = models.TextField(blank=True)
    is_stale = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class ComplianceChecklistItem(models.Model):
    """Persisted user progress for a deterministic compliance requirement (R3)."""

    class ProgressStatus(models.TextChoices):
        NOT_STARTED = "not_started", "Not started"
        IN_PROGRESS = "in_progress", "In progress"
        SUBMITTED = "submitted", "Submitted"
        COMPLETED = "completed", "Completed"
        BLOCKED = "blocked", "Blocked"
        NOT_APPLICABLE = "not_applicable", "Not applicable"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="compliance_checklist_items")
    requirement_id = models.SlugField(max_length=100)
    status = models.CharField(max_length=20, choices=ProgressStatus.choices, default=ProgressStatus.NOT_STARTED)
    applicability = models.CharField(max_length=30, blank=True)
    notes = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    document_checklist = models.JSONField(default=dict, blank=True)
    last_verified_at = models.DateField(null=True, blank=True)
    needs_review = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["workspace", "requirement_id"], name="uniq_workspace_compliance_item")
        ]

    def __str__(self) -> str:
        return f"{self.workspace_id}:{self.requirement_id} ({self.status})"
