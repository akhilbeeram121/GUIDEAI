import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, CircleAlert, CircleCheck, FileText, History, LoaderCircle, Plus, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";

import { ANALYSIS_OPTIONS, AnalysisSelection } from "@/components/analysis/AnalysisSelection";
import { AnalysisQuestion } from "@/components/analysis/AnalysisQuestion";
import { AnalysisActions } from "@/components/analysis/AnalysisActions";
import { ProfileConfirmationBanner } from "@/components/analysis/ProfileConfirmationBanner";
import { DemoBadge } from "@/components/common/Evidence";
import { EmptyState, ErrorState, LoadingBlock } from "@/components/common/States";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { keys } from "@/hooks/queries";
import { api, errorMessage, newIdempotencyKey } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { GOALS, MODULE_LABELS } from "@/lib/labels";
import type { AnalysisRun } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";

const ALL_GOAL_KEYS = ANALYSIS_OPTIONS.map((o) => o.key);
const ACTIVE_STATUSES = new Set(["queued", "running"]);

interface AnalysisDraft {
  goals: string[];
  question: string;
}

function readDraft(businessId: string): AnalysisDraft {
  try {
    const raw = window.localStorage.getItem(`guidai.analysis.draft.${businessId}`);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<AnalysisDraft>;
      if (Array.isArray(parsed.goals)) {
        return {
          goals: parsed.goals.filter((g) => ALL_GOAL_KEYS.includes(g)),
          question: typeof parsed.question === "string" ? parsed.question : "",
        };
      }
    }
  } catch {
    /* ignore storage errors */
  }
  return { goals: ALL_GOAL_KEYS, question: "" };
}

