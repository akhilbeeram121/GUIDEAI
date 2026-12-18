from __future__ import annotations

import uuid

from django.db import models


class ResearchEvidence(models.Model):
    """A traceable source record (PRD §13.5, §17 ResearchEvidence)."""

    class SourceType(models.TextChoices):
        WEB_SEARCH = "web_search", "Web search result"
        OFFICIAL = "official", "Official source"
        LIBRARY = "library", "Reviewed library"
        USER = "user_provided", "User provided"
        DEMO = "demo_fixture", "Demo data"

    class Confidence(models.TextChoices):
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="evidence")
    execution = models.ForeignKey("agents.AgentExecution", null=True, blank=True, on_delete=models.SET_NULL, related_name="evidence")
    run = models.ForeignKey("agents.AnalysisRun", null=True, blank=True, on_delete=models.SET_NULL, related_name="evidence")
    claim = models.TextField(blank=True)
    source_title = models.CharField(max_length=400)
    url = models.URLField(max_length=1000, blank=True)
    publisher = models.CharField(max_length=200, blank=True)
    source_type = models.CharField(max_length=20, choices=SourceType.choices)
    excerpt = models.TextField(blank=True)
    accessed_at = models.DateTimeField()
    published_at = models.CharField(max_length=60, blank=True)
    geographic_relevance = models.CharField(max_length=120, blank=True)
    confidence = models.CharField(max_length=10, choices=Confidence.choices, default=Confidence.MEDIUM)
    limitations = models.TextField(blank=True)
    query = models.CharField(max_length=300, blank=True)
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-accessed_at"]
        indexes = [models.Index(fields=["workspace", "source_type"])]


class MarketFinding(models.Model):
    """A market finding linked to evidence (PRD §17 MarketFinding, §13.2)."""

    class Label(models.TextChoices):
        FACT = "fact", "Sourced fact"
        ESTIMATE = "estimate", "Estimate"
        HYPOTHESIS = "hypothesis", "Hypothesis"
        USER = "user_provided", "User provided"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="market_findings")
    execution = models.ForeignKey("agents.AgentExecution", null=True, blank=True, on_delete=models.SET_NULL, related_name="market_findings")
    category = models.CharField(max_length=40)
    finding = models.TextField()
    label = models.CharField(max_length=20, choices=Label.choices)
    confidence = models.CharField(max_length=10, default="medium")
    assumptions = models.JSONField(default=list, blank=True)
    evidence = models.ManyToManyField(ResearchEvidence, blank=True, related_name="findings")
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "created_at"]


class Competitor(models.Model):
    """A competitor record; unknown fields stay unknown (PRD §17 Competitor, §13.3, FR-009)."""

    class Origin(models.TextChoices):
        DISCOVERED = "discovered", "Discovered from sources"
        USER = "user_added", "Added by you"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="competitors")
    name = models.CharField(max_length=200)
    location = models.CharField(max_length=200, blank=True)
    website = models.URLField(max_length=500, blank=True)
    products = models.JSONField(default=list, blank=True)
    pricing_evidence = models.JSONField(default=list, blank=True)
    channels = models.JSONField(default=list, blank=True)
    target_customers = models.CharField(max_length=300, blank=True)
    positioning = models.TextField(blank=True)
    strengths = models.JSONField(default=list, blank=True)
    weaknesses = models.JSONField(default=list, blank=True)
    review_themes = models.JSONField(default=list, blank=True)
    unknown_fields = models.JSONField(default=list, blank=True)
    notes = models.TextField(blank=True)
    origin = models.CharField(max_length=20, choices=Origin.choices, default=Origin.DISCOVERED)
    is_active = models.BooleanField(default=True)
    evidence = models.ManyToManyField(ResearchEvidence, blank=True, related_name="competitors")
    discovered_by = models.ForeignKey("agents.AgentExecution", null=True, blank=True, on_delete=models.SET_NULL, related_name="competitors")
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    removed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name"]
