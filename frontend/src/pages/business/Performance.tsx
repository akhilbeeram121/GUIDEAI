import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChartLine, LoaderCircle, TrendingUp } from "lucide-react";
import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";

import { Callout, EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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

const FORECAST_TONE: Record<string, "success" | "warning" | "neutral"> = { shown: "success", suppressed: "warning", ineligible: "neutral" };
const FORECAST_LABEL: Record<string, string> = { shown: "Forecast shown", suppressed: "Forecast suppressed", ineligible: "Not enough history" };

export default function Performance() {
  const { business } = useBusinessContext();
  const queryClient = useQueryClient();
  const currency = business.currency;
  const perf = useQuery({ queryKey: keys.performance(business.id), queryFn: () => api<PerformanceData>(`/businesses/${business.id}/performance/`) });
  const trends = useQuery({ queryKey: ["business", business.id, "trends"], queryFn: () => api<TrendData>(`/businesses/${business.id}/trends/`) });
  const forecasts = useQuery({ queryKey: ["business", business.id, "forecasts"], queryFn: () => api<Forecast[]>(`/businesses/${business.id}/forecasts/`) });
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

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Measure" title="Performance" description="Actual results against your plan, historical trends, and forecasts that are shown only when they beat a simple baseline." />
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
                {latest.backtest.length ? (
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
                ) : null}
                {latest.mae_method ? (
                  <p className="text-xs text-muted-foreground">
                    Mean absolute error: method {money(latest.mae_method, currency, { decimals: 2 })} vs baseline {money(latest.mae_baseline, currency, { decimals: 2 })} · history {latest.history_start?.slice(0, 7)} to {latest.history_end?.slice(0, 7)}
                  </p>
                ) : null}
                <ul className="list-inside list-disc text-xs text-muted-foreground">
                  {latest.limitations.map((l, i) => (
                    <li key={i}>{l}</li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No forecast evaluated yet.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
