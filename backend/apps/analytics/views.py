from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.views import APIView

from apps.analytics.events import track
from apps.analytics.forecasting import evaluate, monthly_sales_series, thresholds, trend_analysis
from apps.analytics.models import ForecastEvaluation
from apps.common.envelope import envelope
from apps.common.scoping import WorkspaceScopedMixin


class ForecastSerializer(serializers.ModelSerializer):
    class Meta:
        model = ForecastEvaluation
        fields = [
            "id", "metric", "currency", "method", "baseline", "status", "reason", "history_start", "history_end", "months_used", "series",
            "backtest", "mae_method", "mae_baseline", "forecast_month", "forecast_value", "uncertainty", "limitations", "thresholds", "created_at",
        ]


class TrendView(WorkspaceScopedMixin, APIView):
    @extend_schema(summary="Historical monthly sales trend with data-sufficiency notes")
    def get(self, request, business_id):
        workspace = self.get_workspace()
        series, currencies = monthly_sales_series(workspace)
        return envelope({"currency": workspace.currency, **trend_analysis(series)})


class ForecastView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=ForecastSerializer(many=True), summary="Forecast evaluations (latest first)")
    def get(self, request, business_id):
        qs = ForecastEvaluation.objects.filter(workspace=self.get_workspace())[:20]
        return envelope(ForecastSerializer(qs, many=True).data)

    @extend_schema(responses=ForecastSerializer, summary="Evaluate eligibility, backtest against the baseline and show or suppress a forecast")
    def post(self, request, business_id):
        workspace = self.get_workspace()
        series, currencies = monthly_sales_series(workspace)
        limits = thresholds()
        outcome = evaluate(
            series,
            min_months=limits["min_consecutive_months"],
            window=limits["window"],
            backtest_months=limits["backtest_months"],
            currency=workspace.currency,
            currencies=currencies,
        )
        record = ForecastEvaluation.objects.create(
            workspace=workspace,
            currency=workspace.currency,
            method=outcome.method,
            baseline=outcome.baseline,
            status=outcome.status,
            reason=outcome.reason,
            history_start=outcome.history_start,
            history_end=outcome.history_end,
            months_used=outcome.months_used,
            series=outcome.series,
            backtest=outcome.backtest,
            mae_method=outcome.mae_method,
            mae_baseline=outcome.mae_baseline,
            forecast_month=outcome.forecast_month,
            forecast_value=outcome.forecast_value,
            uncertainty=outcome.uncertainty,
            limitations=outcome.limitations,
            thresholds=outcome.thresholds,
        )
        track("forecast_evaluated", user=request.user, workspace=workspace, status=outcome.status)
        return envelope(ForecastSerializer(record).data, status=status.HTTP_201_CREATED)
