import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, CircleCheck, History, LoaderCircle, Sparkles } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";

import { StatusBadge } from "@/components/common/StatusBadge";
import { Callout, EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { DemoBadge } from "@/components/common/Evidence";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { keys } from "@/hooks/queries";
import { api, errorMessage, newIdempotencyKey } from "@/lib/api";
import { cn, dateTime } from "@/lib/format";
import { GOALS, MODULE_LABELS } from "@/lib/labels";
import type { AnalysisRun } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";

export default function Analysis() {
  const { business } = useBusinessContext();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [goals, setGoals] = useState<string[]>(GOALS.map((g) => g.key));
  const [question, setQuestion] = useState("");
  const [requestKey] = useState(newIdempotencyKey);
  const runs = useQuery({ queryKey: keys.runs(business.id), queryFn: () => api<AnalysisRun[]>(`/businesses/${business.id}/analysis-runs/`) });
  const confirmed = business.profile.state.latest_version;
  const start = useMutation({
    mutationFn: () =>
      api<AnalysisRun>(`/businesses/${business.id}/analysis-runs/`, {
        method: "POST",
        body: { goals, question, profile_version_id: confirmed?.id },
        headers: { "Idempotency-Key": `${requestKey}-${goals.join(",")}-${question.length}` },
      }),
    onSuccess: (run) => {
      queryClient.invalidateQueries({ queryKey: keys.runs(business.id) });
      navigate(`/app/b/${business.id}/analysis/${run.id}`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Orchestrated analysis" title="Run analysis" description="Choose what you need. The orchestrator runs only those specialists, in dependency order, and saves a versioned report." />
      {!confirmed ? (
        <Callout tone="warning" title="Confirm your profile first">
          Analysis needs a confirmed profile version.{" "}
          <Link to={`/app/b/${business.id}/profile`} className="font-semibold text-primary hover:underline">
            Review profile
          </Link>
        </Callout>
      ) : business.profile.state.has_unconfirmed_changes ? (
        <Callout tone="info" title="Unconfirmed profile changes">
          This run will use confirmed version {confirmed.revision}. Confirm your latest edits on the profile page to include them.
        </Callout>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>What should GuidAI analyse?</CardTitle>
          <CardDescription>Business Understanding always runs first to validate the profile. Research modules run in parallel; the roadmap runs last.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <fieldset>
            <legend className="sr-only">Analysis goals</legend>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {GOALS.map((goal) => {
                const checked = goals.includes(goal.key);
                return (
                  <label
                    key={goal.key}
                    className={cn(
                      "flex cursor-pointer gap-3 rounded-xl border p-4 transition focus-within:outline-2 focus-within:outline-ring",
                      checked ? "border-primary bg-[#f3f8ff]" : "border-border bg-card hover:border-primary/40",
                    )}
                  >
                    <input
                      type="checkbox"
                      className="mt-1 size-4 accent-[var(--primary)]"
                      checked={checked}
                      onChange={() => setGoals((prev) => (prev.includes(goal.key) ? prev.filter((g) => g !== goal.key) : [...prev, goal.key]))}
                    />
                    <span>
                      <span className="block font-semibold text-navy">{goal.label}</span>
                      <span className="block text-sm text-muted-foreground">{goal.description}</span>
                    </span>
                  </label>
                );
              })}
            </div>
          </fieldset>
          <div className="grid gap-1.5">
            <Label htmlFor="question">Specific question (optional)</Label>
            <Textarea id="question" maxLength={1000} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="For example: Is there demand for custom cakes near Benz Circle?" />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-muted-foreground">{goals.length ? `${goals.length + 1} module(s) will run including Business Understanding.` : "Select at least one goal."}</p>
            <Button variant="accent" size="lg" onClick={() => start.mutate()} disabled={!confirmed || !goals.length || start.isPending}>
              {start.isPending ? <LoaderCircle className="animate-spin" /> : <Sparkles />} Start analysis
            </Button>
          </div>
        </CardContent>
      </Card>

      <section aria-labelledby="history">
        <h2 id="history" className="mb-3 flex items-center gap-2 text-lg font-semibold">
          <History className="size-5" aria-hidden="true" /> Execution history
        </h2>
        {runs.isLoading ? (
          <LoadingBlock rows={2} />
        ) : runs.error ? (
          <ErrorState error={runs.error} onRetry={() => runs.refetch()} />
        ) : !runs.data?.length ? (
          <EmptyState icon={CircleCheck} title="No analysis has run yet" description="Your runs, their module statuses and retries will be listed here." />
        ) : (
          <ul className="space-y-3">
            {runs.data.map((run) => (
              <li key={run.id}>
                <Card className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={run.status} />
                      {run.is_demo ? <DemoBadge /> : null}
                      <span className="text-sm font-medium">{run.trigger === "revision" ? "Roadmap revision" : run.goals.map((g) => GOALS.find((x) => x.key === g)?.label ?? g).join(" · ")}</span>
                    </div>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {dateTime(run.created_at, business.timezone)} · profile v{run.profile_revision} · {run.modules.map((m) => `${MODULE_LABELS[m.agent_key]}: ${m.status}`).join(", ")}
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
