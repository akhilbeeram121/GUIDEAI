import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, CircleCheck, CircleDashed, LoaderCircle, Plus, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { PriorityBadge } from "@/components/sections/RoadmapSection";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input, NativeSelect, Textarea } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { keys } from "@/hooks/queries";
import { api, ApiError, errorMessage } from "@/lib/api";
import { cn, date } from "@/lib/format";
import { PHASE_LABELS, TASK_STATUS } from "@/lib/labels";
import type { Task } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";

export const taskSchema = z
  .object({
    title: z.string().trim().min(3, "Give the task a title of at least 3 characters.").max(200),
    status: z.enum(["not_started", "in_progress", "blocked", "completed", "cancelled"]),
    blocked_reason: z.string().max(500).optional(),
    priority: z.enum(["critical", "high", "medium", "low"]),
    phase: z.enum(["days_1_30", "days_31_60", "days_61_90", "unscheduled"]),
    due_start_day: z.string().optional(),
    due_end_day: z.string().optional(),
    success_criteria: z.string().max(1000).optional(),
    notes: z.string().max(4000).optional(),
    dependency_ids: z.array(z.string()),
  })
  .refine((v) => v.status !== "blocked" || (v.blocked_reason ?? "").trim().length > 0, { message: "Explain what is blocking this task.", path: ["blocked_reason"] })
  .refine((v) => !v.due_start_day || !v.due_end_day || Number(v.due_end_day) >= Number(v.due_start_day), { message: "End day must be on or after the start day.", path: ["due_end_day"] });

type TaskForm = z.infer<typeof taskSchema>;

const STATUS_ICON: Record<string, typeof CircleCheck> = { completed: CircleCheck, blocked: Ban, in_progress: LoaderCircle, not_started: CircleDashed, cancelled: CircleDashed };

