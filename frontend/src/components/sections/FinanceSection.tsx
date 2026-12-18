import { Calculator, CircleHelp, TriangleAlert } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Callout, EmptyState } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TD, TH, THead, TR } from "@/components/ui/misc";
import { metricValue, money, number, titleCase } from "@/lib/format";
import { SOURCE_TYPE_LABELS } from "@/lib/labels";
import type { Metric } from "@/lib/types";

/** Inputs keep their exact stored value; only the display is formatted (money, counts, percentages). */
function inputValue(row: { category?: string; label?: string; value: string }, currency: string): string {
  const category = row.category ?? (/^units$/i.test(row.label ?? "") ? "volume" : "money");
  if (category === "volume") return number(row.value, 2);
  if (category === "wastage") return `${number(row.value, 2)}%`;
  return money(row.value, currency, { decimals: 2 });
}

const PRIMARY = ["contribution_per_unit", "contribution_margin_ratio", "revenue", "total_contribution", "operating_profit", "break_even_units", "break_even_revenue", "gross_margin"];

export function MetricGrid({ metrics, currency }: { metrics: Record<string, Metric>; currency: string }) {
  const keys = [...PRIMARY.filter((k) => metrics[k]), ...Object.keys(metrics).filter((k) => !PRIMARY.includes(k))];
  return (
    <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
      {keys.map((key) => {
        const metric = metrics[key];
        return (
          <div key={key} className="rounded-xl border border-border bg-card p-3" data-metric={key}>
            <dt className="text-xs text-muted-foreground">{metric.label}</dt>
            <dd>
              <span className={`mt-1 block text-lg font-bold ${metric.status === "ok" ? "text-navy" : "text-muted-foreground"}`}>{metricValue(metric, currency)}</span>
              {metric.status !== "ok" && metric.reason ? <span className="mt-1 block text-xs text-muted-foreground">{metric.reason}</span> : null}
            <details className="mt-1 text-xs text-muted-foreground">
              <summary className="cursor-pointer">Formula</summary>
              <p className="mt-1">{metric.formula}</p>
              <p className="mt-1">
                Inputs:{" "}
                {Object.entries(metric.inputs)
                  .filter(([, v]) => v !== null)
                  .map(([k, v]) => `${titleCase(k)} ${typeof v === "string" && v.trim() !== "" && Number.isFinite(Number(v)) ? number(v, 4) : v}`)
                  .join(" · ")}
              </p>
            </details>
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

export function FinanceSection({ data, module }: { data: any; module?: { status: string } }) {
  if (!data) return <EmptyState icon={Calculator} title="No financial analysis yet" description="Add your prices and costs, then run the financial feasibility analysis." />;
  const currency = data.currency ?? "INR";
  return (
    <div className="space-y-4">
      {data.missing_questions?.length ? (
        <Callout tone={module?.status === "needs_input" ? "warning" : "info"} title={module?.status === "needs_input" ? "Inputs needed before calculating" : "Some figures need more inputs"} icon={CircleHelp}>
          <ul className="list-inside list-disc">
            {data.missing_questions.map((q: any, i: number) => (
              <li key={i}>{q.question}</li>
            ))}
          </ul>
        </Callout>
      ) : null}
      {(data.products ?? []).map((product: any) => (
        <Card key={product.product}>
          <CardHeader>
            <CardTitle>
              {titleCase(product.product)} <span className="text-sm font-normal text-muted-foreground">· per {product.unit} · per {product.period ?? "period"}</span>
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <MetricGrid metrics={product.metrics} currency={currency} />
            {product.explanations?.length ? (
              <ul className="space-y-1 text-sm">
                {product.explanations.map((line: string, i: number) => (
                  <li key={i}>• {line}</li>
                ))}
              </ul>
            ) : null}
            {product.warnings?.length ? (
              <div className="rounded-lg border border-[#f5d9b3] bg-[#fff8ee] p-3 text-sm text-[#7a4300]" role="note">
                {product.warnings.map((w: string, i: number) => (
                  <p key={i} className="flex gap-2">
                    <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" /> {w}
                  </p>
                ))}
              </div>
            ) : null}
            {product.scenarios?.length ? (
              <div>
                <h4 className="mb-2 text-sm font-semibold text-navy">Scenarios (explicit assumptions)</h4>
                <div className="grid gap-4 lg:grid-cols-[1fr_1fr]">
                  <div className="h-56" role="img" aria-label="Operating profit by scenario">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={product.scenarios.map((s: any) => ({ name: titleCase(s.key), profit: Number(s.metrics.operating_profit?.exact_value ?? 0) }))}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e5e3dc" />
                        <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                        <YAxis tick={{ fontSize: 11 }} width={70} tickFormatter={(v) => money(v, currency)} />
                        <Tooltip formatter={(v: any) => money(v, currency)} />
                        <ReferenceLine y={0} stroke="#64748b" />
                        <Bar dataKey="profit" name="Operating profit" radius={[6, 6, 0, 0]}>
                          {product.scenarios.map((s: any) => (
                            <Cell key={s.key} fill={Number(s.metrics.operating_profit?.exact_value ?? 0) < 0 ? "#c62828" : s.key === "moderate" ? "#0a3d91" : "#0078ff"} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <ul className="space-y-2 text-sm">
                    {product.scenarios.map((s: any) => (
                      <li key={s.key} className="rounded-lg border border-border p-2">
                        <p className="font-medium">
                          {titleCase(s.key)}: {metricValue(s.metrics.operating_profit, currency)}
                        </p>
                        <p className="text-xs text-muted-foreground">{s.assumptions.join(" · ")}</p>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            ) : null}
            {product.sensitivity?.length ? (
              <details>
                <summary className="cursor-pointer text-sm font-semibold text-navy">Sensitivity (one change at a time)</summary>
                <Table className="mt-2">
                  <THead>
                    <tr>
                      <TH>Driver</TH>
                      <TH>Change</TH>
                      <TH>Operating profit</TH>
                      <TH>Difference</TH>
                    </tr>
                  </THead>
                  <tbody>
                    {product.sensitivity.map((row: any, i: number) => (
                      <TR key={i}>
                        <TD>{titleCase(row.driver)}</TD>
                        <TD>{row.change_percent}%</TD>
                        <TD>{money(row.operating_profit, currency, { decimals: 2 })}</TD>
                        <TD className={Number(row.delta_vs_base) < 0 ? "text-destructive" : "text-success"}>{money(row.delta_vs_base, currency, { decimals: 2 })}</TD>
                      </TR>
                    ))}
                  </tbody>
                </Table>
              </details>
            ) : null}
          </CardContent>
        </Card>
      ))}
      {data.portfolio?.metrics ? (
        <Card>
          <CardHeader>
            <CardTitle>All products together (monthly, stated mix)</CardTitle>
          </CardHeader>
          <CardContent>
            <MetricGrid metrics={data.portfolio.metrics} currency={currency} />
          </CardContent>
        </Card>
      ) : null}
      {data.startup?.metrics && Object.keys(data.startup.metrics).length ? (
        <Card>
          <CardHeader>
            <CardTitle>Startup costs and funding</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            <MetricGrid metrics={data.startup.metrics} currency={currency} />
            {data.startup.warnings?.map((w: string, i: number) => (
              <p key={i} className="text-sm text-[#7a4300]">
                {w}
              </p>
            ))}
          </CardContent>
        </Card>
      ) : null}
      {data.inputs_table?.length ? (
        <Card>
          <CardHeader>
            <CardTitle>Inputs used</CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <THead>
                <tr>
                  <TH>Input</TH>
                  <TH>Value</TH>
                  <TH>Source</TH>
                </tr>
              </THead>
              <tbody>
                {data.inputs_table.map((row: any, i: number) => (
                  <TR key={row.id ?? i}>
                    <TD>
                      {row.label}
                      {row.product ? <span className="text-muted-foreground"> · {row.product}</span> : null}
                    </TD>
                    <TD>
                      {inputValue(row, currency)} {row.category !== "wastage" && row.unit ? <span className="text-muted-foreground">{row.unit}</span> : null}
                    </TD>
                    <TD>
                      <Badge tone="outline">{SOURCE_TYPE_LABELS[row.source_type] ?? row.source_type}</Badge>
                    </TD>
                  </TR>
                ))}
              </tbody>
            </Table>
          </CardContent>
        </Card>
      ) : null}
      {data.disclaimer ? <p className="text-xs text-muted-foreground">{data.disclaimer}</p> : null}
    </div>
  );
}
