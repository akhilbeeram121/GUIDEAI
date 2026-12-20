import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Calendar, CheckCircle2, ListChecks } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { keys } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { cn, date } from "@/lib/format";
import { useLocale } from "@/lib/i18n";
import { PRIORITY_LABELS } from "@/lib/labels";
import type { UpcomingTaskItem, UpcomingTasksData } from "./types";

const DUE_STYLES: Record<UpcomingTaskItem["due_status"], string> = {
  overdue: "rounded-md bg-red-50 px-2.5 py-0.5 text-xs font-semibold text-[#DC2626]",
  today: "rounded-md bg-[#FFF3E8] px-2.5 py-0.5 text-xs font-semibold text-[#C2410C]",
  tomorrow: "text-[13px] font-medium text-[#091A36]",
  upcoming: "text-[13px] font-medium text-[#64748B]",
  unscheduled: "text-[13px] font-medium text-[#64748B]",
};

export function UpcomingTasksCard({
  businessId,
  data,
  timezone,
}: {
  businessId: string;
  data?: UpcomingTasksData;
  timezone?: string;
}) {
  const { t } = useLocale();
  const queryClient = useQueryClient();
  const [selectedTask, setSelectedTask] = useState<UpcomingTaskItem | null>(null);
  const [pendingTaskId, setPendingTaskId] = useState<string | null>(null);

  const invalidateTaskViews = () => {
    queryClient.invalidateQueries({ queryKey: keys.overview(businessId) });
    queryClient.invalidateQueries({ queryKey: keys.tasks(businessId) });
    queryClient.invalidateQueries({ queryKey: keys.roadmap(businessId) });
  };

  const restoreMutation = useMutation({
    mutationFn: ({ taskId, previousStatus }: { taskId: string; previousStatus: string }) =>
      api(`/tasks/${taskId}/`, { method: "PATCH", body: { status: previousStatus } }),
    onSuccess: () => {
      invalidateTaskViews();
      toast.success(t("tasks.undoneToast"));
    },
    onError: (err) => {
      toast.error(errorMessage(err));
    },
  });

  const completeMutation = useMutation({
    mutationFn: async (task: UpcomingTaskItem) => {
      setPendingTaskId(task.id);
      return api(`/tasks/${task.id}/`, { method: "PATCH", body: { status: "completed" } });
    },
    onSuccess: (_res, task) => {
      setPendingTaskId(null);
      invalidateTaskViews();
      toast.success(t("tasks.completedToast"), {
        action: {
          label: t("tasks.undo"),
          onClick: () => restoreMutation.mutate({ taskId: task.id, previousStatus: task.status }),
        },
      });
    },
    onError: (err) => {
      setPendingTaskId(null);
      toast.error(errorMessage(err));
    },
  });

  const hasRoadmap = Boolean(data?.has_roadmap);
  const items = data?.items ?? [];

  return (
    <section
      aria-labelledby="upcoming-tasks-heading"
      className="flex flex-1 flex-col rounded-2xl border border-[#E2E8F0] bg-white p-5 shadow-2xs sm:p-6"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 id="upcoming-tasks-heading" className="text-[20px] font-semibold tracking-tight text-[#0F172A]">
          {t("tasks.title")}
        </h2>
        <Link
          to={`/app/b/${businessId}/roadmap`}
          className="inline-flex items-center gap-1 text-sm font-semibold text-[#C2410C] transition-colors hover:text-[#FF6500] focus-visible:outline-2 focus-visible:outline-[#091A36]"
        >
          <span>{t("tasks.viewRoadmap")}</span>
          <ArrowRight className="size-4" aria-hidden="true" />
        </Link>
      </div>

      {!hasRoadmap ? (
        <div className="mt-5 flex flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-[#E2E8F0] bg-[#F5F7FA]/60 px-4 py-8 text-center">
          <ListChecks className="size-7 text-[#64748B]" aria-hidden="true" />
          <p className="mt-2.5 text-sm font-medium text-[#0F172A]">{t("tasks.noRoadmap")}</p>
          <Button asChild size="sm" className="mt-4 bg-[#091A36] text-white hover:bg-[#172F57]">
            <Link to={`/app/b/${businessId}/roadmap`}>{t("tasks.generateRoadmap")}</Link>
          </Button>
        </div>
      ) : items.length === 0 ? (
        <div className="mt-5 flex flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-[#E2E8F0] bg-[#F5F7FA]/60 px-4 py-8 text-center">
          <CheckCircle2 className="size-7 text-[#16A34A]" aria-hidden="true" />
          <p className="mt-2.5 text-sm font-medium text-[#0F172A]">{t("tasks.allComplete")}</p>
          <Button asChild size="sm" variant="outline" className="mt-4 border-[#E2E8F0] bg-white text-[#0F172A] hover:bg-[#F5F7FA]">
            <Link to={`/app/b/${businessId}/roadmap`}>{t("tasks.viewRoadmap")}</Link>
          </Button>
        </div>
      ) : (
        <ul className="mt-4 divide-y divide-[#E2E8F0]">
          {items.map((task) => {
            const isBusy = pendingTaskId === task.id;
            return (
              <li key={task.id} className="flex items-start justify-between gap-3 py-3.5 first:pt-1 last:pb-1">
                <div className="flex min-w-0 items-start gap-3">
                  <input
                    type="checkbox"
                    checked={false}
                    disabled={isBusy}
                    onChange={() => completeMutation.mutate(task)}
                    aria-label={`Mark "${task.title}" complete`}
                    className="mt-0.5 size-[18px] shrink-0 cursor-pointer rounded border-[#CBD5E1] accent-[#091A36] focus-visible:outline-2 focus-visible:outline-[#091A36] disabled:cursor-wait disabled:opacity-50"
                  />
                  <div className="min-w-0">
                    <button
                      type="button"
                      onClick={() => setSelectedTask(task)}
                      className="text-left text-[15px] font-semibold leading-snug text-[#0F172A] transition-colors hover:text-[#091A36] hover:underline focus-visible:outline-2 focus-visible:outline-[#091A36]"
                    >
                      {task.title}
                    </button>
                    <p className="mt-0.5 text-[13px] text-[#64748B]">{task.category}</p>
                  </div>
                </div>

                <span className={cn("shrink-0 self-center", DUE_STYLES[task.due_status])}>
                  {task.due_label}
                </span>
              </li>
            );
          })}
        </ul>
      )}

      <Dialog open={Boolean(selectedTask)} onOpenChange={(open) => !open && setSelectedTask(null)}>
        <DialogContent className="sm:max-w-lg">
          {selectedTask ? (
            <>
              <DialogHeader>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={selectedTask.priority === "critical" ? "danger" : selectedTask.priority === "high" ? "warning" : "neutral"}>
                    {PRIORITY_LABELS[selectedTask.priority] ?? selectedTask.priority}
                  </Badge>
                  <span className={DUE_STYLES[selectedTask.due_status]}>{selectedTask.due_label}</span>
                </div>
                <DialogTitle className="mt-1 text-lg text-[#0F172A]">{selectedTask.title}</DialogTitle>
                <DialogDescription>{selectedTask.category}</DialogDescription>
              </DialogHeader>

              <div className="space-y-3 text-sm text-[#0F172A]">
                {selectedTask.description ? <p className="leading-relaxed">{selectedTask.description}</p> : null}
                {selectedTask.due_date ? (
                  <p className="flex items-center gap-2 text-xs text-[#64748B]">
                    <Calendar className="size-4" aria-hidden="true" />
                    Due {date(selectedTask.due_date, timezone)}
                  </p>
                ) : null}
                {selectedTask.rationale ? (
                  <div className="rounded-lg bg-[#F5F7FA] p-3">
                    <p className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">Recommended action / rationale</p>
                    <p className="mt-1 text-sm">{selectedTask.rationale}</p>
                  </div>
                ) : null}
                {selectedTask.success_criteria ? (
                  <div className="rounded-lg bg-[#F5F7FA] p-3">
                    <p className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">Success criteria</p>
                    <p className="mt-1 text-sm">{selectedTask.success_criteria}</p>
                  </div>
                ) : null}
                {selectedTask.dependencies.length > 0 ? (
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">Dependencies</p>
                    <ul className="mt-1 space-y-1 text-xs text-[#64748B]">
                      {selectedTask.dependencies.map((d) => (
                        <li key={d.id}>
                          • {d.title} ({d.status.replace("_", " ")})
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>

              <div className="mt-4 flex flex-wrap justify-end gap-2">
                <Button asChild variant="outline" size="sm">
                  <Link to={`/app/b/${businessId}/tasks`}>Open in Tasks</Link>
                </Button>
                <Button
                  size="sm"
                  className="bg-[#091A36] text-white hover:bg-[#172F57]"
                  onClick={() => {
                    const target = selectedTask;
                    setSelectedTask(null);
                    completeMutation.mutate(target);
                  }}
                >
                  Mark complete
                </Button>
              </div>
            </>
          ) : null}
        </DialogContent>
      </Dialog>
    </section>
  );
}
