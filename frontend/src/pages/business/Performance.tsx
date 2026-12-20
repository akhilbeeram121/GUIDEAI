import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ChartLine, LoaderCircle, PlusCircle, Target, TrendingUp } from "lucide-react";
import { useState } from "react";
import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";

import { Callout, EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TD, TH, THead, TR } from "@/components/ui/misc";
import { keys } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { dateTime, money } from "@/lib/format";
import type { Forecast } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";

interface PerformanceData {
  currency: string;
  months: { month: string; actual_sales: string; actual_expenses: string; actual_net: string; estimate_record_sales: string; planned_revenue: string | null; planned_costs: string | null }[];
  planned_monthly: { revenue: string | null; costs: string | null };
  notes: string[];
}

interface TrendData {
  months: { month: string; sales: string | null; change_percent: string | null; moving_average_3m: string | null }[];
  known_months: number;
  direction_last_6_months: string | null;
  sufficiency_notes: string[];
}

interface PlanComparison {
  id: string;
  month: string;
  metric_key: string;
  metric_label: string;
  unit: string;
  currency: string;
  source: string;
  notes: string;
  planned_value: string | null;
  actual_value: string | null;
  variance_value: string | null;
  variance_percentage: string | null;
  direction: string;
  threshold_percentage: string;
  status: "on_track" | "warning" | "critical" | "not_available";
  flagged: boolean;
  explanation: string;
}

interface PlanFlag {
  id: string;
  month: string;
  metric_key: string;
  metric_label: string;
  currency: string;
  planned_value: string;
  actual_value: string;
  variance_value: string;
  variance_percentage: string;
  direction: string;
  status: "warning" | "critical";
  reason: string;
  suggested_action: string;
}

interface GrowthTrackerData {
  currency: string;
  threshold_percentage: string;
  comparisons: PlanComparison[];
  flags: PlanFlag[];
  flagged_count: number;
  plans: { id: string; month: string; metric_key: string; metric_label: string; planned_value: string; direction: string }[];
  performance: PerformanceData;
}

const FORECAST_TONE: Record<string, "success" | "warning" | "neutral"> = { shown: "success", suppressed: "warning", ineligible: "neutral" };
const FORECAST_LABEL: Record<string, string> = { shown: "Forecast shown", suppressed: "Forecast suppressed", ineligible: "Not enough history" };

const VARIANCE_BADGE: Record<string, { label: string; tone: "success" | "warning" | "danger" | "neutral" }> = {
  on_track: { label: "On track", tone: "success" },
  warning: { label: "Warning (>15% gap)", tone: "warning" },
  critical: { label: "Critical (>25% gap)", tone: "danger" },
  not_available: { label: "Not available", tone: "neutral" },
};

const METRIC_OPTIONS = [
  { key: "revenue", label: "Monthly Revenue", direction: "higher_is_better" },
  { key: "expenses", label: "Monthly Expenses", direction: "lower_is_better" },
  { key: "profit", label: "Monthly Profit", direction: "higher_is_better" },
  { key: "sales_volume", label: "Sales Volume (units)", direction: "higher_is_better" },
  { key: "custom", label: "Custom Metric", direction: "higher_is_better" },
];

