import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, CircleCheck, FileText, LoaderCircle, RefreshCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { toast } from "sonner";

import { MissingInputsCard } from "@/components/common/MissingInputsCard";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Callout, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { DemoBadge } from "@/components/common/Evidence";
import { ViabilityDashboard } from "@/components/viability/ViabilityDashboard";
import type { ViabilityAssessment, ViabilityHistory } from "@/components/viability/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { keys } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { MODULE_LABELS } from "@/lib/labels";
import type { AnalysisRun, Assumption } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";

const ACTIVE = new Set(["queued", "running"]);
const SECTION_LINK: Record<string, string> = {
  market_research: "market",
  competitor_intelligence: "competitors",
  financial_feasibility: "financials",
  business_requirements: "requirements",
  strategy_roadmap: "roadmap",
};

export default function RunDetail() {
  const { business } = useBusinessContext();
  const { runId } = useParams();
  const queryClient = useQueryClient();
  const run = useQuery({
    queryKey: keys.run(runId!),
    queryFn: () => api<AnalysisRun>(`/analysis-runs/${runId}/`),
    refetchInterval: (query) => {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") return false;
      if (!query.state.data || !ACTIVE.has(query.state.data.status)) return false;
      return Math.min(3000 * 2 ** Math.min(query.state.fetchFailureCount, 3), 30_000);
    },
  });
  const assumptions = useQuery({
    queryKey: keys.assumptions(business.id),
    queryFn: () => api<Assumption[]>(`/businesses/${business.id}/assumptions/`),
  });
  const retry = useMutation({
    mutationFn: (modules: string[]) => api<AnalysisRun>(`/analysis-runs/${runId}/retry/`, { method: "POST", body: { modules } }),
    onSuccess: () => {
      toast.success("Retry started. Successful sections are kept.");
      run.refetch();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const finished = !!run.data && !ACTIVE.has(run.data.status);
  const status = run.data?.status;
  const wasActiveRef = useRef(false);
  const [transitionPhase, setTransitionPhase] = useState<"idle" | "celebrating" | "revealed">("idle");

  const viability = useQuery({
    queryKey: keys.analysisViability(runId!),
    queryFn: () => api<ViabilityAssessment>(`/analyses/${runId}/viability/`),
    enabled: finished,
  });
  const viabilityHistory = useQuery({
    queryKey: keys.viabilityHistory(business.id),
    queryFn: () => api<ViabilityHistory>(`/businesses/${business.id}/viability/history/`),
    enabled: finished,
  });
  const retryViability = useMutation({
    mutationFn: () => api<ViabilityAssessment>(`/analyses/${runId}/viability/retry/`, { method: "POST" }),
    onSuccess: () => {
      viability.refetch();
      queryClient.invalidateQueries({ queryKey: keys.viabilityLatest(business.id) });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  useEffect(() => {
    if (status && ACTIVE.has(status)) {
      wasActiveRef.current = true;
    } else if (status && !ACTIVE.has(status)) {
      queryClient.invalidateQueries({ queryKey: ["business", business.id] });
      queryClient.invalidateQueries({ queryKey: keys.viabilityLatest(business.id) });
      if (wasActiveRef.current && transitionPhase === "idle") {
        const reduced = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
        if (reduced) {
          setTransitionPhase("revealed");
        } else {
          setTransitionPhase("celebrating");
          const t = window.setTimeout(() => setTransitionPhase("revealed"), 750);
          return () => window.clearTimeout(t);
        }
      }
    }
  }, [status, business.id, queryClient, transitionPhase]);
  useEffect(() => {
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible" && status && ACTIVE.has(status)) {
        void run.refetch();
      }
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => document.removeEventListener("visibilitychange", onVisibilityChange);
  }, [status, run]);
  if (run.isLoading) return <LoadingBlock label="Loading analysis run" />;
  if (run.error || !run.data) return <ErrorState error={run.error} onRetry={() => run.refetch()} />;
  const data = run.data;
  const retryable = data.modules.filter((m) => ["failed", "partial", "needs_input"].includes(m.status) && m.agent_key !== "strategy_roadmap");

  return (
    <div className="space-y-6">
      <Button asChild variant="ghost" size="sm">
        <Link to={`/app/b/${business.id}/analysis`}>
          <ArrowLeft /> All runs
        </Link>
      </Button>
      <PageHeader
        eyebrow={`Run · profile v${data.profile_revision}`}
        title={data.trigger === "revision" ? "Roadmap revision" : "Analysis run"}
        description={<span>Started {dateTime(data.created_at, business.timezone)} · {data.external_calls_used} external call(s) used</span>}
        actions={
          <>
            <StatusBadge status={data.status} />
            {data.is_demo ? <DemoBadge /> : null}
            {data.report_id && finished ? (
              <Button asChild variant="accent">
                <Link to={`/app/b/${business.id}/reports/${data.report_id}`}>
                  <FileText /> Open report
                </Link>
              </Button>
            ) : null}
          </>
        }
      />
      <div aria-live="polite">
        {transitionPhase === "celebrating" ? (
          <div className="flex flex-col items-center justify-center rounded-[16px] border border-[#BBF7D0] bg-[#ECFDF5] py-10 text-center transition-opacity duration-300">
            <CircleCheck className="size-10 text-[#16A34A]" aria-hidden="true" />
            <p className="mt-3 text-lg font-semibold text-[#0B1B45]">Your business analysis is complete.</p>
          </div>
        ) : null}

        {finished && transitionPhase !== "celebrating" && viability.data ? (
          <div className="mb-6">
            <ViabilityDashboard
              businessId={business.id}
              businessName={business.name}
              timezone={business.timezone}
              assessment={viability.data}
              history={viabilityHistory.data}
              animateScore={transitionPhase === "revealed" || !wasActiveRef.current}
            />
          </div>
        ) : finished && transitionPhase !== "celebrating" && viability.isError ? (
          <Callout tone="warning" title="Viability score calculation could not be loaded">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="text-sm">Your report and agent outputs are saved. Retry calculating the score without rerunning AI agents.</span>
              <Button size="sm" variant="outline" onClick={() => retryViability.mutate()} disabled={retryViability.isPending}>
                <RefreshCw className="size-3.5" aria-hidden="true" /> Retry score calculation
              </Button>
            </div>
          </Callout>
        ) : null}

        {ACTIVE.has(data.status) ? (
          <Callout tone="info" title="Analysis in progress" icon={LoaderCircle}>
            Module states below update automatically every three seconds while this tab is active.
          </Callout>
        ) : data.summary?.message ? (
          <Callout tone={data.status === "completed" ? "info" : "warning"} title={data.status === "completed" ? "Analysis complete" : "Analysis finished with gaps"}>
            {data.summary.message}
          </Callout>
        ) : null}
      </div>

      {finished && data.summary?.questions?.length ? (
        <MissingInputsCard
          businessId={business.id}
          currency={business.currency}
          questions={data.summary.questions}
          assumptions={assumptions.data ?? []}
          footer={
            <>
              <Button asChild size="sm" variant="outline">
                <Link to={`/app/b/${business.id}/profile`}>Update profile</Link>
              </Button>
              <Button asChild size="sm" variant="outline">
                <Link to={`/app/b/${business.id}/financials`}>Add financial inputs</Link>
              </Button>
              {retryable.some((m) => m.agent_key === "financial_feasibility") ? (
                <Button size="sm" variant="accent" onClick={() => retry.mutate(["financial_feasibility"])} disabled={retry.isPending}>
                  <RefreshCw /> Retry Financial Feasibility
                </Button>
              ) : null}
            </>
          }
        />
      ) : null}

      <ol className="grid gap-3" aria-label="Module statuses">
        {data.modules.map((module) => (
          <li key={module.id} data-module={module.agent_key} data-status={module.status}>
            <Card className="p-4">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-semibold text-navy">{MODULE_LABELS[module.agent_key]}</p>
                    <StatusBadge status={module.status} />
                    {module.attempt > 1 ? <Badge tone="outline">Attempt {module.attempt}</Badge> : null}
                    {module.is_demo ? <DemoBadge /> : null}
                    {module.provider?.reused_from_execution ? <Badge tone="info">Reused recent result</Badge> : null}
                  </div>
                  {module.error && "message" in module.error && module.error.message ? <p className="mt-1 text-sm text-[#9b1c1c]">{module.error.message}</p> : null}
                  {module.warnings?.length ? (
                    <ul className="mt-1 list-inside list-disc text-xs text-muted-foreground">
                      {module.warnings.slice(0, 3).map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  ) : null}
                  <p className="mt-1 text-xs text-muted-foreground">
                    {module.finished_at ? `Finished ${dateTime(module.finished_at, business.timezone)}` : module.started_at ? "Running…" : "Waiting"}
                    {module.duration_ms !== null ? ` · ${(module.duration_ms / 1000).toFixed(1)}s` : ""} {module.prompt_version ? ` · ${module.prompt_version}` : ""}
                  </p>
                </div>
                <div className="flex shrink-0 flex-wrap gap-2">
                  {finished && (module.error_category === "MISSING_REQUIRED_INPUT" || (module.missing_inputs?.length ?? 0) > 0) ? (
                    <Button asChild size="sm" variant="default" className="bg-[#155EEF] text-white hover:bg-[#124BCC]">
                      <Link
                        to={`/app/b/${business.id}/profile?resumeRun=${data.id}&agent=${encodeURIComponent(module.agent_key)}&field=${encodeURIComponent(module.missing_inputs?.[0]?.field ?? "")}`}
                      >
                        Fix missing details
                      </Link>
                    </Button>
                  ) : null}
                  {finished && ["failed", "partial", "needs_input"].includes(module.status) && module.agent_key !== "business_understanding" ? (
                    <Button size="sm" variant="outline" onClick={() => retry.mutate([module.agent_key])} disabled={retry.isPending}>
                      <RefreshCw /> Retry
                    </Button>
                  ) : null}
                  {SECTION_LINK[module.agent_key] && ["completed", "partial"].includes(module.status) ? (
                    <Button asChild size="sm" variant="ghost">
                      <Link to={`/app/b/${business.id}/${SECTION_LINK[module.agent_key]}`}>
                        View <ArrowRight />
                      </Link>
                    </Button>
                  ) : null}
                </div>
              </div>
            </Card>
          </li>
        ))}
      </ol>
      {finished && retryable.length > 1 ? (
        <Button variant="outline" onClick={() => retry.mutate(retryable.map((m) => m.agent_key))} disabled={retry.isPending}>
          <RefreshCw /> Retry all failed or partial modules
        </Button>
      ) : null}
      {data.routing?.skipped?.length ? (
        <details className="rounded-xl border border-border bg-card p-4 text-sm">
          <summary className="cursor-pointer font-medium text-navy">Routing decision</summary>
          <p className="mt-2 text-muted-foreground">{data.routing.order}</p>
          <p className="mt-1">Selected: {data.routing.selected.map((s: { label: string }) => s.label).join(", ")}</p>
          <p className="mt-1 text-muted-foreground">Skipped (not needed): {data.routing.skipped.map((s: { label: string }) => s.label).join(", ")}</p>
        </details>
      ) : null}
    </div>
  );
}