export default function Analysis() {
  const { business } = useBusinessContext();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const initialDraft = readDraft(business.id);
  const [goals, setGoals] = useState<string[]>(initialDraft.goals);
  const [question, setQuestion] = useState(initialDraft.question);
  const [showNewForm, setShowNewForm] = useState(false);
  const [requestKey] = useState(newIdempotencyKey);

  useEffect(() => {
    try {
      window.localStorage.setItem(`guidai.analysis.draft.${business.id}`, JSON.stringify({ goals, question }));
    } catch {
      /* ignore storage errors */
    }
  }, [business.id, goals, question]);

  const runs = useQuery({
    queryKey: keys.runs(business.id),
    queryFn: () => api<AnalysisRun[]>(`/businesses/${business.id}/analysis-runs/`),
    refetchInterval: (query) => {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") return false;
      const hasActive = query.state.data?.some((r) => ACTIVE_STATUSES.has(r.status));
      if (!hasActive) return false;
      return Math.min(3000 * 2 ** Math.min(query.state.fetchFailureCount, 3), 30_000);
    },
  });

  useEffect(() => {
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible" && runs.data?.some((r) => ACTIVE_STATUSES.has(r.status))) {
        void runs.refetch();
      }
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => document.removeEventListener("visibilitychange", onVisibilityChange);
  }, [runs]);

  const confirmed = business.profile.state.latest_version;

  const start = useMutation({
    mutationFn: () =>
      api<AnalysisRun>(`/businesses/${business.id}/analysis-runs/`, {
        method: "POST",
        body: { goals, question, profile_version_id: confirmed?.id },
        headers: { "Idempotency-Key": `${requestKey}-${goals.join(",")}-${question.length}` },
      }),
    onSuccess: (run) => {
      try {
        window.localStorage.removeItem(`guidai.analysis.draft.${business.id}`);
      } catch {
        /* ignore storage errors */
      }
      queryClient.invalidateQueries({ queryKey: keys.runs(business.id) });
      navigate(`/app/b/${business.id}/analysis/${run.id}`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const handleToggleGoal = (key: string) => {
    setGoals((prev) => (prev.includes(key) ? prev.filter((g) => g !== key) : [...prev, key]));
  };

  const latestRun = runs.data?.[0];
  const hasLatestRun = Boolean(latestRun);
  const latestIsActive = Boolean(latestRun && ACTIVE_STATUSES.has(latestRun.status));
  const showRestoredPanel = hasLatestRun && (!showNewForm || latestIsActive);

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-[30px] leading-tight font-bold tracking-tight text-[#0B1B45]">Run analysis</h1>
          <p className="mt-1.5 text-[15px] text-[#667085]">Choose what to include in your business report.</p>
        </div>
        {showRestoredPanel && !latestIsActive ? (
          <Button
            type="button"
            onClick={() => setShowNewForm(true)}
            className="h-10 rounded-[10px] bg-[#155EEF] px-4 text-sm font-semibold text-white hover:bg-[#124BCC]"
          >
            <Plus className="size-4" aria-hidden="true" /> Run new analysis
          </Button>
        ) : null}
      </header>

      <ProfileConfirmationBanner
        businessId={business.id}
        confirmedRevision={confirmed?.revision}
        hasUnconfirmedChanges={business.profile.state.has_unconfirmed_changes}
      />

      {showRestoredPanel && latestRun ? (
        <Card className="rounded-[14px] border-[#E2E8F0] bg-white p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={latestRun.status} />
                {latestRun.is_demo ? <DemoBadge /> : null}
                {latestRun.is_outdated ? <Badge tone="warning">Outdated (profile updated)</Badge> : null}
                <span className="text-xs text-[#667085]">
                  {dateTime(latestRun.finished_at ?? latestRun.created_at, business.timezone)}
                </span>
              </div>
              <h2 className="text-[18px] font-semibold text-[#0B1B45]">
                {latestIsActive
                  ? "Analysis is running in the background"
                  : latestRun.status === "completed"
                    ? "Latest business analysis is complete"
                    : "Latest analysis finished with gaps"}
              </h2>
              <p className="text-sm text-[#475467]">
                {latestIsActive
                  ? `${latestRun.modules.filter((m) => m.status === "completed").length} of ${latestRun.modules.length} modules completed. Safe to refresh or switch pages.`
                  : latestRun.summary?.message ||
                    `${latestRun.modules.filter((m) => m.status === "completed").length} of ${latestRun.modules.length} modules completed.`}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              {latestRun.report_id && !latestIsActive ? (
                <Button asChild className="h-10 rounded-[10px] bg-[#155EEF] px-4 text-sm font-semibold text-white hover:bg-[#124BCC]">
                  <Link to={`/app/b/${business.id}/reports/${latestRun.report_id}`}>
                    <FileText className="size-4" aria-hidden="true" /> View report
                  </Link>
                </Button>
              ) : null}
              <Button asChild variant={latestIsActive ? "default" : "outline"} className="h-10 rounded-[10px] px-4 text-sm font-semibold">
                <Link to={`/app/b/${business.id}/analysis/${latestRun.id}`}>
                  {latestIsActive ? (
                    <>
                      <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> View live progress
                    </>
                  ) : latestRun.status === "completed" ? (
                    <>
                      View run details <ArrowRight className="size-4" aria-hidden="true" />
                    </>
                  ) : (
                    <>
                      <RefreshCw className="size-4" aria-hidden="true" /> Recover failed agents
                    </>
                  )}
                </Link>
              </Button>
            </div>
          </div>

          {!latestIsActive && latestRun.modules.some((m) => ["failed", "partial", "needs_input"].includes(m.status)) ? (
            <div className="mt-4 flex items-center gap-2 rounded-lg border border-[#F6C98A] bg-[#FFFAF0] px-3.5 py-2.5 text-xs text-[#7C2D12]">
              <CircleAlert className="size-4 shrink-0 text-[#D97706]" aria-hidden="true" />
              <span>
                {latestRun.modules.filter((m) => ["failed", "partial", "needs_input"].includes(m.status)).length} agent(s) need attention. Open run details to retry only failed agents or fix missing inputs.
              </span>
            </div>
          ) : null}
        </Card>
      ) : (
        <>
          <AnalysisSelection
            selectedGoals={goals}
            onToggleGoal={handleToggleGoal}
            onClearAll={() => setGoals([])}
            onSelectAll={() => setGoals(ALL_GOAL_KEYS)}
          />

          <AnalysisQuestion value={question} onChange={setQuestion} />

          <AnalysisActions
            isConfirmed={Boolean(confirmed)}
            selectedCount={goals.length}
            isPending={start.isPending}
            onRun={() => start.mutate()}
          />
        </>
      )}

      <section aria-labelledby="history" className="border-t border-[#E2E8F0] pt-6">
        <h2 id="history" className="mb-3 flex items-center gap-2 text-[18px] font-semibold text-[#0B1B45]">
          <History className="size-5 text-[#667085]" aria-hidden="true" /> Execution history
        </h2>
        {runs.isLoading ? (
          <LoadingBlock rows={2} />
        ) : runs.error ? (
          <ErrorState error={runs.error} onRetry={() => runs.refetch()} />
        ) : !runs.data?.length ? (
          <EmptyState
            icon={CircleCheck}
            title="No analysis has run yet"
            description="Your runs, their module statuses and retries will be listed here."
          />
        ) : (
          <ul className="space-y-3">
            {runs.data.map((run) => (
              <li key={run.id}>
                <Card className="flex flex-col gap-3 rounded-[12px] border-[#E2E8F0] p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={run.status} />
                      {run.is_demo ? <DemoBadge /> : null}
                      {run.is_outdated ? <Badge tone="warning">Outdated</Badge> : null}
                      <span className="text-sm font-medium text-[#0B1B45]">
                        {run.trigger === "revision"
                          ? "Roadmap revision"
                          : run.goals.map((g) => GOALS.find((x) => x.key === g)?.label ?? g).join(" · ")}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-[#667085]">
                      {dateTime(run.created_at, business.timezone)} · profile v{run.profile_revision} ·{" "}
                      {run.modules.map((m) => `${MODULE_LABELS[m.agent_key]}: ${m.status}`).join(", ")}
                    </p>
                  </div>
                  <Button asChild size="sm" variant="outline">
                    <Link to={`/app/b/${business.id}/analysis/${run.id}`}>
                      Details <ArrowRight />
                    </Link>
                  </Button>
                </Card>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