function TaskEditor({ businessId, task, all, onDone }: { businessId: string; task?: Task; all: Task[]; onDone: () => void }) {
  const queryClient = useQueryClient();
  const form = useForm<TaskForm>({
    resolver: zodResolver(taskSchema),
    defaultValues: {
      title: task?.title ?? "",
      status: task?.status ?? "not_started",
      blocked_reason: task?.blocked_reason ?? "",
      priority: task?.priority ?? "medium",
      phase: task?.phase ?? "unscheduled",
      due_start_day: task?.due_start_day ? String(task.due_start_day) : "",
      due_end_day: task?.due_end_day ? String(task.due_end_day) : "",
      success_criteria: task?.success_criteria ?? "",
      notes: task?.notes ?? "",
      dependency_ids: task?.dependencies.map((d) => d.id) ?? [],
    },
  });
  const status = form.watch("status");
  const deps = form.watch("dependency_ids");
  const save = useMutation({
    mutationFn: (values: TaskForm) => {
      const body = {
        ...values,
        due_start_day: values.due_start_day ? Number(values.due_start_day) : null,
        due_end_day: values.due_end_day ? Number(values.due_end_day) : null,
        blocked_reason: values.status === "blocked" ? values.blocked_reason : "",
      };
      return task ? api<Task>(`/tasks/${task.id}/`, { method: "PATCH", body }) : api<Task>(`/businesses/${businessId}/tasks/`, { method: "POST", body });
    },
    onSuccess: () => {
      toast.success(task ? "Task updated" : "Task created");
      queryClient.invalidateQueries({ queryKey: keys.tasks(businessId) });
      queryClient.invalidateQueries({ queryKey: keys.roadmap(businessId) });
      onDone();
    },
    onError: (e) => {
      if (e instanceof ApiError) Object.entries(e.fieldErrors()).forEach(([k, m]) => form.setError(k as keyof TaskForm, { message: m }));
      toast.error(errorMessage(e));
    },
  });
  const { errors } = form.formState;
  const candidates = all.filter((t) => t.id !== task?.id && t.status !== "cancelled");
  return (
    <form className="grid gap-3 sm:grid-cols-2" noValidate onSubmit={form.handleSubmit((v) => save.mutate(v))}>
      <Field label="Title" htmlFor="t-title" error={errors.title?.message} className="sm:col-span-2">
        <Input id="t-title" aria-invalid={!!errors.title} aria-describedby="t-title-error" {...form.register("title")} />
      </Field>
      <Field label="Status" htmlFor="t-status">
        <NativeSelect id="t-status" {...form.register("status")}>
          {Object.entries(TASK_STATUS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label="Priority" htmlFor="t-priority">
        <NativeSelect id="t-priority" {...form.register("priority")}>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </NativeSelect>
      </Field>
      {status === "blocked" ? (
        <Field label="What is blocking it?" htmlFor="t-blocked" error={errors.blocked_reason?.message} className="sm:col-span-2">
          <Input id="t-blocked" aria-invalid={!!errors.blocked_reason} aria-describedby="t-blocked-error" {...form.register("blocked_reason")} />
        </Field>
      ) : null}
      <Field label="Phase" htmlFor="t-phase">
        <NativeSelect id="t-phase" {...form.register("phase")}>
          {Object.entries(PHASE_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Due from day" htmlFor="t-start">
          <Input id="t-start" type="number" min={1} max={365} {...form.register("due_start_day")} />
        </Field>
        <Field label="Due by day" htmlFor="t-end" error={errors.due_end_day?.message}>
          <Input id="t-end" type="number" min={1} max={365} aria-invalid={!!errors.due_end_day} aria-describedby="t-end-error" {...form.register("due_end_day")} />
        </Field>
      </div>
      <Field label="Done when (success criteria)" htmlFor="t-success" className="sm:col-span-2">
        <Input id="t-success" {...form.register("success_criteria")} />
      </Field>
      <fieldset className="sm:col-span-2">
        <legend className="mb-1.5 text-sm font-medium">Depends on</legend>
        {candidates.length ? (
          <div className="flex max-h-36 flex-wrap gap-2 overflow-y-auto rounded-lg border border-border p-2">
            {candidates.map((c) => {
              const checked = deps.includes(c.id);
              return (
                <label key={c.id} className={cn("flex cursor-pointer items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs", checked ? "border-primary bg-primary text-primary-foreground" : "border-input bg-card")}>
                  <input
                    type="checkbox"
                    className="sr-only"
                    checked={checked}
                    onChange={() => form.setValue("dependency_ids", checked ? deps.filter((d) => d !== c.id) : [...deps, c.id])}
                  />
                  {c.title}
                </label>
              );
            })}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">No other tasks.</p>
        )}
        {errors.dependency_ids?.message ? <p className="mt-1 text-xs text-destructive">{errors.dependency_ids.message}</p> : null}
      </fieldset>
      <Field label="Notes" htmlFor="t-notes" className="sm:col-span-2">
        <Textarea id="t-notes" {...form.register("notes")} />
      </Field>
      <div className="flex gap-2 sm:col-span-2">
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? <LoaderCircle className="animate-spin" /> : null} {task ? "Save task" : "Create task"}
        </Button>
        <Button variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

export default function Tasks() {
  const { business } = useBusinessContext();
  const [filter, setFilter] = useState("open");
  const [query, setQuery] = useState("");
  const [editing, setEditing] = useState<Task | null>(null);
  const [creating, setCreating] = useState(false);
  const tasks = useQuery({ queryKey: keys.tasks(business.id), queryFn: () => api<Task[]>(`/businesses/${business.id}/tasks/`) });
  const visible = useMemo(() => {
    const all = tasks.data ?? [];
    return all.filter((t) => {
      if (filter === "open" && ["completed", "cancelled"].includes(t.status)) return false;
      if (filter !== "open" && filter !== "all" && t.status !== filter) return false;
      return !query || t.title.toLowerCase().includes(query.toLowerCase());
    });
  }, [tasks.data, filter, query]);
  const grouped = ["days_1_30", "days_31_60", "days_61_90", "unscheduled"].map((phase) => ({ phase, items: visible.filter((t) => t.phase === phase) }));

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Execution"
        title="Tasks"
        description="Track status, due windows and dependencies. Blocked tasks need a reason so the next plan revision can address it."
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus /> New task
          </Button>
        }
      />
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <label htmlFor="task-filter" className="sr-only">
          Filter tasks
        </label>
        <NativeSelect id="task-filter" value={filter} onChange={(e) => setFilter(e.target.value)} className="sm:w-48">
          <option value="open">Open tasks</option>
          <option value="all">All tasks</option>
          {Object.entries(TASK_STATUS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </NativeSelect>
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
          <label htmlFor="task-search" className="sr-only">
            Search tasks
          </label>
          <Input id="task-search" className="pl-9" placeholder="Search tasks" value={query} onChange={(e) => setQuery(e.target.value)} />
        </div>
      </div>
      {tasks.isLoading ? (
        <LoadingBlock label="Loading tasks" />
      ) : tasks.error ? (
        <ErrorState error={tasks.error} onRetry={() => tasks.refetch()} />
      ) : !tasks.data?.length ? (
        <EmptyState title="No tasks yet" description="Tasks are created when your roadmap is generated. You can also add your own." action={<Button onClick={() => setCreating(true)}>Create a task</Button>} />
      ) : (
        grouped
          .filter((g) => g.items.length)
          .map((group) => (
            <section key={group.phase} aria-labelledby={`tasks-${group.phase}`}>
              <h2 id={`tasks-${group.phase}`} className="mb-2 text-base font-semibold">
                {PHASE_LABELS[group.phase]} <span className="text-sm font-normal text-muted-foreground">({group.items.length})</span>
              </h2>
              <ul className="grid gap-2">
                {group.items.map((task) => {
                  const Icon = STATUS_ICON[task.status] ?? CircleDashed;
                  return (
                    <li key={task.id}>
                      <Card className="p-0">
                        <button
                          className="flex w-full flex-col gap-2 p-4 text-left transition hover:bg-[#fbfaf7] focus-visible:outline-2 focus-visible:outline-ring sm:flex-row sm:items-start sm:justify-between"
                          onClick={() => setEditing(task)}
                          data-task-title={task.title}
                        >
                          <span className="sr-only">Edit task </span>
                          <span className="flex min-w-0 gap-3">
                            <Icon className={cn("mt-0.5 size-5 shrink-0", task.status === "completed" ? "text-success" : task.status === "blocked" ? "text-destructive" : "text-muted-foreground")} aria-hidden="true" />
                            <span className="min-w-0">
                              <span className={cn("block font-medium", task.status === "completed" && "line-through decoration-muted-foreground/60")}>{task.title}</span>
                              <span className="mt-0.5 block text-xs text-muted-foreground">
                                {task.due_start_day ? `Days ${task.due_start_day}–${task.due_end_day}` : "No window"}
                                {task.due_date ? ` · by ${date(task.due_date)}` : ""} {task.dependencies.length ? ` · after ${task.dependencies.map((d) => d.title).join(", ")}` : ""}
                              </span>
                              {task.status === "blocked" ? <span className="mt-1 block text-xs font-medium text-destructive">Blocked: {task.blocked_reason}</span> : null}
                            </span>
                          </span>
                          <span className="flex shrink-0 flex-wrap gap-1.5">
                            <Badge tone={task.status === "completed" ? "success" : task.status === "blocked" ? "danger" : task.status === "in_progress" ? "info" : "neutral"}>{TASK_STATUS[task.status]}</Badge>
                            <PriorityBadge priority={task.priority} />
                            {task.origin === "user" ? <Badge tone="outline">Yours</Badge> : null}
                          </span>
                        </button>
                      </Card>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))
      )}
      <Dialog open={!!editing || creating} onOpenChange={(open) => !open && (setEditing(null), setCreating(false))}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>{editing ? "Edit task" : "New task"}</DialogTitle>
            {editing?.rationale ? <DialogDescription>Why: {editing.rationale}</DialogDescription> : null}
          </DialogHeader>
          {editing?.source_refs?.length ? (
            <div className="flex flex-wrap gap-1">
              {editing.source_refs.map((r, i) => (
                <Badge key={i} tone="outline">
                  {r.type}: {r.label.slice(0, 50)}
                </Badge>
              ))}
            </div>
          ) : null}
          <TaskEditor businessId={business.id} task={editing ?? undefined} all={tasks.data ?? []} onDone={() => (setEditing(null), setCreating(false))} />
        </DialogContent>
      </Dialog>
    </div>
  );
}
