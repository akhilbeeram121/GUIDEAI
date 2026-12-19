from __future__ import annotations

from datetime import date
from decimal import Decimal

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from apps.accounts.audit_service import record_audit
from apps.accounts.models import AuditLog
from apps.analytics.events import track
from apps.common.envelope import envelope
from apps.common.scoping import WorkspaceScopedMixin, owned
from apps.common.throttles import UserScopedThrottle
from apps.finance.calculations import FinanceInputError, UnitEconomicsInputs, compute_sensitivity, compute_unit_economics
from apps.finance.models import FinancialAssumption, FinancialRecord, MonthlyBusinessPlan, ProgressRecord
from apps.finance.services import cash_book, cash_flow, performance, plan_vs_actual_summary

MAX_AMOUNT = Decimal("1000000000000")


class AssumptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = FinancialAssumption
        fields = ["id", "category", "label", "product", "amount", "unit", "source_type", "source_note", "effective_date", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_amount(self, value: Decimal) -> Decimal:
        if value < 0:
            raise serializers.ValidationError("Amount must not be negative.")
        if value > MAX_AMOUNT:
            raise serializers.ValidationError("Amount is too large.")
        return value

    def validate(self, attrs):
        category = attrs.get("category", getattr(self.instance, "category", None))
        amount = attrs.get("amount", getattr(self.instance, "amount", None))
        if category == "wastage" and amount is not None and amount >= 100:
            raise serializers.ValidationError({"amount": ["Wastage is a percentage below 100."]})
        if not attrs.get("label") and not getattr(self.instance, "label", None):
            raise serializers.ValidationError({"label": ["Give this assumption a label."]})
        return attrs


class RecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = FinancialRecord
        fields = ["id", "kind", "amount", "currency", "occurred_on", "settled", "nature", "category", "description", "source", "source_id", "created_at", "updated_at"]
        read_only_fields = ["id", "source", "source_id", "created_at", "updated_at"]

    def validate_amount(self, value: Decimal) -> Decimal:
        if value <= 0:
            raise serializers.ValidationError("Amount must be greater than zero.")
        if value > MAX_AMOUNT:
            raise serializers.ValidationError("Amount is too large.")
        return value

    def validate_currency(self, value: str) -> str:
        workspace = self.context["workspace"]
        value = value.upper()
        if value != workspace.currency:
            raise serializers.ValidationError(f"Mixed currencies are not allowed: this business records in {workspace.currency}.")
        return value


class CashBookSerializer(serializers.Serializer):
    opening_balance = serializers.DecimalField(max_digits=18, decimal_places=2)
    opening_date = serializers.DateField(required=False, allow_null=True)


class CalculateSerializer(serializers.Serializer):
    price = serializers.DecimalField(max_digits=18, decimal_places=4, required=False, allow_null=True)
    variable_cost = serializers.DecimalField(max_digits=18, decimal_places=4, required=False, allow_null=True)
    units = serializers.DecimalField(max_digits=18, decimal_places=4, required=False, allow_null=True)
    fixed_costs = serializers.DecimalField(max_digits=18, decimal_places=4, required=False, allow_null=True)
    wastage_percent = serializers.DecimalField(max_digits=6, decimal_places=3, required=False, allow_null=True)
    unit_label = serializers.CharField(max_length=40, required=False, default="unit")


class MetricSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProgressRecord
        fields = ["id", "metric", "value", "unit", "period_start", "period_end", "source", "note", "recorded_at"]
        read_only_fields = ["id", "source", "recorded_at"]

    def validate(self, attrs):
        if attrs["period_end"] < attrs["period_start"]:
            raise serializers.ValidationError({"period_end": ["End date must be on or after the start date."]})
        return attrs


class AssumptionListView(WorkspaceScopedMixin, APIView):
    require_financials = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"

    @extend_schema(responses=AssumptionSerializer(many=True), summary="Financial assumptions (editable inputs)")
    def get(self, request, business_id):
        return envelope(AssumptionSerializer(FinancialAssumption.objects.filter(workspace=self.get_workspace()), many=True).data)

    @extend_schema(request=AssumptionSerializer, responses=AssumptionSerializer, summary="Add a financial assumption")
    def post(self, request, business_id):
        workspace = self.get_workspace()
        serializer = AssumptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        assumption = serializer.save(workspace=workspace)
        track("assumption_edited", user=request.user, workspace=workspace, category=assumption.category)
        return envelope(AssumptionSerializer(assumption).data, status=status.HTTP_201_CREATED)


class AssumptionDetailView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"

    @extend_schema(request=AssumptionSerializer, responses=AssumptionSerializer, summary="Edit an assumption")
    def patch(self, request, assumption_id):
        assumption = owned(FinancialAssumption, request, assumption_id, require_financials=True)
        serializer = AssumptionSerializer(assumption, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        track("assumption_edited", user=request.user, workspace=assumption.workspace, category=assumption.category)
        return envelope(serializer.data)

    @extend_schema(summary="Delete an assumption")
    def delete(self, request, assumption_id):
        owned(FinancialAssumption, request, assumption_id, require_financials=True).delete()
        return envelope({"deleted": True})


class CalculateView(WorkspaceScopedMixin, APIView):
    require_financials = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"
    @extend_schema(request=CalculateSerializer, summary="Deterministic what-if calculation (not saved)")
    def post(self, request, business_id):
        workspace = self.get_workspace()
        serializer = CalculateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        wastage = data.get("wastage_percent")
        inputs = UnitEconomicsInputs(
            price=data.get("price"),
            variable_cost=data.get("variable_cost"),
            units=data.get("units"),
            fixed_costs=data.get("fixed_costs"),
            wastage_rate=(wastage / 100) if wastage else None,
            currency=workspace.currency,
            unit_label=data.get("unit_label") or "unit",
        )
        try:
            result = compute_unit_economics(inputs)
        except FinanceInputError as exc:
            raise ValidationError({exc.field: [exc.message]})
        payload = result.as_dict()
        payload["sensitivity"] = compute_sensitivity(inputs, Decimal("0.10"))
        return envelope(payload)


class RecordListView(WorkspaceScopedMixin, APIView):
    require_financials = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"

    @extend_schema(responses=RecordSerializer(many=True), summary="Sales and expense records (FR-016)")
    def get(self, request, business_id):
        qs = FinancialRecord.objects.filter(workspace=self.get_workspace())
        params = request.query_params
        for key in ("kind", "nature", "source"):
            if params.get(key):
                qs = qs.filter(**{key: params[key]})
        try:
            if params.get("from"):
                qs = qs.filter(occurred_on__gte=date.fromisoformat(params["from"]))
            if params.get("to"):
                qs = qs.filter(occurred_on__lte=date.fromisoformat(params["to"]))
        except ValueError:
            raise ValidationError({"from": ["Use YYYY-MM-DD dates."]})
        return envelope(RecordSerializer(qs[:1000], many=True, context={"workspace": self.get_workspace()}).data)

    @extend_schema(request=RecordSerializer, responses=RecordSerializer, summary="Record a sale or expense")
    def post(self, request, business_id):
        workspace = self.get_workspace()
        data = {"currency": workspace.currency, **request.data}
        serializer = RecordSerializer(data=data, context={"workspace": workspace})
        serializer.is_valid(raise_exception=True)
        record = serializer.save(workspace=workspace, created_by=request.user, source=FinancialRecord.Source.MANUAL)
        track("financial_record_added", user=request.user, workspace=workspace, kind=record.kind)
        record_audit(
            "financial.created",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="financial_record",
            target_id=record.id,
            workspace=workspace,
            request=request,
            metadata={"kind": record.kind, "nature": record.nature},
        )
        return envelope(RecordSerializer(record, context={"workspace": workspace}).data, status=status.HTTP_201_CREATED)


class RecordDetailView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"

    @extend_schema(request=RecordSerializer, responses=RecordSerializer, summary="Correct a record")
    def patch(self, request, record_id):
        record = owned(FinancialRecord, request, record_id, require_financials=True)
        serializer = RecordSerializer(record, data=request.data, partial=True, context={"workspace": record.workspace})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record_audit(
            "financial.updated",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="financial_record",
            target_id=record.id,
            workspace=record.workspace,
            request=request,
            metadata={"kind": record.kind},
        )
        return envelope(serializer.data)

    @extend_schema(summary="Delete a record")
    def delete(self, request, record_id):
        record = owned(FinancialRecord, request, record_id, require_financials=True)
        rid, ws = str(record.id), record.workspace
        record.delete()
        record_audit(
            "financial.deleted",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="financial_record",
            target_id=rid,
            workspace=ws,
            request=request,
        )
        return envelope({"deleted": True})


class CashBookView(WorkspaceScopedMixin, APIView):
    require_financials = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"
    @extend_schema(responses=CashBookSerializer, summary="Opening cash position")
    def get(self, request, business_id):
        book = cash_book(self.get_workspace())
        return envelope({"opening_balance": str(book.opening_balance), "opening_date": book.opening_date})

    @extend_schema(request=CashBookSerializer, responses=CashBookSerializer, summary="Set opening cash")
    def put(self, request, business_id):
        book = cash_book(self.get_workspace())
        serializer = CashBookSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        book.opening_balance = serializer.validated_data["opening_balance"]
        book.opening_date = serializer.validated_data.get("opening_date")
        book.save()
        return envelope({"opening_balance": str(book.opening_balance), "opening_date": book.opening_date})


class CashFlowView(WorkspaceScopedMixin, APIView):
    require_financials = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"

    @extend_schema(summary="Cash-flow summary: received, paid, net movement and closing cash")
    def get(self, request, business_id):
        params = request.query_params
        try:
            start = date.fromisoformat(params["from"]) if params.get("from") else None
            end = date.fromisoformat(params["to"]) if params.get("to") else None
        except ValueError:
            raise ValidationError({"from": ["Use YYYY-MM-DD dates."]})
        return envelope(cash_flow(self.get_workspace(), start, end))


class PerformanceView(WorkspaceScopedMixin, APIView):
    require_financials = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"

    @extend_schema(summary="Monthly actual versus planned performance")
    def get(self, request, business_id):
        return envelope(performance(self.get_workspace()))


class MetricListView(WorkspaceScopedMixin, APIView):
    require_financials = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"

    @extend_schema(responses=MetricSerializer(many=True), summary="User-defined business metrics")
    def get(self, request, business_id):
        return envelope(MetricSerializer(ProgressRecord.objects.filter(workspace=self.get_workspace()), many=True).data)

    @extend_schema(request=MetricSerializer, responses=MetricSerializer, summary="Record a metric value")
    def post(self, request, business_id):
        serializer = MetricSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record = serializer.save(workspace=self.get_workspace())
        return envelope(MetricSerializer(record).data, status=status.HTTP_201_CREATED)


class MetricDetailView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"

    @extend_schema(summary="Delete a metric value")
    def delete(self, request, metric_id):
        owned(ProgressRecord, request, metric_id, require_financials=True).delete()
        return envelope({"deleted": True})


class MonthlyPlanSerializer(serializers.ModelSerializer):
    month = serializers.CharField(help_text="YYYY-MM or YYYY-MM-DD")

    class Meta:
        model = MonthlyBusinessPlan
        fields = [
            "id", "month", "metric_key", "metric_label", "planned_value",
            "unit", "currency", "direction", "lower_target", "upper_target",
            "source", "notes", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["month"] = instance.month.strftime("%Y-%m")
        return data

    def validate_month(self, value: str) -> date:
        raw = str(value).strip()
        try:
            if len(raw) == 7:
                parsed = date.fromisoformat(f"{raw}-01")
            else:
                parsed = date.fromisoformat(raw)
        except ValueError as exc:
            raise serializers.ValidationError("Use YYYY-MM or YYYY-MM-DD format for month.") from exc
        return parsed.replace(day=1)

    def validate_currency(self, value: str) -> str:
        if not value:
            return value
        workspace = self.context["workspace"]
        value = value.upper()
        if value != workspace.currency:
            raise serializers.ValidationError(f"Mixed currencies are not allowed: this business records in {workspace.currency}.")
        return value

    def validate_planned_value(self, value: Decimal | None) -> Decimal | None:
        if value is not None and value > MAX_AMOUNT:
            raise serializers.ValidationError("Planned value is too large.")
        return value

    def validate(self, attrs):
        direction = attrs.get("direction", getattr(self.instance, "direction", MonthlyBusinessPlan.Direction.HIGHER_IS_BETTER))
        planned = attrs.get("planned_value", getattr(self.instance, "planned_value", None))
        lower = attrs.get("lower_target", getattr(self.instance, "lower_target", None))
        upper = attrs.get("upper_target", getattr(self.instance, "upper_target", None))
        metric_key = attrs.get("metric_key", getattr(self.instance, "metric_key", ""))

        if direction == MonthlyBusinessPlan.Direction.TARGET_RANGE:
            if lower is None or upper is None:
                raise serializers.ValidationError({"lower_target": ["Target range requires both lower_target and upper_target."]})
            if lower > upper:
                raise serializers.ValidationError({"upper_target": ["upper_target must be greater than or equal to lower_target."]})
        else:
            if planned is None:
                raise serializers.ValidationError({"planned_value": ["planned_value is required for this direction."]})
            if planned < 0 and metric_key in {"revenue", "expenses", "sales_volume"}:
                raise serializers.ValidationError({"planned_value": ["Planned value must not be negative."]})

        workspace = self.context["workspace"]
        month_val = attrs.get("month", getattr(self.instance, "month", None))
        if self.instance is None and month_val and metric_key:
            if MonthlyBusinessPlan.objects.filter(workspace=workspace, month=month_val, metric_key=metric_key).exists():
                raise serializers.ValidationError(
                    {"metric_key": [f"A monthly plan for '{metric_key}' in {month_val:%Y-%m} already exists."]}
                )
        return attrs


class MonthlyPlanListView(WorkspaceScopedMixin, APIView):
    require_financials = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"
    @extend_schema(responses=MonthlyPlanSerializer(many=True), summary="List monthly business plans")
    def get(self, request, business_id):
        workspace = self.get_workspace()
        qs = MonthlyBusinessPlan.objects.filter(workspace=workspace)
        return envelope(MonthlyPlanSerializer(qs, many=True, context={"workspace": workspace}).data)

    @extend_schema(request=MonthlyPlanSerializer, responses=MonthlyPlanSerializer, summary="Create a monthly plan target")
    def post(self, request, business_id):
        workspace = self.get_workspace()
        payload = {"currency": workspace.currency, **request.data}
        if not payload.get("metric_label") and payload.get("metric_key"):
            payload["metric_label"] = payload["metric_key"].replace("_", " ").title()
        serializer = MonthlyPlanSerializer(data=payload, context={"workspace": workspace})
        serializer.is_valid(raise_exception=True)
        plan = serializer.save(workspace=workspace)
        return envelope(MonthlyPlanSerializer(plan, context={"workspace": workspace}).data, status=status.HTTP_201_CREATED)


class MonthlyPlanDetailView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"

    @extend_schema(request=MonthlyPlanSerializer, responses=MonthlyPlanSerializer, summary="Update a monthly plan target")
    def patch(self, request, plan_id):
        plan = owned(MonthlyBusinessPlan, request, plan_id, require_financials=True)
        serializer = MonthlyPlanSerializer(plan, data=request.data, partial=True, context={"workspace": plan.workspace})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return envelope(serializer.data)

    @extend_schema(summary="Delete a monthly plan target")
    def delete(self, request, plan_id):
        owned(MonthlyBusinessPlan, request, plan_id, require_financials=True).delete()
        return envelope({"deleted": True})


class PlanVsActualView(WorkspaceScopedMixin, APIView):
    require_financials = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"
    @extend_schema(summary="Plan-versus-actual comparison and variance status")
    def get(self, request, business_id):
        workspace = self.get_workspace()
        month = request.query_params.get("month") or None
        metric_key = request.query_params.get("metric_key") or None
        if month:
            try:
                year, mon = map(int, month.split("-"))
                date(year, mon, 1)
            except ValueError as exc:
                raise ValidationError({"month": ["Use YYYY-MM format."]}) from exc
        return envelope(plan_vs_actual_summary(workspace, month=month, metric_key=metric_key))


class PlanVsActualFlagsView(WorkspaceScopedMixin, APIView):
    require_financials = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"
    @extend_schema(summary="Flagged plan-versus-actual gaps above threshold")
    def get(self, request, business_id):
        workspace = self.get_workspace()
        summary = plan_vs_actual_summary(workspace)
        return envelope({
            "currency": summary["currency"],
            "threshold_percentage": summary["threshold_percentage"],
            "flagged_count": summary["flagged_count"],
            "flags": summary["flags"],
        })


class GrowthTrackerView(WorkspaceScopedMixin, APIView):
    require_financials = True
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "financial"
    @extend_schema(summary="Combined growth tracker: plans, actuals, variance, and flags")
    def get(self, request, business_id):
        workspace = self.get_workspace()
        month = request.query_params.get("month") or None
        metric_key = request.query_params.get("metric_key") or None
        pva = plan_vs_actual_summary(workspace, month=month, metric_key=metric_key)
        perf = performance(workspace)
        plans = MonthlyPlanSerializer(
            MonthlyBusinessPlan.objects.filter(workspace=workspace),
            many=True,
            context={"workspace": workspace},
        ).data
        return envelope({
            **pva,
            "plans": plans,
            "performance": perf,
        })
