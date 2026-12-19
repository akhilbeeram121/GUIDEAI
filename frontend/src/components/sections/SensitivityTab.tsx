import { useMutation, useQuery } from "@tanstack/react-query";
import { LoaderCircle, TrendingUp } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Callout, ErrorState, LoadingBlock } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, NativeSelect } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Table, TD, TH, THead, TR } from "@/components/ui/misc";
import { keys } from "@/hooks/queries";
import { api } from "@/lib/api";
import { cn, money, number, titleCase } from "@/lib/format";
import type { Assumption } from "@/lib/types";

interface SensitivitySeriesRow {
  change_percent: number;
  label: string;
  price_value: string;
  price_revenue: string;
  price_operating_profit: string;
  price_delta: string;
  price_break_even_units: string | null;
  volume_value: string;
  volume_revenue: string;
  volume_operating_profit: string;
  volume_delta: string;
  volume_break_even_units: string | null;
}

interface SensitivityCorner {
  key: string;
  label: string;
  driver: string;
  price_change_percent: number;
  volume_change_percent: number;
  price: string;
  units: string;
  revenue: string;
  operating_profit: string;
  delta_vs_base: string;
  break_even_units: string | null;
}

interface MatrixCell {
  price_change_percent: number;
  volume_change_percent: number;
  price: string;
  units: string;
  revenue: string;
  operating_profit: string;
  delta_vs_base: string;
  is_base?: boolean;
}

interface SensitivityResult {
  available: boolean;
  missing?: string[];
  currency?: string;
  unit_label?: string;
  range_percent?: number;
  base?: {
    price: string;
    variable_cost: string;
    units: string;
    fixed_costs: string;
    wastage_percent: string;
    contribution_per_unit: string | null;
    revenue: string;
    operating_profit: string;
    break_even_units: string | null;
  };
  series: SensitivitySeriesRow[];
  corners: SensitivityCorner[];
  matrix: {
    volume_percents: number[];
    price_percents: number[];
    rows: { price_change_percent: number; cells: MatrixCell[] }[];
  } | null;
  takeaway?: string;
  formulas?: { operating_profit: string; note: string };
}

interface ProductDefaults {
  name: string;
  price: string;
  variable_cost: string;
  units: string;
  fixed_costs: string;
  wastage_percent: string;
  unit_label: string;
}

function buildProductDefaults(rows: Assumption[]): ProductDefaults[] {
  const byProduct = new Map<string, ProductDefaults>();
  let fixedTotal = 0;
  let hasFixed = false;
  for (const row of rows) {
    const val = Number(row.amount);
    if (row.category === "fixed_cost") {
      fixedTotal += Number.isFinite(val) ? val : 0;
      hasFixed = true;
      continue;
    }
    if (!["price", "variable_cost", "volume", "wastage"].includes(row.category)) continue;
    const name = (row.product || "").trim() || "Main product";
    const entry =
      byProduct.get(name) ?? {
        name,
        price: "",
        variable_cost: "",
        units: "",
        fixed_costs: "",
        wastage_percent: "0",
        unit_label: "unit",
      };
    if (row.category === "price") {
      entry.price = String(val);
      if (row.unit) entry.unit_label = row.unit.replace(/^per\s+/i, "") || "unit";
    } else if (row.category === "variable_cost") {
      const prev = Number(entry.variable_cost || "0");
      entry.variable_cost = String(prev + (Number.isFinite(val) ? val : 0));
    } else if (row.category === "volume") {
      entry.units = String(val);
    } else if (row.category === "wastage") {
      entry.wastage_percent = String(val);
    }
    byProduct.set(name, entry);
  }
  const fixedStr = hasFixed ? String(fixedTotal) : "";
  return Array.from(byProduct.values()).map((p) => ({ ...p, fixed_costs: fixedStr }));
}

function fmtPct(v: number) {
  return v === 0 ? "Base" : `${v > 0 ? "+" : ""}${v}%`;
}

