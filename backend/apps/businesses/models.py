from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class Workspace(models.Model):
    """A business workspace owned by one user (PRD §18.3 Workspace; FR-001, FR-019)."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    class OnboardingStatus(models.TextChoices):
        NOT_STARTED = "not_started", "Not started"
        IN_PROGRESS = "in_progress", "In progress"
        AWAITING_REVIEW = "awaiting_review", "Awaiting review"
        CONFIRMED = "confirmed", "Confirmed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="workspaces")
    name = models.CharField(max_length=120)
    currency = models.CharField(max_length=3, default="INR")
    locale = models.CharField(max_length=16, default="en-IN")
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    onboarding_status = models.CharField(
        max_length=20, choices=OnboardingStatus.choices, default=OnboardingStatus.NOT_STARTED
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["owner", "status"])]

    def __str__(self) -> str:
        return self.name

    @property
    def short_id(self) -> str:
        return f"BUS-{str(self.id)[:8].upper()}"


class BusinessProfile(models.Model):
    """The current working (draft) profile with per-fact provenance (PRD §17 BusinessProfile)."""

    workspace = models.OneToOneField(Workspace, on_delete=models.CASCADE, related_name="profile")
    facts = models.JSONField(default=dict, blank=True)
    onboarding_state = models.JSONField(default=dict, blank=True)
    draft_revision = models.PositiveIntegerField(default=0)
    based_on_version = models.ForeignKey(
        "businesses.ProfileVersion", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Profile for {self.workspace_id}"


class ProfileVersion(models.Model):
    """An immutable, confirmed profile snapshot (PRD §18.3 ProfileVersion)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="profile_versions")
    revision = models.PositiveIntegerField()
    data = models.JSONField()
    facts = models.JSONField()
    completeness = models.FloatField(default=0)
    change_summary = models.JSONField(default=list, blank=True)
    confirmed_at = models.DateTimeField()
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-revision"]
        constraints = [models.UniqueConstraint(fields=["workspace", "revision"], name="uniq_profile_revision")]

    def __str__(self) -> str:
        return f"{self.workspace_id} r{self.revision}"
