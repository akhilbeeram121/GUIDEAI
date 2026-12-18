from __future__ import annotations

from datetime import date
from decimal import Decimal

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from apps.analytics.events import track
from apps.common.envelope import envelope
from apps.common.scoping import WorkspaceScopedMixin, owned
from apps.finance.calculations import FinanceInputError, UnitEconomicsInputs, compute_sensitivity, compute_unit_economics
from apps.finance.models import FinancialAssumption, FinancialRecord, ProgressRecord
from apps.finance.services import cash_book, cash_flow, performance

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
    @extend_schema(request=AssumptionSerializer, responses=AssumptionSerializer, summary="Edit an assumption")
    def patch(self, request, assumption_id):
        assumption = owned(FinancialAssumption, request, assumption_id)
        serializer = AssumptionSerializer(assumption, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        track("assumption_edited", user=request.user, workspace=assumption.workspace, category=assumption.category)
        return envelope(serializer.data)

    @extend_schema(summary="Delete an assumption")
    def delete(self, request, assumption_id):
        owned(FinancialAssumption, request, assumption_id).delete()
        return envelope({"deleted": True})


class CalculateView(WorkspaceScopedMixin, APIView):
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
        return envelope(RecordSerializer(record, context={"workspace": workspace}).data, status=status.HTTP_201_CREATED)


class RecordDetailView(APIView):
    @extend_schema(request=RecordSerializer, responses=RecordSerializer, summary="Correct a record")
    def patch(self, request, record_id):
        record = owned(FinancialRecord, request, record_id)
        serializer = RecordSerializer(record, data=request.data, partial=True, context={"workspace": record.workspace})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return envelope(serializer.data)

    @extend_schema(summary="Delete a record")
    def delete(self, request, record_id):
        owned(FinancialRecord, request, record_id).delete()
        return envelope({"deleted": True})


class CashBookView(WorkspaceScopedMixin, APIView):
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
    @extend_schema(summary="Monthly actual versus planned performance")
    def get(self, request, business_id):
        return envelope(performance(self.get_workspace()))


class MetricListView(WorkspaceScopedMixin, APIView):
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
    @extend_schema(summary="Delete a metric value")
    def delete(self, request, metric_id):
        owned(ProgressRecord, request, metric_id).delete()
        return envelope({"deleted": True})
