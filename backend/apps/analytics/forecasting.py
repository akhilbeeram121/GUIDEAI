"""Forecast eligibility, evaluation and baseline comparison (FR-022; PRD §27.5 steps 3–4).

Rules (editable pilot thresholds in config/guidai_defaults.toml):
* Forecast next month's sales only with at least 12 consecutive complete months in one currency.
* A month without sales records is unknown (never zero) and breaks the consecutive run.
* Method: mean of the prior three months. Baseline: the previous month.
* Backtest on the last three months, using only earlier data for each prediction.
* Show the forecast only if the method's mean absolute error is lower than the baseline's.
  Ties (including flat series) are suppressed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.conf import settings
from django.utils import timezone

from apps.common.money import decimal_str

METHOD = "mean_of_prior_3_months"
BASELINE = "previous_month"


def month_start(day: date) -> date:
    return day.replace(day=1)


def add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


@dataclass
class ForecastOutcome:
    status: str
    reason: str
    method: str = METHOD
    baseline: str = BASELINE
    months_used: int = 0
    history_start: date | None = None
    history_end: date | None = None
    series: list[dict[str, Any]] = field(default_factory=list)
    backtest: list[dict[str, Any]] = field(default_factory=list)
    mae_method: Decimal | None = None
    mae_baseline: Decimal | None = None
    forecast_month: date | None = None
    forecast_value: Decimal | None = None
    uncertainty: dict[str, Any] = field(default_factory=dict)
    limitations: list[str] = field(default_factory=list)
    thresholds: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "reason": self.reason,
            "method": self.method,
            "baseline": self.baseline,
            "months_used": self.months_used,
            "history_start": self.history_start.isoformat() if self.history_start else None,
            "history_end": self.history_end.isoformat() if self.history_end else None,
            "series": self.series,
            "backtest": self.backtest,
            "mae_method": decimal_str(self.mae_method) if self.mae_method is not None else None,
            "mae_baseline": decimal_str(self.mae_baseline) if self.mae_baseline is not None else None,
            "forecast_month": self.forecast_month.isoformat() if self.forecast_month else None,
            "forecast_value": decimal_str(self.forecast_value) if self.forecast_value is not None else None,
            "uncertainty": self.uncertainty,
            "limitations": self.limitations,
            "thresholds": self.thresholds,
        }


def thresholds() -> dict[str, int]:
    cfg = settings.GUIDAI["FORECAST"]
    return {"min_consecutive_months": cfg["MIN_CONSECUTIVE_MONTHS"], "window": cfg["WINDOW"], "backtest_months": cfg["BACKTEST_MONTHS"]}


def _mean(values: list[Decimal]) -> Decimal:
    return sum(values, Decimal(0)) / Decimal(len(values))


def evaluate(series: list[tuple[date, Decimal | None]], *, min_months: int = 12, window: int = 3, backtest_months: int = 3,
             currency: str = "INR", currencies: set[str] | None = None) -> ForecastOutcome:
    """Evaluate a monthly series ordered oldest → newest. ``None`` means the month is unknown."""
    limits = {"min_consecutive_months": min_months, "window": window, "backtest_months": backtest_months}
    rendered = [{"month": m.isoformat()[:7], "value": decimal_str(v) if v is not None else None, "known": v is not None} for m, v in series]
    limitations = [
        "The method is a simple three-month average; it does not model seasonality, festivals, promotions or growth trends.",
        f"Only recorded actual sales in {currency} are used; months without records are treated as unknown, not zero.",
        f"Accuracy is estimated on only {backtest_months} past months, so the error estimate is itself uncertain.",
    ]
    if currencies and len(currencies) > 1:
        return ForecastOutcome("ineligible", f"Sales records use more than one currency ({', '.join(sorted(currencies))}); forecasts need one currency.",
                               series=rendered, limitations=limitations, thresholds=limits)
    streak: list[tuple[date, Decimal]] = []
    for month, value in reversed(series):
        if value is None:
            break
        streak.append((month, value))
    streak.reverse()
    if not series:
        return ForecastOutcome("ineligible", "No complete months of sales are recorded yet.", series=rendered, limitations=limitations, thresholds=limits)
    if len(streak) < min_months:
        missing_note = ""
        if series and series[-1][1] is None:
            missing_note = f" The most recent complete month ({series[-1][0].isoformat()[:7]}) has no sales records, so it is unknown."
        return ForecastOutcome(
            "ineligible",
            f"A forecast needs at least {min_months} consecutive complete months of sales; {len(streak)} consecutive month(s) are available.{missing_note}",
            months_used=len(streak),
            history_start=streak[0][0] if streak else None,
            history_end=streak[-1][0] if streak else None,
            series=rendered,
            limitations=limitations,
            thresholds=limits,
        )
    values = [v for _, v in streak]
    months = [m for m, _ in streak]
    backtest = []
    method_errors, baseline_errors = [], []
    for index in range(len(values) - backtest_months, len(values)):
        history = values[:index]
        predicted = _mean(history[-window:])
        baseline = history[-1]
        actual = values[index]
        method_errors.append(abs(actual - predicted))
        baseline_errors.append(abs(actual - baseline))
        backtest.append(
            {
                "month": months[index].isoformat()[:7],
                "actual": decimal_str(actual),
                "method_prediction": decimal_str(predicted),
                "baseline_prediction": decimal_str(baseline),
                "method_error": decimal_str(abs(actual - predicted)),
                "baseline_error": decimal_str(abs(actual - baseline)),
            }
        )
    mae_method = _mean(method_errors)
    mae_baseline = _mean(baseline_errors)
    outcome = ForecastOutcome(
        "suppressed",
        "",
        months_used=len(values),
        history_start=months[0],
        history_end=months[-1],
        series=rendered,
        backtest=backtest,
        mae_method=mae_method,
        mae_baseline=mae_baseline,
        limitations=limitations,
        thresholds=limits,
    )
    if mae_method < mae_baseline:
        forecast = _mean(values[-window:])
        outcome.status = "shown"
        outcome.forecast_month = add_months(months[-1], 1)
        outcome.forecast_value = forecast
        low = max(Decimal(0), forecast - mae_method)
        outcome.uncertainty = {
            "basis": "± the method's mean absolute error on the backtest months",
            "low": decimal_str(low),
            "high": decimal_str(forecast + mae_method),
            "mae": decimal_str(mae_method),
        }
        outcome.reason = (
            f"Shown: the three-month average had a lower mean absolute error ({decimal_str(mae_method)}) than the previous-month baseline "
            f"({decimal_str(mae_baseline)}) over the last {backtest_months} months."
        )
    else:
        tie = "tied with" if mae_method == mae_baseline else "did not beat"
        outcome.reason = (
            f"Suppressed: the three-month average {tie} the previous-month baseline (mean absolute error {decimal_str(mae_method)} vs "
            f"{decimal_str(mae_baseline)}), so no forecast is shown."
        )
    return outcome


def monthly_sales_series(workspace, today: date | None = None) -> tuple[list[tuple[date, Decimal | None]], set[str]]:
    from apps.finance.models import FinancialRecord

    today = today or timezone.localdate()
    current_month = month_start(today)
    records = FinancialRecord.objects.filter(workspace=workspace, kind="sale", nature="actual", occurred_on__lt=current_month)
    currencies = set(records.values_list("currency", flat=True))
    totals: dict[date, Decimal] = {}
    for record in records:
        key = month_start(record.occurred_on)
        totals[key] = totals.get(key, Decimal(0)) + record.amount
    if not totals:
        return [], currencies
    first = min(totals)
    last = add_months(current_month, -1)
    series = []
    month = first
    while month <= last:
        series.append((month, totals.get(month)))
        month = add_months(month, 1)
    return series, currencies


def trend_analysis(series: list[tuple[date, Decimal | None]]) -> dict[str, Any]:
    rows = []
    known = [(m, v) for m, v in series if v is not None]
    previous = None
    window: list[Decimal] = []
    for month, value in series:
        change = None
        if value is not None and previous not in (None, Decimal(0)):
            change = ((value - previous) / previous * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if value is not None:
            window.append(value)
        else:
            window = []
        moving = _mean(window[-3:]) if len(window) >= 3 else None
        rows.append(
            {
                "month": month.isoformat()[:7],
                "sales": decimal_str(value) if value is not None else None,
                "change_percent": str(change) if change is not None else None,
                "moving_average_3m": decimal_str(moving) if moving is not None else None,
            }
        )
        previous = value
    sufficiency = []
    if len(known) < 3:
        sufficiency.append("Trend analysis needs at least 3 months with sales records.")
    missing = [m.isoformat()[:7] for m, v in series if v is None]
    if missing:
        sufficiency.append(f"Months without records (unknown): {', '.join(missing[:12])}.")
    direction = None
    if len(known) >= 6:
        first = _mean([v for _, v in known[-6:-3]])
        last = _mean([v for _, v in known[-3:]])
        direction = "rising" if last > first else "falling" if last < first else "flat"
    return {"months": rows, "known_months": len(known), "direction_last_6_months": direction, "sufficiency_notes": sufficiency}