export function SensitivityTab({ businessId, currency }: { businessId: string; currency: string }) {
  const assumptions = useQuery({
    queryKey: keys.assumptions(businessId),
    queryFn: () => api<Assumption[]>(`/businesses/${businessId}/assumptions/`),
  });

  const productDefaults = useMemo(() => buildProductDefaults(assumptions.data ?? []), [assumptions.data]);
  const [selectedProduct, setSelectedProduct] = useState<string>("");
  const [inputs, setInputs] = useState({
    price: "",
    variable_cost: "",
    units: "",
    fixed_costs: "",
    wastage_percent: "0",
    unit_label: "unit",
  });
  const [hydratedKey, setHydratedKey] = useState<string>("");

  const activeProduct = selectedProduct || productDefaults[0]?.name || "";

  useEffect(() => {
    if (!assumptions.data) return;
    const match = productDefaults.find((p) => p.name === activeProduct);
    const key = match ? `${match.name}:${match.price}:${match.variable_cost}:${match.units}:${match.fixed_costs}:${match.wastage_percent}` : "empty";
    if (key === hydratedKey) return;
    setHydratedKey(key);
    if (match) {
      setInputs({
        price: match.price,
        variable_cost: match.variable_cost,
        units: match.units,
        fixed_costs: match.fixed_costs,
        wastage_percent: match.wastage_percent,
        unit_label: match.unit_label,
      });
    }
  }, [assumptions.data, productDefaults, activeProduct, hydratedKey]);

  const calc = useMutation({
    mutationFn: (payload: typeof inputs) =>
      api<SensitivityResult>(`/businesses/${businessId}/sensitivity/`, {
        method: "POST",
        body: {
          price: payload.price.trim() ? payload.price.replace(/,/g, "") : null,
          variable_cost: payload.variable_cost.trim() ? payload.variable_cost.replace(/,/g, "") : null,
          units: payload.units.trim() ? payload.units.replace(/,/g, "") : null,
          fixed_costs: payload.fixed_costs.trim() ? payload.fixed_costs.replace(/,/g, "") : null,
          wastage_percent: payload.wastage_percent.trim() ? payload.wastage_percent.replace(/,/g, "") : null,
          unit_label: payload.unit_label.trim() || "unit",
          max_percent: "20",
          step_percent: "5",
        },
      }),
  });

  const canCalculate =
    inputs.price.trim() !== "" &&
    inputs.variable_cost.trim() !== "" &&
    inputs.units.trim() !== "" &&
    inputs.fixed_costs.trim() !== "";

  // Auto-calculate when hydrated inputs are complete
  useEffect(() => {
    if (!canCalculate) return;
    const timer = window.setTimeout(() => {
      calc.mutate(inputs);
    }, 250);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [inputs.price, inputs.variable_cost, inputs.units, inputs.fixed_costs, inputs.wastage_percent, inputs.unit_label, businessId]);

  const result = calc.data;
  const lineData = useMemo(
    () =>
      (result?.series ?? []).map((row) => ({
        label: row.label,
        change_percent: row.change_percent,
        priceProfit: Number(row.price_operating_profit),
        volumeProfit: Number(row.volume_operating_profit),
        priceRevenue: Number(row.price_revenue),
        volumeRevenue: Number(row.volume_revenue),
      })),
    [result?.series],
  );

  const impactData = useMemo(
    () =>
      (result?.corners ?? []).slice(0, 4).map((c) => ({
        name: c.label,
        delta: Number(c.delta_vs_base),
        profit: Number(c.operating_profit),
      })),
    [result?.corners],
  );

  if (assumptions.isLoading) return <LoadingBlock label="Loading financial assumptions" />;
  if (assumptions.error) return <ErrorState error={assumptions.error} onRetry={() => assumptions.refetch()} />;

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <TrendingUp className="size-5" aria-hidden="true" /> Price &amp; volume sensitivity (±20%)
          </CardTitle>
          <CardDescription>
            Test how a ±20% shift in selling price or monthly sales volume changes your operating profit and break-even point. Changes here do not overwrite your saved assumptions.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {productDefaults.length > 1 ? (
            <div className="max-w-xs">
              <Field label="Load saved product" htmlFor="sens-product">
                <NativeSelect
                  id="sens-product"
                  value={activeProduct}
                  onChange={(e) => {
                    setSelectedProduct(e.target.value);
                    setHydratedKey("");
                  }}
                >
                  {productDefaults.map((p) => (
                    <option key={p.name} value={p.name}>
                      {titleCase(p.name)}
                    </option>
                  ))}
                </NativeSelect>
              </Field>
            </div>
          ) : null}
          <form
            className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6"
            onSubmit={(e) => {
              e.preventDefault();
              calc.mutate(inputs);
            }}
          >
            <Field label={`Selling price (${currency})`} htmlFor="sens-price">
              <Input
                id="sens-price"
                inputMode="decimal"
                placeholder="e.g. 250"
                value={inputs.price}
                onChange={(e) => setInputs((prev) => ({ ...prev, price: e.target.value }))}
              />
            </Field>
            <Field label={`Variable cost / unit`} htmlFor="sens-vc">
              <Input
                id="sens-vc"
                inputMode="decimal"
                placeholder="e.g. 130"
                value={inputs.variable_cost}
                onChange={(e) => setInputs((prev) => ({ ...prev, variable_cost: e.target.value }))}
              />
            </Field>
            <Field label="Monthly volume (units)" htmlFor="sens-units">
              <Input
                id="sens-units"
                inputMode="decimal"
                placeholder="e.g. 600"
                value={inputs.units}
                onChange={(e) => setInputs((prev) => ({ ...prev, units: e.target.value }))}
              />
            </Field>
            <Field label={`Monthly fixed costs`} htmlFor="sens-fixed">
              <Input
                id="sens-fixed"
                inputMode="decimal"
                placeholder="e.g. 45000"
                value={inputs.fixed_costs}
                onChange={(e) => setInputs((prev) => ({ ...prev, fixed_costs: e.target.value }))}
              />
            </Field>
            <Field label="Wastage (%)" htmlFor="sens-wastage">
              <Input
                id="sens-wastage"
                inputMode="decimal"
                placeholder="0"
                value={inputs.wastage_percent}
                onChange={(e) => setInputs((prev) => ({ ...prev, wastage_percent: e.target.value }))}
              />
            </Field>
            <div className="flex items-end">
              <Button type="submit" disabled={!canCalculate || calc.isPending} className="w-full">
                {calc.isPending ? <LoaderCircle className="animate-spin" /> : null} Update chart
              </Button>
            </div>
          </form>

          {!canCalculate ? (
            <Callout tone="warning" title="Enter all four core inputs to view the ±20% sensitivity chart">
              Fill in selling price, variable cost per unit, monthly volume, and monthly fixed costs above. Saved assumptions are pre-filled automatically.
            </Callout>
          ) : null}

          {calc.error ? <ErrorState error={calc.error} onRetry={() => calc.mutate(inputs)} /> : null}
        </CardContent>
      </Card>

      {result?.available && result.base ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-4">
              <p className="text-xs text-muted-foreground">Base revenue (monthly)</p>
              <p className="mt-1 text-xl font-bold text-navy">{money(result.base.revenue, currency, { decimals: 0 })}</p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {money(result.base.price, currency, { decimals: 2 })} × {number(result.base.units, 0)} {result.unit_label}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-muted-foreground">Base operating profit</p>
              <p className={cn("mt-1 text-xl font-bold", Number(result.base.operating_profit) < 0 ? "text-[#b91c1c]" : "text-navy")}>
                {money(result.base.operating_profit, currency, { decimals: 0 })}
              </p>
              <p className="mt-0.5 text-xs text-muted-foreground">After {money(result.base.fixed_costs, currency, { decimals: 0 })} fixed costs</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-muted-foreground">Price ±20% profit range</p>
              <p className="mt-1 text-sm font-bold text-navy">
                {money(result.corners[0]?.operating_profit, currency, { decimals: 0 })} to {money(result.corners[1]?.operating_profit, currency, { decimals: 0 })}
              </p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Swing: {money(Math.abs(Number(result.corners[1]?.delta_vs_base ?? 0)), currency, { decimals: 0 })} each way
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-muted-foreground">Volume ±20% profit range</p>
              <p className="mt-1 text-sm font-bold text-navy">
                {money(result.corners[2]?.operating_profit, currency, { decimals: 0 })} to {money(result.corners[3]?.operating_profit, currency, { decimals: 0 })}
              </p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Swing: {money(Math.abs(Number(result.corners[3]?.delta_vs_base ?? 0)), currency, { decimals: 0 })} each way
              </p>
            </Card>
          </div>

          {result.takeaway ? (
            <Callout tone="info" title="Key insight">
              {result.takeaway}
            </Callout>
          ) : null}

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Operating profit: ±20% price vs. ±20% volume</CardTitle>
                <CardDescription>Shows monthly operating profit as each driver moves independently from −20% to +20%.</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-72" role="img" aria-label="Line chart comparing effect of plus or minus 20 percent price and volume changes on operating profit">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={lineData} margin={{ top: 10, right: 16, left: 8, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e5e3dc" />
                      <XAxis dataKey="label" tick={{ fontSize: 12 }} />
                      <YAxis tick={{ fontSize: 11 }} width={76} tickFormatter={(v) => money(v, currency)} />
                      <Tooltip
                        formatter={(value: any, name: any) => [money(Number(value), currency, { decimals: 0 }), name]}
                        labelFormatter={(label) => `Change: ${label}`}
                      />
                      <Legend />
                      <ReferenceLine y={0} stroke="#64748b" strokeDasharray="4 4" />
                      <Line type="monotone" dataKey="priceProfit" name="Price (±20%)" stroke="#0a3d91" strokeWidth={3} dot={{ r: 4 }} activeDot={{ r: 6 }} />
                      <Line type="monotone" dataKey="volumeProfit" name="Volume (±20%)" stroke="#ff8a00" strokeWidth={3} dot={{ r: 4 }} activeDot={{ r: 6 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Profit change vs. base (±20% impact)</CardTitle>
                <CardDescription>Direct comparison of how much monthly profit rises or falls at the ±20% extremes.</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-72" role="img" aria-label="Bar chart showing profit change at minus 20 and plus 20 percent price and volume">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={impactData} layout="vertical" margin={{ top: 10, right: 20, left: 20, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e5e3dc" />
                      <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v) => money(v, currency)} />
                      <YAxis type="category" dataKey="name" width={92} tick={{ fontSize: 12 }} />
                      <Tooltip formatter={(v: any) => [money(Number(v), currency, { decimals: 0 }), "Profit change vs base"]} />
                      <ReferenceLine x={0} stroke="#64748b" />
                      <Bar dataKey="delta" name="Profit delta" radius={[4, 4, 4, 4]}>
                        {impactData.map((entry) => (
                          <Cell key={entry.name} fill={entry.delta < 0 ? "#c62828" : "#0a7a4b"} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>
          </div>

          {result.matrix ? (
            <Card>
              <CardHeader>
                <CardTitle>Combined matrix: Price × Volume operating profit</CardTitle>
                <CardDescription>What happens when both selling price and monthly volume shift together from −20% to +20%.</CardDescription>
              </CardHeader>
              <CardContent>
                <Table>
                  <THead>
                    <tr>
                      <TH>Price \ Volume</TH>
                      {result.matrix.volume_percents.map((vp) => (
                        <TH key={vp} className="text-right">
                          {fmtPct(vp)}
                        </TH>
                      ))}
                    </tr>
                  </THead>
                  <tbody>
                    {result.matrix.rows.map((row) => (
                      <TR key={row.price_change_percent}>
                        <TD className="font-semibold text-navy">{fmtPct(row.price_change_percent)}</TD>
                        {row.cells.map((cell) => {
                          const val = Number(cell.operating_profit);
                          const toneClass = cell.is_base
                            ? "bg-[#e8f0fe] font-bold text-navy ring-1 ring-inset ring-primary/40"
                            : val < 0
                              ? "bg-[#fef2f2] text-[#991b1b]"
                              : "bg-[#f0fdf4] text-[#166534]";
                          return (
                            <TD key={cell.volume_change_percent} className={cn("text-right tabular-nums", toneClass)}>
                              <div>{money(val, currency, { decimals: 0 })}</div>
                              {cell.is_base ? <Badge tone="info" className="mt-0.5">Base</Badge> : null}
                            </TD>
                          );
                        })}
                      </TR>
                    ))}
                  </tbody>
                </Table>
              </CardContent>
            </Card>
          ) : null}

          <Card>
            <CardHeader>
              <CardTitle>Step-by-step sensitivity table (−20% to +20%)</CardTitle>
              <CardDescription>{result.formulas?.note}</CardDescription>
            </CardHeader>
            <CardContent>
              <Table>
                <THead>
                  <tr>
                    <TH>Change</TH>
                    <TH className="text-right">Price scenario profit</TH>
                    <TH className="text-right">Price Δ vs base</TH>
                    <TH className="text-right">Price break-even</TH>
                    <TH className="text-right">Volume scenario profit</TH>
                    <TH className="text-right">Volume Δ vs base</TH>
                  </tr>
                </THead>
                <tbody>
                  {result.series.map((row) => (
                    <TR key={row.change_percent} className={row.change_percent === 0 ? "bg-[#f3f8ff]" : undefined}>
                      <TD className="font-semibold">{row.label}</TD>
                      <TD className="text-right tabular-nums">{money(row.price_operating_profit, currency, { decimals: 0 })}</TD>
                      <TD className={cn("text-right tabular-nums", Number(row.price_delta) < 0 ? "text-[#b91c1c]" : Number(row.price_delta) > 0 ? "text-[#166534]" : undefined)}>
                        {Number(row.price_delta) > 0 ? "+" : ""}
                        {money(row.price_delta, currency, { decimals: 0 })}
                      </TD>
                      <TD className="text-right tabular-nums">{row.price_break_even_units ? `${number(row.price_break_even_units, 0)}` : "N/A"}</TD>
                      <TD className="text-right tabular-nums">{money(row.volume_operating_profit, currency, { decimals: 0 })}</TD>
                      <TD className={cn("text-right tabular-nums", Number(row.volume_delta) < 0 ? "text-[#b91c1c]" : Number(row.volume_delta) > 0 ? "text-[#166534]" : undefined)}>
                        {Number(row.volume_delta) > 0 ? "+" : ""}
                        {money(row.volume_delta, currency, { decimals: 0 })}
                      </TD>
                    </TR>
                  ))}
                </tbody>
              </Table>
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