export default function Performance() {
  const { business } = useBusinessContext();
  const queryClient = useQueryClient();
  const currency = business.currency;

  const [planMonth, setPlanMonth] = useState("2026-12");
  const [planMetric, setPlanMetric] = useState("revenue");
  const [customMetricKey, setCustomMetricKey] = useState("");
  const [customMetricLabel, setCustomMetricLabel] = useState("");
  const [plannedValue, setPlannedValue] = useState("");
  const [actualEntryValue, setActualEntryValue] = useState("");
  const [chartMetric, setChartMetric] = useState("revenue");

  const growth = useQuery({
    queryKey: keys.growthTracker(business.id),
    queryFn: () => api<GrowthTrackerData>(`/businesses/${business.id}/growth-tracker/`),
  });
  const perf = useQuery({ queryKey: keys.performance(business.id), queryFn: () => api<PerformanceData>(`/businesses/${business.id}/performance/`) });
  const trends = useQuery({ queryKey: ["business", business.id, "trends"], queryFn: () => api<TrendData>(`/businesses/${business.id}/trends/`) });
  const forecasts = useQuery({ queryKey: ["business", business.id, "forecasts"], queryFn: () => api<Forecast[]>(`/businesses/${business.id}/forecasts/`) });

  const savePlan = useMutation({
    mutationFn: async () => {
      const effectiveKey = planMetric === "custom" ? customMetricKey.trim().toLowerCase().replace(/\s+/g, "_") : planMetric;
      const meta = METRIC_OPTIONS.find((m) => m.key === planMetric);
      const effectiveLabel = planMetric === "custom" ? (customMetricLabel.trim() || effectiveKey) : (meta?.label ?? effectiveKey);
      const direction = meta?.direction ?? "higher_is_better";
      const existing = growth.data?.plans.find((p) => p.month === planMonth && p.metric_key === effectiveKey);

      if (existing) {
        await api(`/monthly-plans/${existing.id}/`, {
          method: "PATCH",
          body: { planned_value: plannedValue, metric_label: effectiveLabel },
        });
      } else {
        await api(`/businesses/${business.id}/monthly-plans/`, {
          method: "POST",
          body: {
            month: planMonth,
            metric_key: effectiveKey,
            metric_label: effectiveLabel,
            planned_value: plannedValue,
            currency: effectiveKey === "sales_volume" ? "" : currency,
            unit: effectiveKey === "sales_volume" ? "units" : currency,
            direction,
            source: "user",
          },
        });
      }

      if (actualEntryValue.trim()) {
        const val = actualEntryValue.trim();
        if (effectiveKey === "revenue" || effectiveKey === "expenses") {
          await api(`/businesses/${business.id}/financial-records/`, {
            method: "POST",
            body: {
              kind: effectiveKey === "revenue" ? "sale" : "expense",
              amount: val,
              occurred_on: `${planMonth}-15`,
              settled: true,
              nature: "actual",
              description: `Monthly ${effectiveKey} actual (${planMonth})`,
            },
          });
        } else {
          await api(`/businesses/${business.id}/metrics/`, {
            method: "POST",
            body: {
              metric: effectiveKey,
              value: val,
              unit: effectiveKey === "sales_volume" ? "units" : "",
              period_start: `${planMonth}-01`,
              period_end: `${planMonth}-28`,
              note: "Entered from Growth Tracker",
            },
          });
        }
      }
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: keys.growthTracker(business.id) });
      queryClient.invalidateQueries({ queryKey: keys.performance(business.id) });
      queryClient.invalidateQueries({ queryKey: keys.records(business.id) });
      setPlannedValue("");
      setActualEntryValue("");
      toast.success("Monthly plan saved");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const evaluate = useMutation({
    mutationFn: () => api<Forecast>(`/businesses/${business.id}/forecasts/`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["business", business.id, "forecasts"] }),
    onError: (e) => toast.error(errorMessage(e)),
  });

  const latest = forecasts.data?.[0];
  const chartData = (perf.data?.months ?? []).map((m) => ({
    month: m.month,
    sales: Number(m.actual_sales),
    expenses: Number(m.actual_expenses),
    planned: m.planned_revenue ? Number(m.planned_revenue) : null,
  }));

  const comparisons = growth.data?.comparisons ?? [];
  const flags = growth.data?.flags ?? [];
  const availableChartMetrics = Array.from(new Set(comparisons.map((c) => c.metric_key)));
  const activeChartMetric = availableChartMetrics.includes(chartMetric) ? chartMetric : (availableChartMetrics[0] ?? "revenue");
  const pvaChartData = comparisons
    .filter((c) => c.metric_key === activeChartMetric)
    .map((c) => ({
      month: c.month,
      planned: c.planned_value !== null ? Number(c.planned_value) : null,
      actual: c.actual_value !== null ? Number(c.actual_value) : null,
      variance_percentage: c.variance_percentage,
      status: VARIANCE_BADGE[c.status]?.label ?? c.status,
    }));

  const formatMetricVal = (val: string | null, metricKey: string) => {
    if (val === null || val === undefined) return "Not recorded";
    if (metricKey === "sales_volume") return Number(val).toLocaleString("en-IN");
    return money(val, currency, { decimals: 2 });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Growth Tracker & Measure"
        title="Performance & Plan vs Actual"
        description="Set monthly planned targets, compare against actual sales and expenses, and automatically flag gaps greater than 15%."
      />

      {/* Flagged Gaps > 15% */}
      {flags.length > 0 ? (
        <section aria-label="Flagged plan versus actual warnings" className="space-y-3">
          <h2 className="flex items-center gap-2 text-base font-semibold text-navy">
            <AlertTriangle className="size-5 text-[#b45309]" aria-hidden="true" />
            Flagged gaps above {growth.data?.threshold_percentage ?? "15.00"}% ({flags.length})
          </h2>
          <div className="grid gap-3 md:grid-cols-2">
            {flags.map((flag) => {
              const badge = VARIANCE_BADGE[flag.status] ?? VARIANCE_BADGE.warning;
              return (
                <Card key={`${flag.month}-${flag.metric_key}`} className="border-[#f5d9b3] bg-[#fffaf2] p-4" data-flag-metric={flag.metric_key}>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold text-navy">{flag.metric_label} · {flag.month}</p>
                      <p className="text-xs text-muted-foreground">
                        Planned: {formatMetricVal(flag.planned_value, flag.metric_key)} · Actual: {formatMetricVal(flag.actual_value, flag.metric_key)}
                      </p>
                    </div>
                    <Badge tone={badge.tone}>
                      <AlertTriangle className="mr-1 size-3" aria-hidden="true" />
                      {badge.label} ({flag.variance_percentage}%)
                    </Badge>
                  </div>
                  <p className="mt-2 text-sm text-[#7a4300]">{flag.reason}</p>
                  <p className="mt-1 text-xs font-medium text-navy">Suggested review: {flag.suggested_action}</p>
                </Card>
              );
            })}
          </div>
        </section>
      ) : null}

      {/* Monthly Plan Entry + Plan vs Actual Chart & Table */}
      <Card>
        <CardHeader>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Target className="size-5" aria-hidden="true" /> Monthly Plan vs Actual
              </CardTitle>
              <CardDescription>
                Enter monthly targets and compare with actual FinancialRecord and ProgressRecord entries. Gaps over {growth.data?.threshold_percentage ?? "15.00"}% are flagged automatically.
              </CardDescription>
            </div>
            {availableChartMetrics.length > 0 ? (
              <div>
                <label htmlFor="pva-chart-metric" className="sr-only">Chart metric</label>
                <select
                  id="pva-chart-metric"
                  aria-label="Chart metric"
                  className="rounded-md border border-border bg-background px-3 py-1.5 text-sm"
                  value={activeChartMetric}
                  onChange={(e) => setChartMetric(e.target.value)}
                >
                  {availableChartMetrics.map((mk) => (
                    <option key={mk} value={mk}>{mk.replace("_", " ").toUpperCase()}</option>
                  ))}
                </select>
              </div>
            ) : null}
          </div>
        </CardHeader>
        <CardContent className="space-y-6">
          {/* Form to enter planned and optional actual values */}
          <form
            className="grid gap-3 rounded-lg border border-border bg-[#faf9f5] p-4 sm:grid-cols-2 lg:grid-cols-5"
            onSubmit={(e) => {
              e.preventDefault();
              savePlan.mutate();
            }}
          >
            <div>
              <label htmlFor="plan-month" className="block text-xs font-medium text-navy">Month</label>
              <Input id="plan-month" type="month" value={planMonth} onChange={(e) => setPlanMonth(e.target.value)} required />
            </div>
            <div>
              <label htmlFor="plan-metric" className="block text-xs font-medium text-navy">Metric</label>
              <select
                id="plan-metric"
                className="mt-0.5 w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
                value={planMetric}
                onChange={(e) => setPlanMetric(e.target.value)}
              >
                {METRIC_OPTIONS.map((m) => (
                  <option key={m.key} value={m.key}>{m.label}</option>
                ))}
              </select>
            </div>
            {planMetric === "custom" ? (
              <div>
                <label htmlFor="plan-custom-label" className="block text-xs font-medium text-navy">Custom metric name</label>
                <Input
                  id="plan-custom-label"
                  placeholder="e.g. Repeat customers"
                  value={customMetricLabel}
                  onChange={(e) => {
                    setCustomMetricLabel(e.target.value);
                    setCustomMetricKey(e.target.value);
                  }}
                  required
                />
              </div>
            ) : null}
            <div>
              <label htmlFor="plan-value" className="block text-xs font-medium text-navy">Planned value</label>
              <Input
                id="plan-value"
                type="number"
                step="0.01"
                placeholder="e.g. 100000"
                value={plannedValue}
                onChange={(e) => setPlannedValue(e.target.value)}
                required
              />
            </div>
            <div>
              <label htmlFor="actual-value" className="block text-xs font-medium text-navy">Actual value (optional)</label>
              <Input
                id="actual-value"
                type="number"
                step="0.01"
                placeholder="e.g. 80000"
                value={actualEntryValue}
                onChange={(e) => setActualEntryValue(e.target.value)}
              />
            </div>
            <div className="flex items-end">
              <Button type="submit" className="w-full" disabled={savePlan.isPending}>
                <PlusCircle className="mr-1.5 size-4" aria-hidden="true" />
                {savePlan.isPending ? "Saving…" : "Save plan"}
              </Button>
            </div>
          </form>

          {growth.isLoading ? (
            <LoadingBlock rows={2} />
          ) : growth.error ? (
            <ErrorState error={growth.error} onRetry={() => growth.refetch()} />
          ) : !comparisons.length ? (
            <EmptyState title="No monthly plans yet" description="Enter a planned monthly target above to start tracking plan vs actual variance." />
          ) : (
            <>
              {pvaChartData.length > 0 ? (
                <div className="h-72 w-full" role="img" aria-label={`Plan versus actual chart for ${activeChartMetric}`}>
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={pvaChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e5e3dc" />
                      <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                      <YAxis tick={{ fontSize: 11 }} width={80} tickFormatter={(v) => activeChartMetric === "sales_volume" ? String(v) : money(v, currency)} />
                      <Tooltip
                        formatter={(v: any, name: any) => [activeChartMetric === "sales_volume" ? v : money(v, currency, { decimals: 2 }), name]}
                        labelFormatter={(label) => {
                          const row = pvaChartData.find((d) => d.month === label);
                          return row ? `${label} · ${row.status}${row.variance_percentage !== null ? ` (${row.variance_percentage}%)` : ""}` : String(label);
                        }}
                      />
                      <Legend />
                      <Bar dataKey="planned" name="Planned" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="actual" name="Actual" fill="#0078ff" radius={[4, 4, 0, 0]} />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              ) : null}

              <div className="overflow-x-auto">
                <Table>
                  <caption className="sr-only">Plan versus actual variance table</caption>
                  <THead>
                    <tr>
                      <TH>Month</TH>
                      <TH>Metric</TH>
                      <TH className="text-right">Planned</TH>
                      <TH className="text-right">Actual</TH>
                      <TH className="text-right">Variance</TH>
                      <TH className="text-right">Gap / Over %</TH>
                      <TH>Status</TH>
                    </tr>
                  </THead>
                  <tbody>
                    {comparisons.map((row) => {
                      const badge = VARIANCE_BADGE[row.status] ?? VARIANCE_BADGE.not_available;
                      return (
                        <TR key={row.id} data-comparison-row={`${row.month}-${row.metric_key}`}>
                          <TD>{row.month}</TD>
                          <TD>{row.metric_label}</TD>
                          <TD className="text-right">{formatMetricVal(row.planned_value, row.metric_key)}</TD>
                          <TD className="text-right">{formatMetricVal(row.actual_value, row.metric_key)}</TD>
                          <TD className="text-right">{formatMetricVal(row.variance_value, row.metric_key)}</TD>
                          <TD className="text-right">{row.variance_percentage !== null ? `${row.variance_percentage}%` : "—"}</TD>
                          <TD>
                            <Badge tone={badge.tone}>{badge.label}</Badge>
                          </TD>
                        </TR>
                      );
                    })}
                  </tbody>
                </Table>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Existing Performance Chart */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ChartLine className="size-5" aria-hidden="true" /> Actual vs planned (monthly)
          </CardTitle>
          <CardDescription>
            Planned revenue from assumptions: {perf.data?.planned_monthly.revenue ? money(perf.data.planned_monthly.revenue, currency) : "not set"} · planned costs:{" "}
            {perf.data?.planned_monthly.costs ? money(perf.data.planned_monthly.costs, currency) : "not set"}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {perf.isLoading ? (
            <LoadingBlock rows={1} />
          ) : perf.error ? (
            <ErrorState error={perf.error} onRetry={() => perf.refetch()} />
          ) : !chartData.length ? (
            <EmptyState title="No records yet" description="Record sales and expenses on the Financials page, or import them from a CSV." />
          ) : (
            <>
              <div className="h-72" role="img" aria-label="Monthly actual sales, expenses and planned revenue">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e5e3dc" />
                    <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                    <YAxis tick={{ fontSize: 11 }} width={80} tickFormatter={(v) => money(v, currency)} />
                    <Tooltip formatter={(v: any) => money(v, currency, { decimals: 2 })} />
                    <Legend />
                    <Bar dataKey="sales" name="Actual sales" fill="#0078ff" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="expenses" name="Actual expenses" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                    <Line dataKey="planned" name="Planned revenue" stroke="#ff8a00" strokeWidth={2} dot={false} connectNulls />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              <div className="overflow-x-auto">
                <Table className="mt-4">
                  <caption className="sr-only">Monthly performance table</caption>
                  <THead>
                    <tr>
                      <TH>Month</TH>
                      <TH className="text-right">Actual sales</TH>
                      <TH className="text-right">Actual expenses</TH>
                      <TH className="text-right">Net</TH>
                      <TH className="text-right">Estimate records</TH>
                    </tr>
                  </THead>
                  <tbody>
                    {perf.data!.months.map((m) => (
                      <TR key={m.month}>
                        <TD>{m.month}</TD>
                        <TD className="text-right">{money(m.actual_sales, currency, { decimals: 2 })}</TD>
                        <TD className="text-right">{money(m.actual_expenses, currency, { decimals: 2 })}</TD>
                        <TD className="text-right font-medium">{money(m.actual_net, currency, { decimals: 2 })}</TD>
                        <TD className="text-right text-muted-foreground">{money(m.estimate_record_sales, currency, { decimals: 2 })}</TD>
                      </TR>
                    ))}
                  </tbody>
                </Table>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <TrendingUp className="size-5" aria-hidden="true" /> Sales trend
            </CardTitle>
            <CardDescription>
              {trends.data ? `${trends.data.known_months} month(s) with records${trends.data.direction_last_6_months ? ` · last 6 months ${trends.data.direction_last_6_months}` : ""}.` : "Monthly sales and 3-month moving average."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {trends.isLoading ? (
              <LoadingBlock rows={1} />
            ) : trends.data?.months.length ? (
              <ul className="max-h-72 space-y-1 overflow-y-auto text-sm">
                {trends.data.months.map((m) => (
                  <li key={m.month} className="flex justify-between gap-2 border-b border-border py-1">
                    <span>{m.month}</span>
                    <span className="text-right">
                      {m.sales ? money(m.sales, currency) : <span className="italic text-muted-foreground">unknown</span>}
                      {m.change_percent ? <span className="ml-2 text-xs text-muted-foreground">{Number(m.change_percent) > 0 ? "+" : ""}{m.change_percent}%</span> : null}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">No complete months of sales yet.</p>
            )}
            {trends.data?.sufficiency_notes.map((n, i) => (
              <p key={i} className="mt-2 text-xs text-muted-foreground">
                {n}
              </p>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Next month's sales forecast</CardTitle>
            <CardDescription>Needs 12 consecutive complete months. The 3-month average must beat the previous-month baseline on the last 3 months, or it is not shown.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Button onClick={() => evaluate.mutate()} disabled={evaluate.isPending}>
              {evaluate.isPending ? <LoaderCircle className="animate-spin" /> : null} Evaluate forecast
            </Button>
            {latest ? (
              <div className="space-y-3" aria-live="polite">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={FORECAST_TONE[latest.status]}>{FORECAST_LABEL[latest.status]}</Badge>
                  <span className="text-xs text-muted-foreground">evaluated {dateTime(latest.created_at, business.timezone)}</span>
                </div>
                {latest.status === "shown" && latest.forecast_value ? (
                  <div className="rounded-xl bg-navy p-4 text-white">
                    <p className="text-xs text-white/75">Forecast for {latest.forecast_month?.slice(0, 7)}</p>
                    <p className="text-3xl font-bold" data-testid="forecast-value">
                      {money(latest.forecast_value, currency, { decimals: 2 })}
                    </p>
                    <p className="text-xs text-white/75">
                      Likely range {money(latest.uncertainty.low, currency)} – {money(latest.uncertainty.high, currency)} ({latest.uncertainty.basis})
                    </p>
                  </div>
                ) : null}
                <Callout tone={latest.status === "shown" ? "info" : "warning"}>{latest.reason}</Callout>
                {latest.mae_method != null && latest.mae_baseline != null ? (
                  <p className="text-xs text-muted-foreground">
                    Mean absolute error: method {money(latest.mae_method, currency, { decimals: 2 })} vs baseline {money(latest.mae_baseline, currency, { decimals: 2 })}
                  </p>
                ) : null}
                {latest.backtest.length ? (
                  <div className="overflow-x-auto">
                    <Table>
                      <caption className="sr-only">Backtest against baseline</caption>
                      <THead>
                        <tr>
                          <TH>Month</TH>
                          <TH className="text-right">Actual</TH>
                          <TH className="text-right">3-month avg</TH>
                          <TH className="text-right">Previous month</TH>
                        </tr>
                      </THead>
                      <tbody>
                        {latest.backtest.map((b) => (
                          <TR key={b.month}>
                            <TD>{b.month}</TD>
                            <TD className="text-right">{money(b.actual, currency, { decimals: 2 })}</TD>
                            <TD className="text-right">{money(b.method_prediction, currency, { decimals: 2 })}</TD>
                            <TD className="text-right">{money(b.baseline_prediction, currency, { decimals: 2 })}</TD>
                          </TR>
                        ))}
                      </tbody>
                    </Table>
                  </div>
                ) : null}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No forecast evaluation run yet.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
