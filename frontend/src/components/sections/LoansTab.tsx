import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, ChevronDown, ChevronUp, ExternalLink, FileText, Landmark, ListChecks, LoaderCircle, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Callout, ErrorState, LoadingBlock } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Table, TD, TH, THead, TR } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { cn, money } from "@/lib/format";

interface LoanStep {
  title: string;
  detail: string;
}

interface LoanOption {
  key: string;
  name: string;
  short_name: string;
  category: string;
  provider_type: string;
  min_amount: number;
  max_amount: number;
  tiers: string;
  indicative_rate_min: string;
  indicative_rate_max: string;
  default_rate: string;
  max_tenure_months: number;
  collateral: string;
  subsidy: string;
  official_url: string;
  official_label: string;
  apply_url: string;
  apply_label: string;
  eligibility: string[];
  documents: string[];
  steps: LoanStep[];
  status: "likely_eligible" | "check_criteria" | "out_of_range";
  status_label: string;
  fit_reasons: string[];
  cautions: string[];
  estimated_emi: {
    amount_used: string;
    rate_percent: string;
    tenure_months: number;
    monthly_emi: string;
    total_interest: string;
    capped: boolean;
  };
}

interface LoanOptionsResponse {
  currency: string;
  emi: {
    principal: string;
    annual_rate_percent: string;
    tenure_months: number;
    moratorium_months: number;
    moratorium_monthly_interest: string;
    monthly_emi: string;
    total_interest: string;
    total_payment: string;
    interest_share_percent: string;
    yearly_schedule: { year: number; opening_balance: string; payment: string; principal: string; interest: string; closing_balance: string }[];
    monthly_schedule: { month: number; phase: string; opening_balance: string; payment: string; principal: string; interest: string; closing_balance: string }[];
    formula: string;
  };
  affordability: {
    status: "comfortable" | "manageable" | "stretched" | "unknown";
    label: string;
    ratio_percent: string | null;
    monthly_operating_profit?: string;
    remaining_profit: string | null;
    message: string;
  };
  context: {
    funding_gap: string | null;
    startup_total: string | null;
    monthly_operating_profit: string | null;
    activity: string | null;
    stage: string | null;
    state: string | null;
  };
  options: LoanOption[];
  disclaimer: string;
}

const STATUS_BADGE: Record<LoanOption["status"], "success" | "warning" | "neutral"> = {
  likely_eligible: "success",
  check_criteria: "warning",
  out_of_range: "neutral",
};

const TENURE_PRESETS = [12, 24, 36, 60, 84];

