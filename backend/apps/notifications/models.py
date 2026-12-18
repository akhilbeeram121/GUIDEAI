from __future__ import annotations

import uuid
from datetime import time

from django.conf import settings
from django.db import models


class NotificationPreference(models.Model):
    """Per-user, per-business notification preferences (FR-020). Reminders are opt-in."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_preferences")
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="notification_preferences")
    in_app_enabled = models.BooleanField(default=True)
    task_reminders = models.BooleanField(default=False)
    review_reminders = models.BooleanField(default=False)
    reminder_time = models.TimeField(default=time(9, 0))
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "workspace"], name="uniq_notification_pref")]


class Reminder(models.Model):
    """A user-controlled reminder schedule evaluated by the scheduler (FR-020)."""

    class Kind(models.TextChoices):
        TASK_DIGEST = "task_digest", "Tasks due digest"
        TASK = "task", "Single task reminder"
        WEEKLY_REVIEW = "weekly_review", "Weekly business review"
        REQUIREMENT_REVIEW = "requirement_review", "Requirements review"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reminders")
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="reminders")
    kind = models.CharField(max_length=30, choices=Kind.choices)
    task = models.ForeignKey("tasks.BusinessTask", null=True, blank=True, on_delete=models.CASCADE, related_name="reminders")
    title = models.CharField(max_length=200)
    local_time = models.TimeField(default=time(9, 0))
    weekdays = models.JSONField(default=list, blank=True, help_text="0=Monday … 6=Sunday; empty means every day.")
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    enabled = models.BooleanField(default=True)
    next_fire_at = models.DateTimeField(null=True, blank=True)
    last_fired_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["local_time", "created_at"]
        indexes = [models.Index(fields=["enabled", "next_fire_at"])]


class Notification(models.Model):
    """An in-app notification. ``dedupe_key`` guarantees one notification per occurrence."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    workspace = models.ForeignKey("businesses.Workspace", null=True, blank=True, on_delete=models.CASCADE, related_name="notifications")
    reminder = models.ForeignKey(Reminder, null=True, blank=True, on_delete=models.SET_NULL, related_name="notifications")
    kind = models.CharField(max_length=40)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    link = models.CharField(max_length=300, blank=True)
    dedupe_key = models.CharField(max_length=200, unique=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at"])]
