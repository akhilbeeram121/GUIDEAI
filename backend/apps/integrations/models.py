from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class IntegrationConnection(models.Model):
    """A read-only data source for a business (FR-021). Never writes back to the source."""

    class Provider(models.TextChoices):
        CSV = "csv_upload", "CSV file import"
        SANDBOX = "sandbox_accounting", "Sandbox accounting connector (test adapter)"

    class Status(models.TextChoices):
        CONNECTED = "connected", "Connected"
        DISCONNECTED = "disconnected", "Disconnected"
        ERROR = "error", "Error"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="integrations")
    provider = models.CharField(max_length=40, choices=Provider.choices)
    display_name = models.CharField(max_length=120)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.CONNECTED)
    scopes = models.JSONField(default=list)
    credentials_encrypted = models.TextField(blank=True)
    account_label = models.CharField(max_length=200, blank=True)
    sync_cursor = models.CharField(max_length=200, blank=True)
    is_test_adapter = models.BooleanField(default=False)
    connected_at = models.DateTimeField(auto_now_add=True)
    disconnected_at = models.DateTimeField(null=True, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-connected_at"]

    @property
    def source_key(self) -> str:
        return f"{self.provider}:{self.id}"


class ImportBatch(models.Model):
    """A previewed import. Only confirmed valid rows are written (FR-021)."""

    class Status(models.TextChoices):
        PREVIEW = "preview", "Preview"
        COMMITTED = "committed", "Committed"
        DISCARDED = "discarded", "Discarded"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="import_batches")
    connection = models.ForeignKey(IntegrationConnection, on_delete=models.CASCADE, related_name="batches")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PREVIEW)
    filename = models.CharField(max_length=200, blank=True)
    rows = models.JSONField(default=list)
    summary = models.JSONField(default=dict)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    committed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class ImportedTransaction(models.Model):
    """Maps a source transaction ID to the record created from it (duplicate prevention)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="imported_transactions")
    connection = models.ForeignKey(IntegrationConnection, on_delete=models.CASCADE, related_name="imported_transactions")
    source_key = models.CharField(max_length=80)
    source_id = models.CharField(max_length=120)
    record = models.ForeignKey("finance.FinancialRecord", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    value_hash = models.CharField(max_length=64)
    last_values = models.JSONField(default=dict)
    pending_change = models.JSONField(null=True, blank=True)
    first_imported_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["workspace", "source_key", "source_id"], name="uniq_import_source_id")]
