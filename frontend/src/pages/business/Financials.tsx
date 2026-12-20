import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Calculator, LoaderCircle, Pencil, Plus, Receipt, Trash2, Wallet } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link } from "react-router";
import { toast } from "sonner";
import { z } from "zod";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { FinanceSection, MetricGrid } from "@/components/sections/FinanceSection";
import { LoansTab } from "@/components/sections/LoansTab";
import { SensitivityTab } from "@/components/sections/SensitivityTab";
import { useLatestReport } from "@/components/sections/useReport";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input, NativeSelect } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Table, Tabs, TabsContent, TabsList, TabsTrigger, TD, TH, THead, TR } from "@/components/ui/misc";
import { keys } from "@/hooks/queries";
import { api, ApiError, errorMessage } from "@/lib/api";
import { date, money } from "@/lib/format";
import { ASSUMPTION_CATEGORIES, SOURCE_TYPE_LABELS } from "@/lib/labels";
import type { Assumption, CashFlow, FinancialRecord, Metric } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";

const toNumber = (v: string) => Number(v.replace(/,/g, ""));
// Each refinement skips values an earlier rule already rejected, so the owner sees one clear message.
const amount = z
  .string()
  .trim()
  .min(1, "Enter an amount.")
  .refine((v) => v === "" || !Number.isNaN(toNumber(v)), "Enter a number.")
  .refine((v) => v === "" || Number.isNaN(toNumber(v)) || toNumber(v) >= 0, "Must not be negative.");

export const assumptionSchema = z.object({
  category: z.string().min(1),
  label: z.string().trim().min(2, "Give the input a short label.").max(120),
  product: z.string().max(120).optional(),
  amount,
  unit: z.string().max(40).optional(),
  source_type: z.enum(["user_provided", "sourced", "assumed"]),
});

export const recordSchema = z.object({
  kind: z.enum(["sale", "expense"]),
  amount: amount.refine((v) => v === "" || Number.isNaN(toNumber(v)) || toNumber(v) < 0 || toNumber(v) > 0, "Amount must be greater than zero."),
  occurred_on: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Choose a date."),
  settled: z.boolean(),
  nature: z.enum(["actual", "estimate"]),
  category: z.string().max(80).optional(),
  description: z.string().max(300).optional(),
});

function today() {
  return new Date().toISOString().slice(0, 10);
}

