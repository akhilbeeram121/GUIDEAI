import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, BadgeCheck, CircleHelp, ExternalLink, FileText, History, LoaderCircle, Pencil, RefreshCw, ShieldCheck, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { toast } from "sonner";
import { z } from "zod";

import { MissingInputsCard } from "@/components/common/MissingInputsCard";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Callout, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { useLatestReport } from "@/components/sections/useReport";
import { ViabilityScoreGauge } from "@/components/viability/ViabilityScoreGauge";
import type { ViabilityAssessment } from "@/components/viability/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, NativeSelect } from "@/components/ui/input";
import { FieldError } from "@/components/ui/label";
import { keys, useProfileSchema } from "@/hooks/queries";
import { api, ApiError, errorMessage, newIdempotencyKey } from "@/lib/api";
import { cn, dateTime, money } from "@/lib/format";
import { APPLICABILITY, ASSUMPTION_CATEGORIES } from "@/lib/labels";
import type { AnalysisRun, Assumption, Fact, FieldDef, ProfileVersion } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";
import { factDisplay } from "./Onboarding";

const SOURCE: Record<string, { label: string; tone: "info" | "success" | "neutral" | "warning" }> = {
  conversation: { label: "From your answers", tone: "info" },
  correction: { label: "Corrected by you", tone: "success" },
  inferred: { label: "Inferred", tone: "warning" },
};

export function validateFieldValue(field: Pick<FieldDef, "kind" | "label">, raw: string | string[]): { ok: true; value: any } | { ok: false; error: string } {
  if (Array.isArray(raw)) return raw.length ? { ok: true, value: raw } : { ok: false, error: "Choose at least one option or mark it unknown." };
  const text = raw.trim();
  if (!text) return { ok: false, error: `Enter a value for ${field.label.toLowerCase()} or mark it unknown.` };
  if (field.kind === "money" || field.kind === "number") {
    const parsed = z.coerce.number().min(0).safeParse(text.replace(/,/g, ""));
    return parsed.success ? { ok: true, value: String(parsed.data) } : { ok: false, error: "Enter a number that is zero or more." };
  }
  if (field.kind === "int") {
    const parsed = z.coerce.number().int().min(0).max(100000).safeParse(text);
    return parsed.success ? { ok: true, value: parsed.data } : { ok: false, error: "Enter a whole number." };
  }
  if (field.kind === "list") return { ok: true, value: text.split(",").map((s) => s.trim()).filter(Boolean) };
  if (text.length > 600) return { ok: false, error: "Keep this under 600 characters." };
  return { ok: true, value: text };
}

