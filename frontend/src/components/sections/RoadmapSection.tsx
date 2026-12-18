import { Flag, Link2, Milestone } from "lucide-react";

import { EmptyState } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/format";
import { PRIORITY_LABELS, TASK_STATUS } from "@/lib/labels";

const PRIORITY_TONE: Record<string, "danger" | "warning" | "info" | "neutral"> = { critical: "danger", high: "warning", medium: "info", low: "neutral" };

export function PriorityBadge({ priority }: { priority: string }) {
  return <Badge tone={PRIORITY_TONE[priority] ?? "neutral"}>{PRIORITY_LABELS[priority] ?? priority}</Badge>;
}

export function RoadmapTimeline({ plan, statuses }: { plan: any; statuses?: Map<string, string> }) {
  if (!plan?.tasks?.length) return <EmptyState icon={Milestone} title="No roadmap yet" description="Run an analysis that includes the roadmap goal." />;
  const byId = new Map<string, any>(plan.tasks.map((t: any) => [t.temp_id, t]));
  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-3">
        {plan.phases.map((phase: any) => {
          const milestone = plan.milestones?.find((m: any) => m.phase === phase.key);
          return (
            <section key={phase.key} aria-labelledby={`phase-${phase.key}`} className="rounded-2xl border border-border bg-[#f6f4ef] p-3">
              <header className="px-1 pb-3">
                <h3 id={`phase-${phase.key}`} className="text-base font-semibold">
                  {phase.label}
                </h3>
                {milestone ? (
                  <p className="mt-0.5 flex items-center gap-1 text-xs text-muted-foreground">
                    <Flag className="size-3" aria-hidden="true" /> {milestone.title}
                  </p>
                ) : null}
              </header>
              <ol className="space-y-2">
                {phase.tasks.map((id: string) => {
                  const task = byId.get(id);
                  if (!task) return null;
                  const status = statuses?.get(task.spec_key);
                  return (
                    <li key={id} className={cn("rounded-xl border border-border bg-card p-3 text-sm shadow-xs", status === "completed" && "opacity-70")}>
                      <div className="flex items-start justify-between gap-2">
                        <p className="font-semibold text-navy">{task.title}</p>
                        <PriorityBadge priority={task.priority} />
                      </div>
                      <p className="mt-1 text-xs text-muted-foreground">
                        Days {task.due_start_day}–{task.due_end_day} {task.effort ? `· ${task.effort}` : ""} {status ? `· ${TASK_STATUS[status] ?? status}` : ""}
                      </p>
                      <p className="mt-2 text-xs">{task.rationale}</p>
                      <p className="mt-1 text-xs text-muted-foreground">Done when: {task.success_criteria}</p>
                      {task.dependencies?.length ? (
                        <p className="mt-1 flex items-start gap-1 text-xs text-muted-foreground">
                          <Link2 className="mt-0.5 size-3 shrink-0" aria-hidden="true" /> After: {task.dependencies.map((d: string) => byId.get(d)?.title ?? d).join("; ")}
                        </p>
                      ) : null}
                      <div className="mt-2 flex flex-wrap gap-1">
                        {task.source_refs?.map((ref: any, i: number) => (
                          <Badge key={i} tone="outline" title={ref.label} className="max-w-full whitespace-normal break-words text-left">
                            {ref.type}: {ref.label.slice(0, 40)}
                          </Badge>
                        ))}
                      </div>
                    </li>
                  );
                })}
                {!phase.tasks.length ? <li className="px-1 text-xs text-muted-foreground">No tasks in this window.</li> : null}
              </ol>
            </section>
          );
        })}
      </div>
      <p className="text-sm text-muted-foreground">
        Review cadence: {plan.review_cadence} · Track: {(plan.metrics ?? []).join(", ")}
      </p>
    </div>
  );
}
