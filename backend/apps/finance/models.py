from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class FinancialAssumption(models.Model):
    """Editable financial input with provenance (PRD §17 FinancialAssumption, §14.1)."""

    class Category(models.TextChoices):
        STARTUP_COST = "startup_cost", "Startup cost"
        FIXED_COST = "fixed_cost", "Fixed cost (monthly)"
        VARIABLE_COST = "variable_cost", "Variable cost per unit"
        PRICE = "price", "Selling price per unit"
        VOLUME = "volume", "Expected units sold per month"
        WASTAGE = "wastage", "Wastage rate"
        WORKING_CAPITAL = "working_capital", "Working capital"

    class SourceType(models.TextChoices):
        USER = "user_provided", "User provided"
        SOURCED = "sourced", "Sourced"
        ASSUMED = "assumed", "Assumed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="financial_assumptions")
    category = models.CharField(max_length=30, choices=Category.choices)
    label = models.CharField(max_length=120)
    product = models.CharField(max_length=120, blank=True, help_text="Product this per-unit value applies to.")
    amount = models.DecimalField(max_digits=18, decimal_places=4)
    unit = models.CharField(max_length=40, blank=True)
    source_type = models.CharField(max_length=20, choices=SourceType.choices, default=SourceType.USER)
    source_note = models.CharField(max_length=300, blank=True)
    effective_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "product", "label"]
        indexes = [models.Index(fields=["workspace", "category"])]

    def __str__(self) -> str:
        return f"{self.label}: {self.amount}"


class FinancialResult(models.Model):
    """A computed metric with its formula and input snapshot (PRD §17 FinancialResult)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="financial_results")
    execution = models.ForeignKey("agents.AgentExecution", null=True, blank=True, on_delete=models.SET_NULL, related_name="financial_results")
    product = models.CharField(max_length=120, blank=True)
    metric = models.CharField(max_length=60)
    value = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    unit = models.CharField(max_length=20)
    formula_key = models.CharField(max_length=60)
    input_snapshot = models.JSONField(default=dict)
    status = models.CharField(max_length=20, default="ok")
    reason = models.CharField(max_length=300, blank=True)
    calculated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-calculated_at"]


class CashBook(models.Model):
    """Opening cash position used for cash-flow calculations (FR-016)."""

    workspace = models.OneToOneField("businesses.Workspace", on_delete=models.CASCADE, related_name="cash_book")
    opening_balance = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    opening_date = models.DateField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class FinancialRecord(models.Model):
    """An actual (or estimated) sale or expense (PRD §18 financial-records, FR-016)."""

    class Kind(models.TextChoices):
        SALE = "sale", "Sale"
        EXPENSE = "expense", "Expense"

    class Nature(models.TextChoices):
        ACTUAL = "actual", "Actual"
        ESTIMATE = "estimate", "Estimate"

    class Source(models.TextChoices):
        MANUAL = "manual", "Manual entry"
        CSV = "csv", "CSV import"
        INTEGRATION = "integration", "Accounting integration"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="financial_records")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    currency = models.CharField(max_length=3)
    occurred_on = models.DateField(help_text="Local business date of the transaction.")
    settled = models.BooleanField(default=True, help_text="Sale received / expense paid.")
    nature = models.CharField(max_length=10, choices=Nature.choices, default=Nature.ACTUAL)
    category = models.CharField(max_length=80, blank=True)
    description = models.CharField(max_length=300, blank=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    source_key = models.CharField(max_length=80, blank=True, help_text="Import source identifier (connection).")
    source_id = models.CharField(max_length=120, blank=True, help_text="Transaction ID in the source system.")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-occurred_on", "-created_at"]
        indexes = [models.Index(fields=["workspace", "occurred_on"]), models.Index(fields=["workspace", "kind"])]
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "source_key", "source_id"],
                condition=~models.Q(source_id=""),
                name="uniq_imported_transaction",
            )
        ]


class ProgressRecord(models.Model):
    """A user-defined business metric value for a period (PRD §17 ProgressRecord)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="progress_records")
    metric = models.CharField(max_length=80)
    value = models.DecimalField(max_digits=18, decimal_places=4)
    unit = models.CharField(max_length=30, blank=True)
    period_start = models.DateField()
    period_end = models.DateField()
    source = models.CharField(max_length=30, default="manual")
    note = models.CharField(max_length=300, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-period_start", "metric"]


class MonthlyBusinessPlan(models.Model):
    """Monthly planned target for revenue, expenses, profit, sales_volume or custom metric (R3)."""

    class Direction(models.TextChoices):
        HIGHER_IS_BETTER = "higher_is_better", "Higher is better"
        LOWER_IS_BETTER = "lower_is_better", "Lower is better"
        TARGET_RANGE = "target_range", "Target range"

    class Source(models.TextChoices):
        USER = "user", "User entered"
        ROADMAP = "roadmap", "Roadmap"
        FINANCIAL_MODEL = "financial_model", "Financial model"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("businesses.Workspace", on_delete=models.CASCADE, related_name="monthly_plans")
    month = models.DateField(help_text="First day of the target month (YYYY-MM-01).")
    metric_key = models.CharField(max_length=60)
    metric_label = models.CharField(max_length=120)
    planned_value = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=30, blank=True)
    currency = models.CharField(max_length=3, blank=True)
    direction = models.CharField(max_length=20, choices=Direction.choices, default=Direction.HIGHER_IS_BETTER)
    lower_target = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    upper_target = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.USER)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-month", "metric_key"]
        constraints = [
            models.UniqueConstraint(fields=["workspace", "month", "metric_key"], name="uniq_workspace_month_metric")
        ]

    def __str__(self) -> str:
        return f"{self.workspace_id} {self.month:%Y-%m} {self.metric_key}"
