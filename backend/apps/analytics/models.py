from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class AnalyticsEvent(models.Model):
    """Product analytics event (PRD §25). Properties must not contain sensitive business details."""

    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=60)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    workspace = models.ForeignKey("businesses.Workspace", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    properties = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["name", "created_at"])]


class ForecastEvaluation(models.Model):
    """Forecast eligibility, backtest and decision record (FR-022, PRD §27.5)."""

    class Status(models.TextChoices):
        SHOWN = "shown", "Forecast shown"
        SUPPRESSED = "suppressed", "Suppressed — did not beat baseline"
        INELIGIBLE = "ineligible", "Insufficient history"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="forecasts")
    metric = models.CharField(max_length=40, default="monthly_sales")
    currency = models.CharField(max_length=3)
    method = models.CharField(max_length=60)
    baseline = models.CharField(max_length=60)
    status = models.CharField(max_length=20, choices=Status.choices)
    reason = models.TextField()
    history_start = models.DateField(null=True, blank=True)
    history_end = models.DateField(null=True, blank=True)
    months_used = models.PositiveIntegerField(default=0)
    series = models.JSONField(default=list)
    backtest = models.JSONField(default=list)
    mae_method = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    mae_baseline = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    forecast_month = models.DateField(null=True, blank=True)
    forecast_value = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    uncertainty = models.JSONField(default=dict)
    limitations = models.JSONField(default=list)
    thresholds = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
