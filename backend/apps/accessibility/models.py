"""Persistence models for translated reports, private audio cache, and voice transcripts.

Original BusinessReport rows are never overwritten; translated representations
and voice transcripts are stored separately with explicit provenance.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class TranslatedReport(models.Model):
    """Cached localized representation of a versioned BusinessReport."""

    class ValidationStatus(models.TextChoices):
        VERIFIED = "verified", "Verified"
        PARTIAL = "partial", "Partial"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report = models.ForeignKey("reports.BusinessReport", on_delete=models.CASCADE, related_name="translations")
    language = models.CharField(max_length=16)
    source_version = models.PositiveIntegerField()
    title = models.CharField(max_length=250)
    sections = models.JSONField(default=dict)
    warnings = models.JSONField(default=list)
    assumptions = models.JSONField(default=list)
    provider = models.CharField(max_length=64, default="indictrans2")
    model_name = models.CharField(max_length=120, blank=True, default="")
    validation_status = models.CharField(
        max_length=20, choices=ValidationStatus.choices, default=ValidationStatus.VERIFIED
    )
    untranslated_fields = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["report", "language"], name="uniq_report_translation_lang")
        ]
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"Report {self.report_id} [{self.language}] ({self.validation_status})"


class AudioCacheEntry(models.Model):
    """Workspace-isolated cached TTS audio metadata."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="audio_cache")
    cache_key = models.CharField(max_length=64, unique=True)
    source_version = models.PositiveIntegerField(default=0)
    section_key = models.CharField(max_length=64, default="custom")
    language = models.CharField(max_length=16)
    voice = models.CharField(max_length=80)
    speed = models.FloatField(default=1.0)
    content_hash = models.CharField(max_length=64)
    mime_type = models.CharField(max_length=64, default="audio/mpeg")
    file_path = models.CharField(max_length=500)
    byte_size = models.PositiveIntegerField(default=0)
    provider = models.CharField(max_length=64, default="voicestudio")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["workspace", "language", "section_key"])]

    def __str__(self) -> str:
        return f"AudioCache {self.workspace_id} {self.section_key} [{self.language}]"


class VoiceTranscriptLog(models.Model):
    """Stores original-language transcript and English translation as distinct fields."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "businesses.Workspace", null=True, blank=True, on_delete=models.CASCADE, related_name="voice_transcripts"
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="voice_transcripts")
    language_requested = models.CharField(max_length=16, blank=True, default="")
    language_detected = models.CharField(max_length=16, blank=True, default="")
    original_transcript = models.TextField()
    english_translation = models.TextField(blank=True, default="")
    translation_provider = models.CharField(max_length=64, blank=True, default="")
    stt_provider = models.CharField(max_length=64, default="voicestudio")
    model_name = models.CharField(max_length=120, blank=True, default="")
    duration_seconds = models.FloatField(null=True, blank=True)
    confirmed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ReportSummary(models.Model):
    """Grounded, version-pinned canonical English AI summary of a BusinessReport."""

    class ValidationStatus(models.TextChoices):
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report = models.ForeignKey("reports.BusinessReport", on_delete=models.CASCADE, related_name="ai_summaries")
    source_version = models.PositiveIntegerField()
    content_hash = models.CharField(max_length=64)
    prompt_version = models.CharField(max_length=32, default="v1")
    llm_provider = models.CharField(max_length=64, blank=True, default="")
    llm_model = models.CharField(max_length=120, blank=True, default="")
    summary_text = models.TextField()
    word_count = models.PositiveIntegerField(default=0)
    report_char_count = models.PositiveIntegerField(default=0)
    summary_char_count = models.PositiveIntegerField(default=0)
    validation_status = models.CharField(
        max_length=20, choices=ValidationStatus.choices, default=ValidationStatus.VERIFIED
    )
    unverified_tokens = models.JSONField(default=list, blank=True)
    generation_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["report", "source_version", "content_hash", "prompt_version"],
                name="uniq_report_summary_cache_key",
            )
        ]
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"ReportSummary {self.report_id} v{self.source_version} ({self.validation_status})"


class TranslatedReportSummary(models.Model):
    """Cached localized representation of a canonical ReportSummary."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    summary = models.ForeignKey(ReportSummary, on_delete=models.CASCADE, related_name="translations")
    language = models.CharField(max_length=16)
    translated_text = models.TextField()
    provider = models.CharField(max_length=64, default="indictrans2")
    model_name = models.CharField(max_length=120, blank=True, default="")
    preserved_tokens_ok = models.BooleanField(default=True)
    missing_tokens = models.JSONField(default=list, blank=True)
    translation_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["summary", "language"],
                name="uniq_report_summary_translation_lang",
            )
        ]
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"TranslatedSummary {self.summary_id} [{self.language}]"