function Calculator_({ currency, businessId }: { currency: string; businessId: string }) {
  const [values, setValues] = useState({ price: "", variable_cost: "", units: "", fixed_costs: "", unit_label: "unit" });
  const calc = useMutation({
    mutationFn: () =>
      api<{ metrics: Record<string, Metric>; warnings: string[]; missing: string[]; notes: string[] }>(`/businesses/${businessId}/calculate/`, {
        method: "POST",
        body: Object.fromEntries(Object.entries(values).map(([k, v]) => [k, v === "" ? null : v])),
      }),
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Calculator className="size-5" aria-hidden="true" /> Quick what-if calculator
        </CardTitle>
        <CardDescription>Not saved. Uses the same tested formulas as the analysis.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <form
          className="grid gap-3 sm:grid-cols-5"
          onSubmit={(e) => {
            e.preventDefault();
            calc.mutate();
          }}
        >
          {(
            [
              ["price", "Selling price"],
              ["variable_cost", "Variable cost / unit"],
              ["units", "Units sold"],
              ["fixed_costs", "Fixed costs"],
              ["unit_label", "Unit name"],
            ] as const
          ).map(([key, label]) => (
            <Field key={key} label={label} htmlFor={`calc-${key}`}>
              <Input id={`calc-${key}`} inputMode={key === "unit_label" ? undefined : "decimal"} value={values[key]} onChange={(e) => setValues((v) => ({ ...v, [key]: e.target.value }))} />
            </Field>
          ))}
          <div className="sm:col-span-5">
            <Button type="submit" disabled={calc.isPending}>
              {calc.isPending ? <LoaderCircle className="animate-spin" /> : null} Calculate
            </Button>
          </div>
        </form>
        {calc.data ? (
          <div className="space-y-2" aria-live="polite">
            <MetricGrid metrics={calc.data.metrics} currency={currency} />
            {calc.data.warnings.map((w, i) => (
              <p key={i} className="text-sm text-[#7a4300]">
                {w}
              </p>
            ))}
            {calc.data.notes.map((n, i) => (
              <p key={i} className="text-xs text-muted-foreground">
                {n}
              </p>
            ))}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

function AssumptionForm({ businessId, initial, onDone }: { businessId: string; initial?: Assumption; onDone: () => void }) {
  const queryClient = useQueryClient();
  const form = useForm<z.infer<typeof assumptionSchema>>({
    resolver: zodResolver(assumptionSchema),
    defaultValues: initial
      ? { category: initial.category, label: initial.label, product: initial.product, amount: String(Number(initial.amount)), unit: initial.unit, source_type: initial.source_type as "user_provided" }
      : { category: "price", label: "", product: "", amount: "", unit: "per unit", source_type: "user_provided" },
  });
  const category = form.watch("category");
  const meta = ASSUMPTION_CATEGORIES.find((c) => c.value === category);
  const save = useMutation({
    mutationFn: (values: z.infer<typeof assumptionSchema>) => {
      const body = { ...values, amount: values.amount.replace(/,/g, ""), product: meta?.perProduct ? values.product ?? "" : "" };
      return initial ? api(`/assumptions/${initial.id}/`, { method: "PATCH", body }) : api(`/businesses/${businessId}/assumptions/`, { method: "POST", body });
    },
    onSuccess: () => {
      toast.success(initial ? "Assumption updated" : "Assumption added");
      queryClient.invalidateQueries({ queryKey: keys.assumptions(businessId) });
      onDone();
    },
    onError: (e) => {
      if (e instanceof ApiError) Object.entries(e.fieldErrors()).forEach(([k, m]) => form.setError(k as "amount", { message: m }));
      toast.error(errorMessage(e));
    },
  });
  const { errors } = form.formState;
  return (
    <form className="grid gap-3 sm:grid-cols-2" noValidate onSubmit={form.handleSubmit((v) => save.mutate(v))}>
      <Field label="Type" htmlFor="a-category">
        <NativeSelect
          id="a-category"
          {...form.register("category", {
            onChange: (e) => form.setValue("unit", ASSUMPTION_CATEGORIES.find((c) => c.value === e.target.value)?.unit ?? ""),
          })}
        >
          {ASSUMPTION_CATEGORIES.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label="Label" htmlFor="a-label" error={errors.label?.message}>
        <Input id="a-label" placeholder="e.g. Flour, butter and packaging" aria-invalid={!!errors.label} aria-describedby="a-label-error" {...form.register("label")} />
      </Field>
      {meta?.perProduct ? (
        <Field label="Product" htmlFor="a-product" hint="Per-unit values are grouped by product.">
          <Input id="a-product" placeholder="e.g. Bread" {...form.register("product")} />
        </Field>
      ) : null}
      <Field label={category === "wastage" ? "Percent" : "Amount"} htmlFor="a-amount" error={errors.amount?.message}>
        <Input id="a-amount" inputMode="decimal" aria-invalid={!!errors.amount} aria-describedby="a-amount-error" {...form.register("amount")} />
      </Field>
      <Field label="Unit" htmlFor="a-unit">
        <Input id="a-unit" {...form.register("unit")} />
      </Field>
      <Field label="Source" htmlFor="a-source">
        <NativeSelect id="a-source" {...form.register("source_type")}>
          <option value="user_provided">From me</option>
          <option value="sourced">Sourced (quote, invoice, research)</option>
          <option value="assumed">Assumption / estimate</option>
        </NativeSelect>
      </Field>
      <div className="flex gap-2 sm:col-span-2">
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? <LoaderCircle className="animate-spin" /> : null} {initial ? "Save changes" : "Add assumption"}
        </Button>
        <Button variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function Assumptions({ businessId, currency }: { businessId: string; currency: string }) {
  const queryClient = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Assumption | null>(null);
  const list = useQuery({ queryKey: keys.assumptions(businessId), queryFn: () => api<Assumption[]>(`/businesses/${businessId}/assumptions/`) });
  const remove = useMutation({ mutationFn: (id: string) => api(`/assumptions/${id}/`, { method: "DELETE" }), onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.assumptions(businessId) }) });
  return (
    <Card>
      <CardHeader className="flex-row items-start justify-between gap-3">
        <div>
          <CardTitle>Editable assumptions</CardTitle>
          <CardDescription>Inputs for unit economics, break-even, scenarios and startup funding. Re-run the financial analysis after changes.</CardDescription>
        </div>
        <Button size="sm" onClick={() => setAdding(true)}>
          <Plus /> Add
        </Button>
      </CardHeader>
      <CardContent>
        {adding ? (
          <div className="mb-4 rounded-xl border border-border p-4">
            <AssumptionForm businessId={businessId} onDone={() => setAdding(false)} />
          </div>
        ) : null}
        {list.isLoading ? (
          <LoadingBlock rows={2} />
        ) : list.error ? (
          <ErrorState error={list.error} onRetry={() => list.refetch()} />
        ) : !list.data?.length ? (
          <EmptyState title="No assumptions yet" description="Start with the selling price and variable cost per unit of your main product." />
        ) : (
          <Table>
            <THead>
              <tr>
                <TH>Type</TH>
                <TH>Label</TH>
                <TH>Product</TH>
                <TH className="text-right">Value</TH>
                <TH>Source</TH>
                <TH>
                  <span className="sr-only">Actions</span>
                </TH>
              </tr>
            </THead>
            <tbody>
              {list.data.map((a) => (
                <TR key={a.id}>
                  <TD>{ASSUMPTION_CATEGORIES.find((c) => c.value === a.category)?.label ?? a.category}</TD>
                  <TD>{a.label}</TD>
                  <TD>{a.product || "—"}</TD>
                  <TD className="text-right font-medium">
                    {a.category === "wastage" ? `${Number(a.amount)}%` : a.category === "volume" ? Number(a.amount).toLocaleString("en-IN") : money(a.amount, currency, { decimals: 2 })} <span className="text-xs text-muted-foreground">{a.unit}</span>
                  </TD>
                  <TD>
                    <Badge tone="outline">{SOURCE_TYPE_LABELS[a.source_type] ?? a.source_type}</Badge>
                  </TD>
                  <TD className="whitespace-nowrap text-right">
                    <Button size="icon-sm" variant="ghost" aria-label={`Edit ${a.label}`} onClick={() => setEditing(a)}>
                      <Pencil />
                    </Button>
                    <ConfirmDialog title="Delete this assumption?" description={a.label} destructive confirmLabel="Delete" onConfirm={() => remove.mutateAsync(a.id)} trigger={<Button size="icon-sm" variant="ghost" aria-label={`Delete ${a.label}`}><Trash2 /></Button>} />
                  </TD>
                </TR>
              ))}
            </tbody>
          </Table>
        )}
        <Dialog open={!!editing} onOpenChange={(open) => !open && setEditing(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Edit assumption</DialogTitle>
            </DialogHeader>
            {editing ? <AssumptionForm businessId={businessId} initial={editing} onDone={() => setEditing(null)} /> : null}
          </DialogContent>
        </Dialog>
      </CardContent>
    </Card>
  );
}

function RecordForm({ businessId, initial, onDone }: { businessId: string; initial?: FinancialRecord; onDone: () => void }) {
  const queryClient = useQueryClient();
  const form = useForm<z.infer<typeof recordSchema>>({
    resolver: zodResolver(recordSchema),
    defaultValues: initial
      ? { kind: initial.kind, amount: String(Number(initial.amount)), occurred_on: initial.occurred_on, settled: initial.settled, nature: initial.nature, category: initial.category, description: initial.description }
      : { kind: "sale", amount: "", occurred_on: today(), settled: true, nature: "actual", category: "", description: "" },
  });
  const kind = form.watch("kind");
  const save = useMutation({
    mutationFn: (values: z.infer<typeof recordSchema>) => {
      const body = { ...values, amount: values.amount.replace(/,/g, "") };
      return initial ? api(`/financial-records/${initial.id}/`, { method: "PATCH", body }) : api(`/businesses/${businessId}/financial-records/`, { method: "POST", body });
    },
    onSuccess: () => {
      toast.success(initial ? "Record corrected" : "Record added");
      queryClient.invalidateQueries({ queryKey: keys.records(businessId) });
      queryClient.invalidateQueries({ queryKey: keys.cashFlow(businessId) });
      queryClient.invalidateQueries({ queryKey: keys.performance(businessId) });
      onDone();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const { errors } = form.formState;
  return (
    <form className="grid gap-3 sm:grid-cols-3" noValidate onSubmit={form.handleSubmit((v) => save.mutate(v))}>
      <Field label="Type" htmlFor="r-kind">
        <NativeSelect id="r-kind" {...form.register("kind")}>
          <option value="sale">Sale</option>
          <option value="expense">Expense</option>
        </NativeSelect>
      </Field>
      <Field label="Amount" htmlFor="r-amount" error={errors.amount?.message}>
        <Input id="r-amount" inputMode="decimal" aria-invalid={!!errors.amount} aria-describedby="r-amount-error" {...form.register("amount")} />
      </Field>
      <Field label="Date" htmlFor="r-date" error={errors.occurred_on?.message}>
        <Input id="r-date" type="date" max={today()} {...form.register("occurred_on")} />
      </Field>
      <Field label="Cash status" htmlFor="r-settled">
        <NativeSelect id="r-settled" value={String(form.watch("settled"))} onChange={(e) => form.setValue("settled", e.target.value === "true")}>
          <option value="true">{kind === "sale" ? "Received" : "Paid"}</option>
          <option value="false">{kind === "sale" ? "Not yet received" : "Not yet paid"}</option>
        </NativeSelect>
      </Field>
      <Field label="Actual or estimate" htmlFor="r-nature">
        <NativeSelect id="r-nature" {...form.register("nature")}>
          <option value="actual">Actual</option>
          <option value="estimate">Estimate</option>
        </NativeSelect>
      </Field>
      <Field label="Category (optional)" htmlFor="r-category">
        <Input id="r-category" {...form.register("category")} />
      </Field>
      <Field label="Description (optional)" htmlFor="r-description" className="sm:col-span-3">
        <Input id="r-description" {...form.register("description")} />
      </Field>
      <div className="flex gap-2 sm:col-span-3">
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? <LoaderCircle className="animate-spin" /> : null} {initial ? "Save correction" : "Add record"}
        </Button>
        <Button variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function Actuals({ businessId, currency }: { businessId: string; currency: string }) {
  const queryClient = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<FinancialRecord | null>(null);
  const records = useQuery({ queryKey: keys.records(businessId), queryFn: () => api<FinancialRecord[]>(`/businesses/${businessId}/financial-records/`) });
  const flow = useQuery({ queryKey: keys.cashFlow(businessId), queryFn: () => api<CashFlow>(`/businesses/${businessId}/cash-flow/`) });
  const book = useQuery({ queryKey: ["business", businessId, "cash-book"], queryFn: () => api<{ opening_balance: string; opening_date: string | null }>(`/businesses/${businessId}/cash-book/`) });
  const [opening, setOpening] = useState<string | null>(null);
  const [openingDate, setOpeningDate] = useState<string | null>(null);
  const saveBook = useMutation({
    mutationFn: () => api(`/businesses/${businessId}/cash-book/`, { method: "PUT", body: { opening_balance: opening ?? book.data?.opening_balance ?? "0", opening_date: (openingDate ?? book.data?.opening_date) || null } }),
    onSuccess: () => {
      toast.success("Opening cash saved");
      queryClient.invalidateQueries({ queryKey: keys.cashFlow(businessId) });
      book.refetch();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/financial-records/${id}/`, { method: "DELETE" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: keys.records(businessId) });
      queryClient.invalidateQueries({ queryKey: keys.cashFlow(businessId) });
    },
  });
  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-[1fr_1.2fr]">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Wallet className="size-5" aria-hidden="true" /> Cash position
            </CardTitle>
            <CardDescription>Received sales and paid expenses only. Estimates and unpaid items are excluded.</CardDescription>
          </CardHeader>
          <CardContent>
            {flow.isLoading ? (
              <LoadingBlock rows={1} />
            ) : flow.error ? (
              <ErrorState error={flow.error} />
            ) : flow.data ? (
              <div className="space-y-3" aria-live="polite">
              <dl className="grid grid-cols-2 gap-3 text-sm">
                {(
                  [
                    ["Opening cash", flow.data.opening_cash],
                    ["Cash received", flow.data.cash_received],
                    ["Cash paid", flow.data.cash_paid],
                    ["Net cash movement", flow.data.net_cash_movement],
                  ] as const
                ).map(([label, value]) => (
                  <div key={label} className="rounded-lg bg-[#f6f4ef] p-3">
                    <dt className="text-xs text-muted-foreground">{label}</dt>
                    <dd className="text-lg font-bold text-navy" data-testid={label.toLowerCase().replace(/ /g, "-")}>
                      {money(value, currency, { decimals: 2 })}
                    </dd>
                  </div>
                ))}
                <div className="col-span-2 rounded-lg bg-navy p-3 text-white">
                  <dt className="text-xs text-white/75">Closing cash</dt>
                  <dd className="text-2xl font-bold" data-testid="closing-cash">
                    {money(flow.data.closing_cash, currency, { decimals: 2 })}
                  </dd>
                </div>
              </dl>
              <p className="text-xs text-muted-foreground">
                Excluded: {flow.data.excluded_unsettled_records} unpaid/unreceived · {flow.data.excluded_estimate_records} estimate(s). {flow.data.formulas.closing_cash}
              </p>
              </div>
            ) : null}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Opening cash</CardTitle>
            <CardDescription>Cash in hand and bank at the start date.</CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end"
              onSubmit={(e) => {
                e.preventDefault();
                saveBook.mutate();
              }}
            >
              <Field label={`Opening balance (${currency})`} htmlFor="opening">
                <Input id="opening" inputMode="decimal" value={opening ?? book.data?.opening_balance ?? ""} onChange={(e) => setOpening(e.target.value)} />
              </Field>
              <Field label="As of date" htmlFor="opening-date">
                <Input id="opening-date" type="date" value={openingDate ?? book.data?.opening_date ?? ""} onChange={(e) => setOpeningDate(e.target.value)} />
              </Field>
              <Button type="submit" disabled={saveBook.isPending}>
                Save
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader className="flex-row items-start justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Receipt className="size-5" aria-hidden="true" /> Sales and expenses
            </CardTitle>
            <CardDescription>All records use {currency}; mixed currencies are rejected.</CardDescription>
          </div>
          <Button size="sm" onClick={() => setAdding(true)}>
            <Plus /> Add record
          </Button>
        </CardHeader>
        <CardContent>
          {adding ? (
            <div className="mb-4 rounded-xl border border-border p-4">
              <RecordForm businessId={businessId} onDone={() => setAdding(false)} />
            </div>
          ) : null}
          {records.isLoading ? (
            <LoadingBlock rows={2} />
          ) : records.error ? (
            <ErrorState error={records.error} onRetry={() => records.refetch()} />
          ) : !records.data?.length ? (
            <EmptyState title="No records yet" description="Record sales and expenses to track cash and compare actual results with your plan." />
          ) : (
            <Table>
              <THead>
                <tr>
                  <TH>Date</TH>
                  <TH>Type</TH>
                  <TH className="text-right">Amount</TH>
                  <TH>Status</TH>
                  <TH>Description</TH>
                  <TH>
                    <span className="sr-only">Actions</span>
                  </TH>
                </tr>
              </THead>
              <tbody>
                {records.data.map((r) => (
                  <TR key={r.id}>
                    <TD>{date(r.occurred_on)}</TD>
                    <TD>
                      <Badge tone={r.kind === "sale" ? "success" : "neutral"}>{r.kind === "sale" ? "Sale" : "Expense"}</Badge>
                    </TD>
                    <TD className="text-right font-medium">{money(r.amount, r.currency, { decimals: 2 })}</TD>
                    <TD>
                      <div className="flex flex-wrap gap-1">
                        <Badge tone={r.settled ? "info" : "warning"}>{r.settled ? (r.kind === "sale" ? "Received" : "Paid") : "Unsettled"}</Badge>
                        {r.nature === "estimate" ? <Badge tone="accent">Estimate</Badge> : null}
                        {r.source !== "manual" ? <Badge tone="outline">{r.source === "csv" ? "CSV" : "Integration"}</Badge> : null}
                      </div>
                    </TD>
                    <TD className="max-w-60 truncate">{r.description || r.category || "—"}</TD>
                    <TD className="whitespace-nowrap text-right">
                      <Button size="icon-sm" variant="ghost" aria-label="Correct record" onClick={() => setEditing(r)}>
                        <Pencil />
                      </Button>
                      <ConfirmDialog title="Delete this record?" description={`${r.kind} of ${money(r.amount, r.currency)} on ${date(r.occurred_on)}`} destructive confirmLabel="Delete" onConfirm={() => remove.mutateAsync(r.id)} trigger={<Button size="icon-sm" variant="ghost" aria-label="Delete record"><Trash2 /></Button>} />
                    </TD>
                  </TR>
                ))}
              </tbody>
            </Table>
          )}
        </CardContent>
      </Card>
      <Dialog open={!!editing} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>Correct record</DialogTitle>
          </DialogHeader>
          {editing ? <RecordForm businessId={businessId} initial={editing} onDone={() => setEditing(null)} /> : null}
        </DialogContent>
      </Dialog>
    </div>
  );
}

export default function Financials() {
  const { business } = useBusinessContext();
  const report = useLatestReport(business.id);
  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Financial Feasibility Agent"
        title="Financials"
        description="Every number is calculated by tested formulas from your inputs. Formulas and inputs are shown; nothing here guarantees profit."
        actions={
          <Button asChild variant="outline">
            <Link to={`/app/b/${business.id}/analysis`}>Re-run financial analysis</Link>
          </Button>
        }
      />
      <Tabs defaultValue="analysis">
        <TabsList>
          <TabsTrigger value="analysis">Unit economics</TabsTrigger>
          <TabsTrigger value="assumptions">Assumptions</TabsTrigger>
          <TabsTrigger value="actuals">Actuals & cash flow</TabsTrigger>
          <TabsTrigger value="sensitivity">Sensitivity</TabsTrigger>
          <TabsTrigger value="loans">EMI & loans</TabsTrigger>
        </TabsList>
        <TabsContent value="analysis" className="space-y-6">
          {report.isLoading ? <LoadingBlock /> : report.error ? <ErrorState error={report.error} /> : <FinanceSection data={report.data?.sections?.financials} module={report.data?.sections?.modules?.financial_feasibility} />}
          <Calculator_ currency={business.currency} businessId={business.id} />
        </TabsContent>
        <TabsContent value="assumptions">
          <Assumptions businessId={business.id} currency={business.currency} />
        </TabsContent>
        <TabsContent value="actuals">
          <Actuals businessId={business.id} currency={business.currency} />
        </TabsContent>
        <TabsContent value="sensitivity">
          <SensitivityTab businessId={business.id} currency={business.currency} />
        </TabsContent>
        <TabsContent value="loans">
          <LoansTab businessId={business.id} currency={business.currency} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