function LoanCard({
  option,
  currency,
  onUseScheme,
}: {
  option: LoanOption;
  currency: string;
  onUseScheme: (amount: string, rate: string, tenure: number) => void;
}) {
  const [expanded, setExpanded] = useState(option.status === "likely_eligible");

  return (
    <Card className="overflow-hidden">
      <div className="p-4 sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-base font-semibold text-navy">{option.name}</h3>
              <Badge tone={STATUS_BADGE[option.status]}>{option.status_label}</Badge>
              <Badge tone="outline">{option.category}</Badge>
            </div>
            <p className="text-xs text-muted-foreground">
              {option.provider_type} · {option.tiers}
            </p>
          </div>
          <div className="shrink-0 text-left sm:text-right">
            <p className="text-xs text-muted-foreground">Indicative EMI ({option.estimated_emi.rate_percent}% · {option.estimated_emi.tenure_months}m)</p>
            <p className="text-lg font-bold text-navy">{money(option.estimated_emi.monthly_emi, currency, { decimals: 0 })}/mo</p>
            {option.estimated_emi.capped ? (
              <p className="text-[0.7rem] text-[#7a4300]">Capped at {money(option.estimated_emi.amount_used, currency, { decimals: 0 })}</p>
            ) : null}
          </div>
        </div>

        <dl className="mt-3 grid gap-2 rounded-lg bg-[#f6f4ef] p-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt className="text-muted-foreground">Typical limit</dt>
            <dd className="font-semibold text-navy">
              {money(option.min_amount, currency, { decimals: 0 })} – {money(option.max_amount, currency, { decimals: 0 })}
            </dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Indicative rate (p.a.)</dt>
            <dd className="font-semibold text-navy">
              {option.indicative_rate_min}% – {option.indicative_rate_max}%
            </dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Max tenure</dt>
            <dd className="font-semibold text-navy">{option.max_tenure_months} months</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Collateral</dt>
            <dd className="font-medium text-foreground">{option.collateral}</dd>
          </div>
        </dl>

        {option.fit_reasons.length || option.cautions.length ? (
          <div className="mt-3 space-y-1 text-xs">
            {option.fit_reasons.map((reason, idx) => (
              <p key={idx} className="flex items-start gap-1.5 text-[#166534]">
                <CheckCircle2 className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" /> {reason}
              </p>
            ))}
            {option.cautions.map((caution, idx) => (
              <p key={idx} className="text-[#7a4300]">
                • {caution}
              </p>
            ))}
          </div>
        ) : null}

        <div className="mt-4 flex flex-wrap items-center gap-2">
          <Button size="sm" variant="outline" onClick={() => setExpanded((prev) => !prev)} aria-expanded={expanded}>
            {expanded ? <ChevronUp /> : <ChevronDown />}
            {expanded ? "Hide eligibility, documents & steps" : "View eligibility, documents & steps"}
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => onUseScheme(option.estimated_emi.amount_used, option.default_rate, option.estimated_emi.tenure_months)}
          >
            Load into EMI calculator
          </Button>
          <a
            href={option.official_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 px-2 text-xs font-medium text-primary hover:underline"
          >
            Official portal ({option.official_label}) <ExternalLink className="size-3" aria-hidden="true" />
          </a>
        </div>
      </div>

      {expanded ? (
        <div className="border-t border-border bg-[#fbfaf7] p-4 sm:p-5">
          <div className="grid gap-5 lg:grid-cols-2">
            <div>
              <h4 className="flex items-center gap-1.5 text-sm font-semibold text-navy">
                <ShieldCheck className="size-4" aria-hidden="true" /> Eligibility criteria
              </h4>
              <ul className="mt-2 space-y-1.5 text-sm">
                {option.eligibility.map((item, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-primary" aria-hidden="true" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-xs text-muted-foreground">
                <strong>Subsidy / benefit:</strong> {option.subsidy}
              </p>
            </div>

            <div>
              <h4 className="flex items-center gap-1.5 text-sm font-semibold text-navy">
                <FileText className="size-4" aria-hidden="true" /> Required documents
              </h4>
              <ul className="mt-2 space-y-1.5 text-sm">
                {option.documents.map((doc, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-orange" aria-hidden="true" />
                    <span>{doc}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <div className="mt-5">
            <h4 className="flex items-center gap-1.5 text-sm font-semibold text-navy">
              <ListChecks className="size-4" aria-hidden="true" /> Step-by-step application process
            </h4>
            <ol className="mt-2 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              {option.steps.map((step, idx) => (
                <li key={idx} className="rounded-lg border border-border bg-card p-3 text-sm">
                  <div className="flex items-center gap-2">
                    <span className="grid size-5 shrink-0 place-items-center rounded-full bg-navy text-xs font-bold text-white">{idx + 1}</span>
                    <span className="font-semibold text-navy">{step.title}</span>
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">{step.detail}</p>
                </li>
              ))}
            </ol>
          </div>
        </div>
      ) : null}
    </Card>
  );
}

export function LoansTab({ businessId, currency }: { businessId: string; currency: string }) {
  const [form, setForm] = useState({
    principal: "",
    annual_rate_percent: "10.5",
    tenure_months: "36",
    moratorium_months: "0",
  });
  const [initialized, setInitialized] = useState(false);
  const [filter, setFilter] = useState<"all" | "likely_eligible" | "check_criteria">("all");
  const [scheduleMode, setScheduleMode] = useState<"yearly" | "monthly">("yearly");

  const load = useMutation({
    mutationFn: (payload?: Partial<typeof form>) => {
      const src = payload ?? form;
      return api<LoanOptionsResponse>(`/businesses/${businessId}/loans/options/`, {
        method: "POST",
        body: {
          principal: src.principal?.trim() ? src.principal.replace(/,/g, "") : null,
          annual_rate_percent: src.annual_rate_percent?.trim() ? src.annual_rate_percent.replace(/,/g, "") : "10.5",
          tenure_months: Number.parseInt(src.tenure_months || "36", 10) || 36,
          moratorium_months: Number.parseInt(src.moratorium_months || "0", 10) || 0,
        },
      });
    },
    onSuccess: (data) => {
      if (!initialized) {
        setInitialized(true);
        setForm((prev) => ({ ...prev, principal: String(Math.round(Number(data.emi.principal))) }));
      }
    },
  });

  useEffect(() => {
    load.mutate({ principal: "", annual_rate_percent: "10.5", tenure_months: "36", moratorium_months: "0" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [businessId]);

  const data = load.data;
  const filteredOptions = (data?.options ?? []).filter((opt) => (filter === "all" ? true : opt.status === filter));
  const chartData = (data?.emi.yearly_schedule ?? []).map((row) => ({
    year: `Year ${row.year}`,
    Principal: Number(row.principal),
    Interest: Number(row.interest),
  }));

  const affordabilityTone =
    data?.affordability.status === "comfortable"
      ? "info"
      : data?.affordability.status === "manageable" || data?.affordability.status === "stretched"
        ? "warning"
        : "info";

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Landmark className="size-5" aria-hidden="true" /> EMI calculator &amp; business loan options
          </CardTitle>
          <CardDescription>
            Calculate exact reducing-balance EMI, check repayment affordability against your operating profit, and explore Indian MSME loan schemes with eligibility, required documents, and step-by-step instructions.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form
            className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5"
            onSubmit={(e) => {
              e.preventDefault();
              load.mutate(form);
            }}
          >
            <Field label={`Loan amount (${currency})`} htmlFor="loan-principal">
              <Input
                id="loan-principal"
                inputMode="decimal"
                placeholder="e.g. 200000"
                value={form.principal}
                onChange={(e) => setForm((prev) => ({ ...prev, principal: e.target.value }))}
              />
            </Field>
            <Field label="Interest rate (% p.a.)" htmlFor="loan-rate">
              <Input
                id="loan-rate"
                inputMode="decimal"
                placeholder="10.5"
                value={form.annual_rate_percent}
                onChange={(e) => setForm((prev) => ({ ...prev, annual_rate_percent: e.target.value }))}
              />
            </Field>
            <Field label="Tenure (months)" htmlFor="loan-tenure">
              <Input
                id="loan-tenure"
                inputMode="numeric"
                placeholder="36"
                value={form.tenure_months}
                onChange={(e) => setForm((prev) => ({ ...prev, tenure_months: e.target.value }))}
              />
            </Field>
            <Field label="Moratorium (months)" htmlFor="loan-moratorium" hint="Interest-only initial months">
              <Input
                id="loan-moratorium"
                inputMode="numeric"
                placeholder="0"
                value={form.moratorium_months}
                onChange={(e) => setForm((prev) => ({ ...prev, moratorium_months: e.target.value }))}
              />
            </Field>
            <div className="flex items-end">
              <Button type="submit" disabled={load.isPending} className="w-full">
                {load.isPending ? <LoaderCircle className="animate-spin" /> : null} Calculate EMI
              </Button>
            </div>
          </form>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-muted-foreground">Quick tenure:</span>
            {TENURE_PRESETS.map((months) => (
              <Button
                key={months}
                size="sm"
                type="button"
                variant={Number(form.tenure_months) === months ? "default" : "outline"}
                onClick={() => {
                  const next = { ...form, tenure_months: String(months) };
                  setForm(next);
                  load.mutate(next);
                }}
              >
                {months}m ({months / 12}y)
              </Button>
            ))}
          </div>

          {load.error ? <ErrorState error={load.error} onRetry={() => load.mutate(form)} /> : null}
        </CardContent>
      </Card>

      {load.isPending && !data ? <LoadingBlock label="Calculating EMI and evaluating loan options" /> : null}

      {data ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="bg-navy p-4 text-white">
              <p className="text-xs text-white/75">Monthly EMI</p>
              <p className="mt-1 text-2xl font-bold" data-testid="loan-monthly-emi">
                {money(data.emi.monthly_emi, currency, { decimals: 0 })}
              </p>
              <p className="mt-0.5 text-xs text-white/75">
                {data.emi.tenure_months} months @ {data.emi.annual_rate_percent}% p.a.
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-muted-foreground">Principal amount</p>
              <p className="mt-1 text-xl font-bold text-navy">{money(data.emi.principal, currency, { decimals: 0 })}</p>
              {data.context.funding_gap && Number(data.context.funding_gap) > 0 ? (
                <p className="mt-0.5 text-xs text-muted-foreground">Funding gap: {money(data.context.funding_gap, currency, { decimals: 0 })}</p>
              ) : null}
            </Card>
            <Card className="p-4">
              <p className="text-xs text-muted-foreground">Total interest payable</p>
              <p className="mt-1 text-xl font-bold text-[#c2410c]">{money(data.emi.total_interest, currency, { decimals: 0 })}</p>
              <p className="mt-0.5 text-xs text-muted-foreground">{data.emi.interest_share_percent}% of total repayment</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-muted-foreground">Total repayment</p>
              <p className="mt-1 text-xl font-bold text-navy">{money(data.emi.total_payment, currency, { decimals: 0 })}</p>
              {data.emi.moratorium_months > 0 ? (
                <p className="mt-0.5 text-xs text-muted-foreground">
                  Moratorium: {money(data.emi.moratorium_monthly_interest, currency, { decimals: 0 })}/mo × {data.emi.moratorium_months}m
                </p>
              ) : null}
            </Card>
          </div>

          <Callout tone={affordabilityTone} title={`Affordability check: ${data.affordability.label}`}>
            <p>{data.affordability.message}</p>
            {data.affordability.ratio_percent && data.affordability.monthly_operating_profit ? (
              <p className="mt-1 text-xs">
                EMI is <strong>{data.affordability.ratio_percent}%</strong> of your estimated monthly operating profit ({money(data.affordability.monthly_operating_profit, currency, { decimals: 0 })}). Estimated profit left after EMI:{" "}
                <strong>{money(data.affordability.remaining_profit ?? 0, currency, { decimals: 0 })}/month</strong>.
              </p>
            ) : null}
          </Callout>

          {chartData.length > 0 ? (
            <div className="grid gap-4 lg:grid-cols-[1fr_1.3fr]">
              <Card>
                <CardHeader>
                  <CardTitle>Year-wise principal vs. interest</CardTitle>
                  <CardDescription>Early EMIs pay more interest; later EMIs reduce principal faster.</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="h-64" role="img" aria-label="Stacked bar chart showing principal and interest paid each year">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={chartData} margin={{ top: 10, right: 12, left: 6, bottom: 4 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e5e3dc" />
                        <XAxis dataKey="year" tick={{ fontSize: 12 }} />
                        <YAxis tick={{ fontSize: 11 }} width={72} tickFormatter={(v) => money(v, currency)} />
                        <Tooltip formatter={(v: any, name: any) => [money(Number(v), currency, { decimals: 0 }), name]} />
                        <Legend />
                        <Bar dataKey="Principal" stackId="a" fill="#0a3d91" radius={[0, 0, 0, 0]} />
                        <Bar dataKey="Interest" stackId="a" fill="#ff8a00" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="flex flex-row items-start justify-between gap-2">
                  <div>
                    <CardTitle>Repayment schedule</CardTitle>
                    <CardDescription>{data.emi.formula}</CardDescription>
                  </div>
                  <div className="flex shrink-0 gap-1">
                    <Button size="sm" variant={scheduleMode === "yearly" ? "default" : "outline"} onClick={() => setScheduleMode("yearly")}>
                      Yearly
                    </Button>
                    <Button size="sm" variant={scheduleMode === "monthly" ? "default" : "outline"} onClick={() => setScheduleMode("monthly")}>
                      Monthly
                    </Button>
                  </div>
                </CardHeader>
                <CardContent>
                  <div className="max-h-64 overflow-y-auto">
                    <Table>
                      <THead>
                        <tr>
                          <TH>{scheduleMode === "yearly" ? "Year" : "Month"}</TH>
                          <TH className="text-right">Opening</TH>
                          <TH className="text-right">Principal</TH>
                          <TH className="text-right">Interest</TH>
                          <TH className="text-right">Closing</TH>
                        </tr>
                      </THead>
                      <tbody>
                        {scheduleMode === "yearly"
                          ? data.emi.yearly_schedule.map((row) => (
                              <TR key={row.year}>
                                <TD className="font-medium">Year {row.year}</TD>
                                <TD className="text-right tabular-nums">{money(row.opening_balance, currency, { decimals: 0 })}</TD>
                                <TD className="text-right tabular-nums">{money(row.principal, currency, { decimals: 0 })}</TD>
                                <TD className="text-right tabular-nums">{money(row.interest, currency, { decimals: 0 })}</TD>
                                <TD className="text-right tabular-nums">{money(row.closing_balance, currency, { decimals: 0 })}</TD>
                              </TR>
                            ))
                          : data.emi.monthly_schedule.map((row) => (
                              <TR key={row.month}>
                                <TD className="font-medium">
                                  M{row.month} {row.phase === "moratorium" ? <Badge tone="warning" className="ml-1">Moratorium</Badge> : null}
                                </TD>
                                <TD className="text-right tabular-nums">{money(row.opening_balance, currency, { decimals: 0 })}</TD>
                                <TD className="text-right tabular-nums">{money(row.principal, currency, { decimals: 0 })}</TD>
                                <TD className="text-right tabular-nums">{money(row.interest, currency, { decimals: 0 })}</TD>
                                <TD className="text-right tabular-nums">{money(row.closing_balance, currency, { decimals: 0 })}</TD>
                              </TR>
                            ))}
                      </tbody>
                    </Table>
                  </div>
                </CardContent>
              </Card>
            </div>
          ) : null}

          <div className="space-y-3">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-lg font-semibold text-navy">Available loan options ({filteredOptions.length})</h2>
                <p className="text-xs text-muted-foreground">Evaluated against your loan amount, business stage, and sector. Click any scheme for eligibility, documents, and step-by-step instructions.</p>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {(
                  [
                    ["all", "All"],
                    ["likely_eligible", "Likely eligible"],
                    ["check_criteria", "Check criteria"],
                  ] as const
                ).map(([key, label]) => (
                  <Button key={key} size="sm" variant={filter === key ? "default" : "outline"} onClick={() => setFilter(key)}>
                    {label}
                  </Button>
                ))}
              </div>
            </div>

            {filteredOptions.map((option) => (
              <LoanCard
                key={option.key}
                option={option}
                currency={currency}
                onUseScheme={(amount, rate, tenure) => {
                  const next = {
                    ...form,
                    principal: String(Math.round(Number(amount))),
                    annual_rate_percent: rate,
                    tenure_months: String(tenure),
                    moratorium_months: "0",
                  };
                  setForm(next);
                  load.mutate(next);
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
              />
            ))}
          </div>

          <p className={cn("rounded-lg border border-border bg-[#fbfaf7] p-3 text-xs text-muted-foreground")}>{data.disclaimer}</p>
        </>
      ) : null}
    </div>
  );
}
