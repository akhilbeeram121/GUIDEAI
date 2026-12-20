import { ChevronDown, PlusCircle, TrendingUp } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown";
import { cn, money } from "@/lib/format";
import { useLocale } from "@/lib/i18n";
import type { FinancialOverviewData, PeriodKey } from "./types";

function formatCompactCurrency(value: number, currency: string): string {
  if (currency === "INR") {
    if (Math.abs(value) >= 100000) {
      return `₹${(value / 100000).toFixed(value % 100000 === 0 ? 0 : 1)}L`;
    }
    if (Math.abs(value) >= 1000) {
      return `₹${Math.round(value / 1000)}k`;
    }
    return `₹${Math.round(value)}`;
  }
  return money(value, currency, { decimals: 0 });
}

export function FinancialOverviewCard({
  businessId,
  data,
  currency,
}: {
  businessId: string;
  data?: FinancialOverviewData;
  currency: string;
}) {
  const { t } = useLocale();
  const [period, setPeriod] = useState<PeriodKey>("monthly");

  const periodLabels: Record<PeriodKey, string> = {
    monthly: t("finance.monthly"),
    quarterly: t("finance.quarterly"),
    yearly: t("finance.yearly"),
  };

  const activeCurrency = data?.currency || currency || "INR";
  const periodData = data?.periods?.[period];
  const summary = periodData?.summary;
  const series = periodData?.series ?? [];
  const hasActuals = Boolean(data?.has_actual_records);

  const revenueVal = summary?.revenue !== null && summary?.revenue !== undefined ? Number(summary.revenue) : null;
  const expensesVal = summary?.expenses !== null && summary?.expenses !== undefined ? Number(summary.expenses) : null;
  const netProfitVal = summary?.net_profit !== null && summary?.net_profit !== undefined ? Number(summary.net_profit) : null;

  return (
    <section
      aria-labelledby="financial-overview-heading"
      className="flex h-full flex-col rounded-2xl border border-[#E2E8F0] bg-white p-5 shadow-2xs sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="financial-overview-heading" className="text-[20px] font-semibold tracking-tight text-[#0F172A]">
            {t("finance.title")}
          </h2>
          {hasActuals && summary?.period_label ? (
            <p className="mt-0.5 text-xs text-[#64748B]">
              {t("finance.actualLabel")} · {summary.period_label}
            </p>
          ) : null}
        </div>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="h-9 gap-2 rounded-lg border-[#E2E8F0] bg-white px-3 text-sm font-medium text-[#0F172A] hover:bg-[#F5F7FA]"
              aria-label={`Reporting period: ${periodLabels[period]}`}
            >
              <span>{periodLabels[period]}</span>
              <ChevronDown className="size-4 text-[#64748B]" aria-hidden="true" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            {(["monthly", "quarterly", "yearly"] as PeriodKey[]).map((key) => (
              <DropdownMenuItem
                key={key}
                onSelect={() => setPeriod(key)}
                className={period === key ? "bg-[#F1F5F9] font-semibold" : undefined}
              >
                {periodLabels[key]}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      {!hasActuals ? (
        <div className="mt-5 flex flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-[#E2E8F0] bg-[#F5F7FA]/60 px-6 py-10 text-center">
          <div className="grid size-11 place-items-center rounded-full bg-white text-[#091A36] shadow-2xs">
            <TrendingUp className="size-5" aria-hidden="true" />
          </div>
          <p className="mt-3 text-base font-semibold text-[#0F172A]">{t("finance.noRecords")}</p>
          <p className="mt-1 max-w-sm text-sm text-[#64748B]">{t("finance.noRecordsSub")}</p>

          {data?.has_projections && (data.projected_monthly.revenue || data.projected_monthly.expenses) ? (
            <div className="mt-4 inline-flex flex-wrap items-center justify-center gap-3 rounded-lg border border-[#E2E8F0] bg-white px-4 py-2 text-xs text-[#64748B]">
              <span className="font-semibold uppercase tracking-wide text-[#091A36]">{t("finance.projectedLabel")}:</span>
              {data.projected_monthly.revenue ? (
                <span>
                  {t("finance.revenue")}: <strong className="text-[#0F172A]">{money(data.projected_monthly.revenue, activeCurrency)}</strong>/mo
                </span>
              ) : null}
              {data.projected_monthly.expenses ? (
                <span>
                  {t("finance.expenses")}: <strong className="text-[#0F172A]">{money(data.projected_monthly.expenses, activeCurrency)}</strong>/mo
                </span>
              ) : null}
            </div>
          ) : null}

          <div className="mt-5 flex flex-wrap items-center justify-center gap-2.5">
            <Button asChild size="sm" className="bg-[#091A36] text-white hover:bg-[#172F57]">
              <Link to={`/app/b/${businessId}/financials`}>
                <PlusCircle className="size-4" aria-hidden="true" /> {t("finance.addData")}
              </Link>
            </Button>
            <Button asChild size="sm" variant="outline" className="border-[#E2E8F0] bg-white text-[#0F172A] hover:bg-[#F5F7FA]">
              <Link to={`/app/b/${businessId}/performance`}>{t("finance.viewProjections")}</Link>
            </Button>
          </div>
        </div>
      ) : (
        <>
          <div className="mt-5 grid grid-cols-1 divide-y divide-[#E2E8F0] rounded-xl border border-[#E2E8F0] bg-[#FAFBFD] sm:grid-cols-3 sm:divide-x sm:divide-y-0">
            <div className="px-4 py-3.5">
              <p className="text-[13px] font-medium text-[#64748B]">{t("finance.revenue")}</p>
              <p className="mt-1 text-2xl font-bold tracking-tight text-[#0F172A]">
                {revenueVal !== null ? money(revenueVal, activeCurrency) : "—"}
              </p>
            </div>
            <div className="px-4 py-3.5">
              <p className="text-[13px] font-medium text-[#64748B]">{t("finance.expenses")}</p>
              <p className="mt-1 text-2xl font-bold tracking-tight text-[#0F172A]">
                {expensesVal !== null ? money(expensesVal, activeCurrency) : "—"}
              </p>
            </div>
            <div className="px-4 py-3.5">
              <p className="text-[13px] font-medium text-[#64748B]">{t("finance.netProfit")}</p>
              <p
                className={cn(
                  "mt-1 text-2xl font-bold tracking-tight",
                  netProfitVal === null
                    ? "text-[#0F172A]"
                    : netProfitVal >= 0
                      ? "text-[#16A34A]"
                      : "text-[#DC2626]",
                )}
              >
                {netProfitVal !== null ? money(netProfitVal, activeCurrency) : "—"}
              </p>
            </div>
          </div>

          <div className="mt-5 min-h-[230px] flex-1">
            <ResponsiveContainer width="100%" height={235}>
              <AreaChart data={series} margin={{ top: 14, right: 14, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="expensesFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#FF6500" stopOpacity={0.14} />
                    <stop offset="95%" stopColor="#FF6500" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="revenueFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#091A36" stopOpacity={0.08} />
                    <stop offset="95%" stopColor="#091A36" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#E2E8F0" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="label"
                  tick={{ fill: "#64748B", fontSize: 12 }}
                  axisLine={{ stroke: "#E2E8F0" }}
                  tickLine={false}
                />
                <YAxis
                  tickFormatter={(v) => formatCompactCurrency(Number(v), activeCurrency)}
                  tick={{ fill: "#64748B", fontSize: 12 }}
                  axisLine={false}
                  tickLine={false}
                  width={56}
                />
                <Tooltip
                  formatter={(value, name) => [
                    money(Number(value ?? 0), activeCurrency),
                    name === "revenue" ? t("finance.revenue") : t("finance.expenses"),
                  ]}
                  contentStyle={{
                    backgroundColor: "#FFFFFF",
                    borderColor: "#E2E8F0",
                    borderRadius: "10px",
                    fontSize: "13px",
                    boxShadow: "0 4px 12px rgba(15, 23, 42, 0.08)",
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="revenue"
                  name="revenue"
                  stroke="#091A36"
                  strokeWidth={2.25}
                  fill="url(#revenueFill)"
                  dot={{ r: 3.5, fill: "#FFFFFF", stroke: "#091A36", strokeWidth: 2 }}
                  activeDot={{ r: 5, fill: "#091A36" }}
                />
                <Area
                  type="monotone"
                  dataKey="expenses"
                  name="expenses"
                  stroke="#FF6500"
                  strokeWidth={2.25}
                  fill="url(#expensesFill)"
                  dot={{ r: 3.5, fill: "#FFFFFF", stroke: "#FF6500", strokeWidth: 2 }}
                  activeDot={{ r: 5, fill: "#FF6500" }}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>

          <div className="mt-2 flex flex-wrap items-center justify-center gap-6 text-xs font-medium text-[#64748B]">
            <span className="inline-flex items-center gap-2">
              <span className="h-0.5 w-5 bg-[#091A36]" aria-hidden="true" />
              {t("finance.revenue")}
            </span>
            <span className="inline-flex items-center gap-2">
              <span className="h-0.5 w-5 bg-[#FF6500]" aria-hidden="true" />
              {t("finance.expenses")}
            </span>
          </div>
        </>
      )}
    </section>
  );
}
