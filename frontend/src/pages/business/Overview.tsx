import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Calculator, CircleAlert, Landmark, ListChecks, MessageSquare, Sparkles, TriangleAlert } from "lucide-react";
import { Link } from "react-router";

import { ReportStatusBadge, StatusBadge } from "@/components/common/StatusBadge";
import { Callout, EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { DemoBadge } from "@/components/common/Evidence";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/misc";
import { keys } from "@/hooks/queries";
import { api } from "@/lib/api";
import { dateTime, money } from "@/lib/format";
import { FINDING_LABELS, PRIORITY_LABELS } from "@/lib/labels";
import { useBusinessContext } from "./BusinessLayout";

interface OverviewData {
  profile_version: { id: string; revision: number; data: any } | null;
  latest_report: { id: string; version: number; status: string; created_at: string; is_demo: boolean; stale: boolean } | null;
  latest_run: { id: string; status: string; created_at: string; goals: string[] } | null;
  insights: { type: string; text: string; label?: string }[];
  risks: { type: string; text: string; url?: string }[];
  next_actions: { id: string; title: string; priority: string; status: string; due_start_day: number | null; due_end_day: number | null }[];
  tasks: { total: number; completed: number; blocked: number; in_progress: number };
  roadmap: { version: number; day: number; start_date: string } | null;
}

const STAGE: Record<string, string> = { idea: "Idea", pre_launch: "Pre-launch", new: "New", existing: "Existing", expanding: "Expanding" };

export default function Overview() {
  const { business } = useBusinessContext();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: keys.overview(business.id), queryFn: () => api<OverviewData>(`/businesses/${business.id}/overview/`) });
  const base = `/app/b/${business.id}`;
  if (isLoading) return <LoadingBlock label="Loading overview" />;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;
  const profile = data.profile_version?.data;
  const activity = profile?.classification?.activity;
  const location = profile?.location;
  const taskProgress = data.tasks.total ? Math.round((data.tasks.completed / data.tasks.total) * 100) : 0;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={business.short_id}
        title={business.name}
        description={
          profile ? (
            <span>
              {activity?.detail ?? activity?.primary ?? "Business"} · {[location?.city, location?.state].filter(Boolean).join(", ") || "location not confirmed"} · {STAGE[profile.stage] ?? "stage unknown"} · profile v{data.profile_version?.revision}
            </span>
          ) : (
            "Finish the briefing and confirm your profile to unlock analysis."
          )
        }
        actions={
          <>
            <Button asChild variant="outline">
              <Link to={`${base}/chat`}>
                <MessageSquare /> Ask GuidAI
              </Link>
            </Button>
            <Button asChild variant="accent">
              <Link to={`${base}/analysis`}>
                <Sparkles /> Run analysis
              </Link>
            </Button>
          </>
        }
      />

      {business.onboarding_status !== "confirmed" ? (
        <Callout tone="warning" title="Your profile is not confirmed yet">
          <p>Analysis uses a confirmed profile version so that results stay traceable.</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button asChild size="sm">
              <Link to={`${base}/onboarding`}>Continue briefing</Link>
            </Button>
            <Button asChild size="sm" variant="outline">
              <Link to={`${base}/profile`}>Review profile</Link>
            </Button>
          </div>
        </Callout>
      ) : null}
      {data.latest_report?.stale ? (
        <Callout tone="warning" title="Profile changed since the last report">
          The saved analysis may be out of date. Earlier reports are kept; run a new analysis to update it.
        </Callout>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Card className="p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Latest report</p>
          {data.latest_report ? (
            <div className="mt-2 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-2xl font-bold text-navy">v{data.latest_report.version}</span>
                <ReportStatusBadge status={data.latest_report.status} />
                {data.latest_report.is_demo ? <DemoBadge /> : null}
              </div>
              <p className="text-xs text-muted-foreground">{dateTime(data.latest_report.created_at, business.timezone)}</p>
              <Button asChild size="sm" variant="link">
                <Link to={`${base}/reports/${data.latest_report.id}`}>
                  Open report <ArrowRight />
                </Link>
              </Button>
            </div>
          ) : (
            <p className="mt-2 text-sm text-muted-foreground">No analysis yet.</p>
          )}
        </Card>
        <Card className="p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Plan progress</p>
          <p className="mt-2 text-2xl font-bold text-navy">{data.roadmap ? `Day ${data.roadmap.day}` : "—"}</p>
          <p className="text-xs text-muted-foreground">{data.roadmap ? `Roadmap v${data.roadmap.version}` : "No plan yet"}</p>
          <Progress className="mt-3" value={taskProgress} label="Task completion" />
          <p className="mt-1 text-xs text-muted-foreground">
            {data.tasks.completed}/{data.tasks.total} tasks done · {data.tasks.blocked} blocked
          </p>
        </Card>
        <Card className="p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Budget</p>
          <p className="mt-2 text-2xl font-bold text-navy">{profile?.budget?.amount ? money(profile.budget.amount, profile.budget.currency ?? business.currency) : "Unknown"}</p>
          <p className="text-xs text-muted-foreground">From your confirmed profile</p>
          <Button asChild size="sm" variant="link" className="mt-1">
            <Link to={`${base}/financials`}>
              <Calculator /> Financials
            </Link>
          </Button>
        </Card>
        <Card className="p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Last analysis</p>
          {data.latest_run ? (
            <div className="mt-2 space-y-1">
              <StatusBadge status={data.latest_run.status} />
              <p className="text-xs text-muted-foreground">{dateTime(data.latest_run.created_at, business.timezone)}</p>
              <Button asChild size="sm" variant="link">
                <Link to={`${base}/analysis/${data.latest_run.id}`}>View run</Link>
              </Button>
            </div>
          ) : (
            <p className="mt-2 text-sm text-muted-foreground">Nothing has run yet.</p>
          )}
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ListChecks className="size-5" aria-hidden="true" /> Next actions
            </CardTitle>
          </CardHeader>
          <CardContent>
            {data.next_actions.length ? (
              <ul className="space-y-2">
                {data.next_actions.map((task) => (
                  <li key={task.id} className="flex items-start justify-between gap-3 rounded-lg border border-border p-3">
                    <div className="min-w-0">
                      <p className="font-medium">{task.title}</p>
                      <p className="text-xs text-muted-foreground">{task.due_start_day ? `Days ${task.due_start_day}–${task.due_end_day}` : "No window"}</p>
                    </div>
                    <Badge tone={task.priority === "critical" ? "danger" : task.priority === "high" ? "warning" : "neutral"}>{PRIORITY_LABELS[task.priority]}</Badge>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="No tasks yet" description="Run an analysis that includes the roadmap to get prioritised, grounded tasks." className="py-6" />
            )}
            <Button asChild variant="link" className="mt-2">
              <Link to={`${base}/tasks`}>
                All tasks <ArrowRight />
              </Link>
            </Button>
          </CardContent>
        </Card>
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Sparkles className="size-5" aria-hidden="true" /> Latest insights
              </CardTitle>
            </CardHeader>
            <CardContent>
              {data.insights.length ? (
                <ul className="space-y-2 text-sm">
                  {data.insights.map((insight, i) => (
                    <li key={i} className="rounded-lg bg-[#f6f4ef] p-3">
                      {insight.label ? <Badge tone="outline" className="mb-1">{FINDING_LABELS[insight.label] ?? insight.label}</Badge> : null}
                      <p>{insight.text}</p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">Insights appear after an analysis completes.</p>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <TriangleAlert className="size-5" aria-hidden="true" /> Risks & warnings
              </CardTitle>
            </CardHeader>
            <CardContent>
              {data.risks.length ? (
                <ul className="space-y-2 text-sm">
                  {data.risks.map((risk, i) => (
                    <li key={i} className="flex gap-2">
                      {risk.type === "requirement" ? <Landmark className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" /> : <CircleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" />}
                      <span>
                        {risk.text}{" "}
                        {risk.url ? (
                          <a className="text-primary hover:underline" href={risk.url} target="_blank" rel="noopener noreferrer">
                            Official source
                          </a>
                        ) : null}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">No open risks recorded.</p>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