function FieldEditor({ field, fact, onDone }: { field: FieldDef; fact?: Fact; onDone: () => void }) {
  const { business } = useBusinessContext();
  const queryClient = useQueryClient();
  const initial = fact?.status === "known" ? fact.value : field.kind === "multi_enum" ? [] : "";
  const [value, setValue] = useState<string | string[]>(Array.isArray(initial) ? (field.kind === "list" ? initial.join(", ") : initial) : initial === null ? "" : String(initial));
  const [error, setError] = useState<string | undefined>();
  const save = useMutation({
    mutationFn: (body: object) => api(`/businesses/${business.id}/`, { method: "PATCH", body }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: keys.business(business.id) });
      queryClient.invalidateQueries({ queryKey: keys.onboarding(business.id) });
      toast.success(`${field.label} updated`);
      onDone();
    },
    onError: (e) => setError(e instanceof ApiError ? Object.values(e.fieldErrors())[0] ?? e.message : errorMessage(e)),
  });
  const id = `edit-${field.key.replace(/\./g, "-")}`;
  const submit = () => {
    const checked = validateFieldValue(field, value);
    if (!checked.ok) return setError(checked.error);
    setError(undefined);
    save.mutate({ facts: { [field.key]: checked.value } });
  };
  return (
    <div className="mt-2 space-y-2 rounded-lg border border-primary/30 bg-[#f7faff] p-3">
      <label htmlFor={id} className="sr-only">
        {field.label}
      </label>
      {field.kind === "enum" || field.kind === "currency" ? (
        <NativeSelect id={id} value={value as string} onChange={(e) => setValue(e.target.value)} aria-invalid={!!error}>
          <option value="">Choose…</option>
          {field.options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </NativeSelect>
      ) : field.kind === "multi_enum" ? (
        <fieldset className="flex flex-wrap gap-2" id={id}>
          <legend className="sr-only">{field.label}</legend>
          {field.options.map((o) => {
            const selected = (value as string[]).includes(o.value);
            return (
              <label key={o.value} className={cn("flex cursor-pointer items-center gap-2 rounded-full border px-3 py-1 text-sm", selected ? "border-primary bg-primary text-primary-foreground" : "border-input bg-card")}>
                <input
                  type="checkbox"
                  className="sr-only"
                  checked={selected}
                  onChange={() => setValue((prev) => ((prev as string[]).includes(o.value) ? (prev as string[]).filter((v) => v !== o.value) : [...(prev as string[]), o.value]))}
                />
                {o.label}
              </label>
            );
          })}
        </fieldset>
      ) : (
        <Input
          id={id}
          inputMode={field.kind === "money" || field.kind === "number" || field.kind === "int" ? "decimal" : undefined}
          value={value as string}
          onChange={(e) => setValue(e.target.value)}
          placeholder={field.kind === "list" ? "Separate items with commas" : undefined}
          aria-invalid={!!error}
          aria-describedby={`${id}-error`}
          autoFocus
        />
      )}
      <FieldError id={`${id}-error`} message={error} />
      <div className="flex flex-wrap gap-2">
        <Button size="sm" onClick={submit} disabled={save.isPending}>
          {save.isPending ? <LoaderCircle className="animate-spin" /> : null} Save
        </Button>
        <Button size="sm" variant="outline" onClick={() => save.mutate({ unknown: [field.key] })} disabled={save.isPending}>
          <CircleHelp /> Mark unknown
        </Button>
        <Button size="sm" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

export default function Profile() {
  const { business } = useBusinessContext();
  const schema = useProfileSchema();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const resumeRunId = searchParams.get("resumeRun")?.trim() || null;
  const resumeAgent = searchParams.get("agent")?.trim() || null;
  const resumeField = searchParams.get("field")?.trim() || null;
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<string | null>(null);
  const versions = useQuery({ queryKey: keys.versions(business.id), queryFn: () => api<ProfileVersion[]>(`/businesses/${business.id}/profile/versions/`) });
  const assumptions = useQuery({ queryKey: keys.assumptions(business.id), queryFn: () => api<Assumption[]>(`/businesses/${business.id}/assumptions/`) });
  const runs = useQuery({ queryKey: keys.runs(business.id), queryFn: () => api<AnalysisRun[]>(`/businesses/${business.id}/analysis-runs/`) });
  const latestReport = useLatestReport(business.id);
  const latestViability = useQuery({
    queryKey: keys.viabilityLatest(business.id),
    queryFn: () => api<ViabilityAssessment>(`/businesses/${business.id}/viability/latest/`),
    retry: false,
  });
  const removeAssumption = useMutation({
    mutationFn: (id: string) => api(`/assumptions/${id}/`, { method: "DELETE" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: keys.assumptions(business.id) });
      toast.success("Financial input removed");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const rerun = useMutation({
    mutationFn: () =>
      api<AnalysisRun>(`/businesses/${business.id}/analysis-runs/`, {
        method: "POST",
        body: { goals: ["market", "competitors", "financials", "requirements", "roadmap"] },
        headers: { "Idempotency-Key": newIdempotencyKey() },
      }),
    onSuccess: (run) => {
      queryClient.invalidateQueries({ queryKey: keys.runs(business.id) });
      navigate(`/app/b/${business.id}/analysis/${run.id}`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const confirm = useMutation({
    mutationFn: () => api<ProfileVersion>(`/businesses/${business.id}/profile/confirm/`, { method: "POST" }),
    onSuccess: (version) => {
      toast.success(`Profile version ${version.revision} confirmed`);
      queryClient.invalidateQueries({ queryKey: ["business", business.id] });
      queryClient.invalidateQueries({ queryKey: keys.businesses });
      navigate(`/app/b/${business.id}/analysis`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const saveAndResume = useMutation({
    mutationFn: async () => {
      if (state.has_unconfirmed_changes || !state.latest_version) {
        await api<ProfileVersion>(`/businesses/${business.id}/profile/confirm/`, { method: "POST" });
      }
      if (resumeRunId && resumeAgent) {
        await api(`/analysis-runs/${resumeRunId}/retry/`, { method: "POST", body: { modules: [resumeAgent] } });
      }
    },
    onSuccess: () => {
      toast.success("Profile saved. Resuming analysis.");
      queryClient.invalidateQueries({ queryKey: ["business", business.id] });
      queryClient.invalidateQueries({ queryKey: keys.runs(business.id) });
      if (resumeRunId) {
        navigate(`/app/b/${business.id}/analysis/${resumeRunId}`);
      } else {
        navigate(`/app/b/${business.id}/analysis`);
      }
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (schema.isLoading) return <LoadingBlock label="Loading profile" />;
  if (schema.error || !schema.data) return <ErrorState error={schema.error} onRetry={() => schema.refetch()} />;
  const facts = business.profile.facts;
  const state = business.profile.state;
  const activityKnown = facts["activity.primary"]?.status === "known";
  const groups = [...schema.data.groups, { key: "performance", label: "Performance (existing businesses)" }];
  const latestRun = runs.data?.[0];
  const pendingQuestions = latestRun?.summary?.questions ?? [];
  const report = latestReport.data;
  const requirementsList: any[] = report?.sections?.requirements?.requirements ?? [];
  const marketFindings: any[] = report?.sections?.market?.findings ?? [];
  const competitorsList: any[] = report?.sections?.competitors?.competitors ?? [];
  const financeProducts: any[] = report?.sections?.financials?.products ?? [];
  const roadmapTasks: any[] = report?.sections?.roadmap?.tasks ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Review before analysis"
        title="Business profile"
        description="Check each fact. Corrections override what GuidAI extracted. Unknown facts stay unknown — they are never guessed."
        actions={
          <>
            <Button asChild variant="outline">
              <Link to={`/app/b/${business.id}/onboarding`}>Back to briefing</Link>
            </Button>
            <Button variant="accent" onClick={() => confirm.mutate()} disabled={confirm.isPending || !activityKnown || (!state.has_unconfirmed_changes && !!state.latest_version)}>
              {confirm.isPending ? <LoaderCircle className="animate-spin" /> : <BadgeCheck />}
              {state.latest_version ? (state.has_unconfirmed_changes ? `Confirm as version ${state.latest_version.revision + 1}` : `Version ${state.latest_version.revision} confirmed`) : "Confirm profile"}
            </Button>
          </>
        }
      />
      {resumeRunId ? (
        <Callout tone="info" title="Fix and Resume Analysis" icon={RefreshCw}>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm">
              {resumeField
                ? `Update "${resumeField}" below, then click Save & Resume Analysis to continue your run.`
                : "Update the missing details below, then click Save & Resume Analysis to continue your run."}
            </p>
            <Button
              size="sm"
              className="shrink-0 bg-[#155EEF] text-white hover:bg-[#124BCC]"
              onClick={() => saveAndResume.mutate()}
              disabled={saveAndResume.isPending || !activityKnown}
            >
              {saveAndResume.isPending ? <LoaderCircle className="size-4 animate-spin" /> : <RefreshCw className="size-4" />}
              Save &amp; Resume Analysis
            </Button>
          </div>
        </Callout>
      ) : null}
      {latestViability.data ? (
        <Card className="rounded-[16px] border-[#E4E9F2] bg-white p-5 sm:p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-[20px] font-semibold text-[#0B1B45]">Business Health &amp; Viability</h2>
              {latestViability.data.is_outdated ? (
                <p className="mt-0.5 text-xs font-medium text-[#D97706]">
                  Business details have changed since your last analysis.
                </p>
              ) : null}
            </div>
            <div className="flex flex-wrap gap-2">
              {latestViability.data.report_id ? (
                <Button asChild size="sm" variant="outline">
                  <Link to={`/app/b/${business.id}/reports/${latestViability.data.report_id}`}>
                    <FileText className="size-3.5" aria-hidden="true" /> View Full Report
                  </Link>
                </Button>
              ) : null}
              <Button asChild size="sm" className="bg-[#155EEF] text-white hover:bg-[#124BCC]">
                <Link to={`/app/b/${business.id}/analysis`}>
                  <RefreshCw className="size-3.5" aria-hidden="true" /> {latestViability.data.is_outdated ? "Re-analyse" : "Run New Analysis"}
                </Link>
              </Button>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-[260px_1fr] lg:items-center">
            <ViabilityScoreGauge
              score={latestViability.data.overall_score}
              classification={latestViability.data.classification}
              confidence={latestViability.data.evidence_confidence}
              analyzedAt={latestViability.data.created_at}
              timezone={business.timezone}
              compact
            />
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <p className="text-xs font-semibold tracking-wider text-[#667085] uppercase">Top Risks</p>
                <ul className="mt-2 space-y-1.5 text-sm text-[#475467]">
                  {(latestViability.data.weaknesses.length ? latestViability.data.weaknesses : ["No major risks recorded."]).slice(0, 3).map((w, i) => (
                    <li key={i}>• {w}</li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="text-xs font-semibold tracking-wider text-[#667085] uppercase">Recommended Improvements</p>
                <ul className="mt-2 space-y-1.5 text-sm text-[#475467]">
                  {(latestViability.data.recommended_improvements.length
                    ? latestViability.data.recommended_improvements.map((x) => x.action)
                    : ["No immediate improvements pending."]
                  )
                    .slice(0, 3)
                    .map((a, i) => (
                      <li key={i}>• {a}</li>
                    ))}
                </ul>
              </div>
            </div>
          </div>
        </Card>
      ) : null}

      {!activityKnown ? <Callout tone="warning" title="Activity is required">Add what the business does. Missing activity blocks analysis.</Callout> : null}
      {state.latest_version && state.has_unconfirmed_changes ? (
        <Callout tone="info" title="Unconfirmed changes" icon={History}>
          {state.pending_changes.length} change(s) since version {state.latest_version.revision}. Earlier reports keep the version they used; confirm to analyse with the new facts.
        </Callout>
      ) : null}
      {state.latest_version && !state.has_unconfirmed_changes ? (
        <Callout tone="info" title={`Confirmed — version ${state.latest_version.revision}`} icon={ShieldCheck}>
          <span>
            Confirmed {dateTime(state.latest_version.confirmed_at, business.timezone)}.{" "}
            <Link className="font-semibold text-primary hover:underline" to={`/app/b/${business.id}/analysis`}>
              Run analysis <ArrowRight className="inline size-3.5" />
            </Link>
          </span>
        </Callout>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_300px]">
        <div className="space-y-4">
          {pendingQuestions.length > 0 ? (
            <MissingInputsCard
              businessId={business.id}
              currency={business.currency}
              questions={pendingQuestions}
              assumptions={assumptions.data ?? []}
              title="Information needed for analysis"
              description="GuidAI needs these inputs from your latest analysis run. Save them here and they will be stored in your business profile for future analysis and chat."
              footer={
                state.latest_version ? (
                  <Button size="sm" variant="accent" onClick={() => rerun.mutate()} disabled={rerun.isPending || state.has_unconfirmed_changes}>
                    {rerun.isPending ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}
                    Re-run analysis with updated inputs
                  </Button>
                ) : null
              }
            />
          ) : null}
          {groups.map((group) => {
            const groupFields = schema.data.fields.filter((f) => f.group === group.key);
            return (
              <Card key={group.key}>
                <CardHeader>
                  <CardTitle>{group.label}</CardTitle>
                </CardHeader>
                <CardContent>
                  <ul className="divide-y divide-border">
                    {groupFields.map((field) => {
                      const fact = facts[field.key];
                      const known = fact?.status === "known" && fact.value !== null && fact.value !== "";
                      const source = fact ? SOURCE[fact.source] ?? { label: fact.source, tone: "neutral" as const } : null;
                      return (
                        <li key={field.key} className="py-3" data-field={field.key}>
                          <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                            <div className="min-w-0">
                              <p className="text-xs font-medium text-muted-foreground">
                                {field.label}
                                {field.core ? <span className="sr-only"> (core)</span> : null}
                              </p>
                              {known ? (
                                <p className="mt-0.5 break-words font-medium">{factDisplay(field.key, fact.value, facts, schema.data.fields)}</p>
                              ) : fact?.status === "unknown" ? (
                                <Badge tone="neutral" className="mt-1">
                                  Unknown
                                </Badge>
                              ) : (
                                <p className="mt-0.5 text-sm text-muted-foreground">Not provided</p>
                              )}
                              {fact?.quote && known ? <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">From: “{fact.quote}”</p> : null}
                            </div>
                            <div className="flex shrink-0 items-center gap-2">
                              {source && known ? <Badge tone={source.tone}>{source.label}</Badge> : null}
                              {fact?.confidence === "medium" && fact.source === "conversation" && known ? <Badge tone="warning">Please check</Badge> : null}
                              <Button size="sm" variant="ghost" onClick={() => setEditing(editing === field.key ? null : field.key)} aria-label={`Edit ${field.label}`}>
                                <Pencil /> Edit
                              </Button>
                            </div>
                          </div>
                          {editing === field.key ? <FieldEditor field={field} fact={fact} onDone={() => setEditing(null)} /> : null}
                        </li>
                      );
                    })}
                  </ul>
                </CardContent>
              </Card>
            );
          })}
          <Card>
            <CardHeader className="flex flex-row items-start justify-between gap-3">
              <div>
                <CardTitle>Financial inputs (used by GuidAI)</CardTitle>
                <p className="mt-1 text-xs text-muted-foreground">Selling prices, costs, expected volume, fixed costs and startup costs used in feasibility analysis and chat.</p>
              </div>
              <Button asChild size="sm" variant="outline">
                <Link to={`/app/b/${business.id}/financials`}>Manage in Financials</Link>
              </Button>
            </CardHeader>
            <CardContent>
              {assumptions.data?.length ? (
                <ul className="divide-y divide-border">
                  {assumptions.data.map((a) => (
                    <li key={a.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between">
                      <div className="min-w-0">
                        <p className="text-xs font-medium text-muted-foreground">
                          {ASSUMPTION_CATEGORIES.find((c) => c.value === a.category)?.label ?? a.category}
                          {a.product ? ` · ${a.product}` : ""}
                        </p>
                        <p className="font-medium">{a.label}</p>
                      </div>
                      <div className="flex shrink-0 items-center gap-3">
                        <span className="text-sm font-semibold">
                          {a.category === "wastage"
                            ? `${Number(a.amount)}%`
                            : a.category === "volume"
                              ? Number(a.amount).toLocaleString("en-IN")
                              : money(a.amount, business.currency, { decimals: 2 })}{" "}
                          <span className="text-xs font-normal text-muted-foreground">{a.unit}</span>
                        </span>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => removeAssumption.mutate(a.id)}
                          disabled={removeAssumption.isPending}
                          aria-label={`Remove ${a.label}`}
                        >
                          <Trash2 className="size-4" />
                        </Button>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">No financial inputs saved yet. Answer the questions above or add them in Financials.</p>
              )}
            </CardContent>
          </Card>
          {report ? (
            <Card>
              <CardHeader className="flex flex-row items-start justify-between gap-3">
                <div>
                  <CardTitle className="flex flex-wrap items-center gap-2">
                    <FileText className="size-4" aria-hidden="true" />
                    Saved requirements &amp; analysis results
                    <Badge tone="neutral">Report v{report.version}</Badge>
                    <StatusBadge status={report.status} />
                  </CardTitle>
                  <p className="mt-1 text-xs text-muted-foreground">Latest saved outputs that GuidAI uses for follow-up questions and roadmap planning.</p>
                </div>
                <div className="flex shrink-0 flex-wrap gap-2">
                  <Button asChild size="sm" variant="outline">
                    <Link to={`/app/b/${business.id}/reports/${report.id}`}>Open report</Link>
                  </Button>
                  {state.latest_version ? (
                    <Button size="sm" variant="outline" onClick={() => rerun.mutate()} disabled={rerun.isPending || state.has_unconfirmed_changes}>
                      {rerun.isPending ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}
                      Re-run
                    </Button>
                  ) : null}
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <Link to={`/app/b/${business.id}/market`} className="rounded-lg border border-border p-3 transition hover:border-primary/40">
                    <p className="text-xs text-muted-foreground">Market findings</p>
                    <p className="mt-1 text-lg font-semibold text-navy">{marketFindings.length}</p>
                  </Link>
                  <Link to={`/app/b/${business.id}/competitors`} className="rounded-lg border border-border p-3 transition hover:border-primary/40">
                    <p className="text-xs text-muted-foreground">Competitors</p>
                    <p className="mt-1 text-lg font-semibold text-navy">{competitorsList.length}</p>
                  </Link>
                  <Link to={`/app/b/${business.id}/financials`} className="rounded-lg border border-border p-3 transition hover:border-primary/40">
                    <p className="text-xs text-muted-foreground">Financial products</p>
                    <p className="mt-1 text-lg font-semibold text-navy">{financeProducts.length}</p>
                  </Link>
                  <Link to={`/app/b/${business.id}/roadmap`} className="rounded-lg border border-border p-3 transition hover:border-primary/40">
                    <p className="text-xs text-muted-foreground">Roadmap tasks</p>
                    <p className="mt-1 text-lg font-semibold text-navy">{roadmapTasks.length}</p>
                  </Link>
                </div>
                {requirementsList.length ? (
                  <div>
                    <div className="mb-2 flex items-center justify-between gap-2">
                      <p className="text-sm font-semibold text-navy">Requirements checklist</p>
                      <Link to={`/app/b/${business.id}/requirements`} className="text-xs font-medium text-primary hover:underline">
                        View full requirements <ArrowRight className="inline size-3" />
                      </Link>
                    </div>
                    <ul className="divide-y divide-border rounded-lg border border-border">
                      {requirementsList.map((req: any) => {
                        const badge = APPLICABILITY[req.status] ?? { label: req.status_label ?? req.status, tone: "neutral" as const };
                        return (
                          <li key={req.id ?? req.key} className="flex flex-col gap-1.5 px-3 py-2.5 sm:flex-row sm:items-center sm:justify-between">
                            <div className="min-w-0">
                              <p className="text-sm font-medium">{req.name}</p>
                              <p className="text-xs text-muted-foreground">{req.jurisdiction}</p>
                            </div>
                            <div className="flex shrink-0 flex-wrap items-center gap-2">
                              <Badge tone={badge.tone}>{badge.label}</Badge>
                              {req.official_url ? (
                                <a href={req.official_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs text-primary hover:underline">
                                  Source <ExternalLink className="size-3" aria-hidden="true" />
                                </a>
                              ) : null}
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ) : null}
        </div>
        <aside className="space-y-4">
          <Card className="p-4">
            <p className="text-sm font-semibold text-navy">Classification</p>
            <p className="mt-1 text-xs text-muted-foreground">Kept as separate fields: activity, business model, revenue model and sales channel.</p>
            <dl className="mt-3 space-y-2 text-sm">
              {["activity.primary", "business_models", "revenue_models", "sales_channels"].map((key) => (
                <div key={key}>
                  <dt className="text-xs text-muted-foreground">{schema.data.fields.find((f) => f.key === key)?.label}</dt>
                  <dd className="font-medium">{facts[key]?.status === "known" ? factDisplay(key, facts[key].value, facts, schema.data.fields) : "Unknown"}</dd>
                </div>
              ))}
            </dl>
          </Card>
          <Card className="p-4">
            <p className="flex items-center gap-2 text-sm font-semibold text-navy">
              <History className="size-4" aria-hidden="true" /> Confirmed versions
            </p>
            {versions.data?.length ? (
              <ul className="mt-3 space-y-2 text-sm">
                {versions.data.map((v) => (
                  <li key={v.id} className="rounded-lg border border-border p-2">
                    <p className="font-medium">Version {v.revision}</p>
                    <p className="text-xs text-muted-foreground">
                      {dateTime(v.confirmed_at, business.timezone)} · {Math.round(v.completeness * 100)}% complete
                    </p>
                    {v.change_summary.length && v.revision > 1 ? <p className="mt-1 text-xs text-muted-foreground">Changed: {v.change_summary.map((c) => c.label).join(", ")}</p> : null}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-sm text-muted-foreground">No confirmed version yet.</p>
            )}
          </Card>
        </aside>
      </div>
    </div>
  );
}
