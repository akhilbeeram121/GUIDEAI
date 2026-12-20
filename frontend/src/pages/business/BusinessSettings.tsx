import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, LoaderCircle, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";

import { LanguageSelector } from "@/components/accessibility/LanguageSelector";
import { VoiceModeToggle } from "@/components/accessibility/VoiceModeToggle";
import { VoiceStatusIndicator } from "@/components/accessibility/VoiceStatusIndicator";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, NativeSelect } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Switch } from "@/components/ui/misc";
import { keys } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { Preferences, Reminder, Task } from "@/lib/types";
import { CURRENCIES, TIMEZONES } from "@/pages/app/NewBusiness";
import { useBusinessContext } from "./BusinessLayout";

const KIND: Record<string, string> = { task_digest: "Tasks due this week (daily)", task: "Single task", weekly_review: "Weekly business review", requirement_review: "Requirement records review" };
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export default function BusinessSettings() {
  const { business, refetch } = useBusinessContext();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [name, setName] = useState(business.name);
  const [currency, setCurrency] = useState(business.currency);
  const [timezone, setTimezone] = useState(business.timezone);
  const prefs = useQuery({ queryKey: ["business", business.id, "prefs"], queryFn: () => api<Preferences>(`/businesses/${business.id}/notification-preferences/`) });
  const reminders = useQuery({ queryKey: ["business", business.id, "reminders"], queryFn: () => api<Reminder[]>(`/businesses/${business.id}/reminders/`) });
  const tasks = useQuery({ queryKey: keys.tasks(business.id), queryFn: () => api<Task[]>(`/businesses/${business.id}/tasks/`) });
  const [newKind, setNewKind] = useState("weekly_review");
  const [newTask, setNewTask] = useState("");
  const [newTime, setNewTime] = useState("09:00");
  const [newDays, setNewDays] = useState<number[]>([0]);

  const saveBusiness = useMutation({
    mutationFn: () => api(`/businesses/${business.id}/`, { method: "PATCH", body: { name, currency, timezone } }),
    onSuccess: () => {
      toast.success("Business settings saved");
      refetch();
      queryClient.invalidateQueries({ queryKey: keys.businesses });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const savePrefs = useMutation({
    mutationFn: (body: Partial<Preferences>) => api<Preferences>(`/businesses/${business.id}/notification-preferences/`, { method: "PUT", body }),
    onSuccess: () => {
      prefs.refetch();
      reminders.refetch();
      toast.success("Notification preferences saved");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const addReminder = useMutation({
    mutationFn: () =>
      api(`/businesses/${business.id}/reminders/`, {
        method: "POST",
        body: { kind: newKind, title: newKind === "task" ? tasks.data?.find((t) => t.id === newTask)?.title ?? "Task reminder" : KIND[newKind], task: newKind === "task" ? newTask : null, local_time: newTime, weekdays: newKind === "weekly_review" ? newDays : [], timezone: prefs.data?.timezone ?? business.timezone },
      }),
    onSuccess: () => {
      toast.success("Reminder created");
      reminders.refetch();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const toggleReminder = useMutation({ mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) => api(`/reminders/${id}/`, { method: "PATCH", body: { enabled } }), onSuccess: () => reminders.refetch() });
  const deleteReminder = useMutation({ mutationFn: (id: string) => api(`/reminders/${id}/`, { method: "DELETE" }), onSuccess: () => reminders.refetch() });
  const deleteBusiness = useMutation({
    mutationFn: () => api(`/businesses/${business.id}/`, { method: "DELETE" }),
    onSuccess: () => {
      toast.success("Business deleted");
      localStorage.removeItem("guidai.activeBusiness");
      queryClient.invalidateQueries({ queryKey: keys.businesses });
      navigate("/app");
    },
  });

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader title="Business settings" description="Workspace details, reminders and notification preferences for this business." />
      <Card>
        <CardHeader>
          <CardTitle>Workspace</CardTitle>
          <CardDescription>Currency and time zone are stored per business. Timestamps are stored in UTC and shown in this time zone.</CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="grid gap-3 sm:grid-cols-3"
            onSubmit={(e) => {
              e.preventDefault();
              saveBusiness.mutate();
            }}
          >
            <Field label="Name" htmlFor="s-name">
              <Input id="s-name" value={name} onChange={(e) => setName(e.target.value)} minLength={2} maxLength={120} required />
            </Field>
            <Field label="Currency" htmlFor="s-currency" hint="Changing it does not convert existing records.">
              <NativeSelect id="s-currency" value={currency} onChange={(e) => setCurrency(e.target.value)}>
                {CURRENCIES.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </NativeSelect>
            </Field>
            <Field label="Time zone" htmlFor="s-tz">
              <NativeSelect id="s-tz" value={timezone} onChange={(e) => setTimezone(e.target.value)}>
                {[...new Set([business.timezone, ...TIMEZONES])].map((tz) => (
                  <option key={tz}>{tz}</option>
                ))}
              </NativeSelect>
            </Field>
            <div className="sm:col-span-3">
              <Button type="submit" disabled={saveBusiness.isPending || name.trim().length < 2}>
                Save
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Language & Voice Assist</CardTitle>
          <CardDescription>Choose your preferred language for this workspace. Changing the display language does not alter your saved business numbers or facts.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center gap-4">
          <LanguageSelector businessId={business.id} />
          <VoiceModeToggle />
          <VoiceStatusIndicator />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Bell className="size-5" aria-hidden="true" /> Notifications
          </CardTitle>
          <CardDescription>Reminders are opt-in and appear in the in-app notification centre.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {prefs.isLoading ? (
            <LoadingBlock rows={1} />
          ) : prefs.error || !prefs.data ? (
            <ErrorState error={prefs.error} />
          ) : (
            <div className="space-y-4">
              {(
                [
                  ["in_app_enabled", "In-app notifications", "Turns all notifications for this business on or off."],
                  ["task_reminders", "Task reminders", "A daily digest of tasks due this week at your reminder time."],
                  ["review_reminders", "Review reminders", "Alerts when official requirement records are older than 90 days."],
                ] as const
              ).map(([key, label, help]) => (
                <div key={key} className="flex items-start justify-between gap-4">
                  <div>
                    <p className="font-medium" id={`pref-${key}`}>
                      {label}
                    </p>
                    <p className="text-sm text-muted-foreground">{help}</p>
                  </div>
                  <Switch aria-labelledby={`pref-${key}`} checked={prefs.data[key]} onCheckedChange={(value) => savePrefs.mutate({ [key]: value })} disabled={savePrefs.isPending} />
                </div>
              ))}
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Reminder time (local)" htmlFor="pref-time">
                  <Input id="pref-time" type="time" defaultValue={prefs.data.reminder_time.slice(0, 5)} onBlur={(e) => e.target.value && savePrefs.mutate({ reminder_time: e.target.value })} />
                </Field>
                <Field label="Reminder time zone" htmlFor="pref-tz">
                  <NativeSelect id="pref-tz" value={prefs.data.timezone} onChange={(e) => savePrefs.mutate({ timezone: e.target.value })}>
                    {[...new Set([prefs.data.timezone, ...TIMEZONES])].map((tz) => (
                      <option key={tz}>{tz}</option>
                    ))}
                  </NativeSelect>
                </Field>
              </div>
            </div>
          )}

          <div className="border-t border-border pt-4">
            <p className="mb-2 text-sm font-semibold text-navy">Reminders</p>
            {reminders.data?.length ? (
              <ul className="mb-4 divide-y divide-border">
                {reminders.data.map((r) => (
                  <li key={r.id} className="flex flex-col gap-2 py-2 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <p className="text-sm font-medium">{r.title}</p>
                      <p className="text-xs text-muted-foreground">
                        {KIND[r.kind]} · {r.local_time.slice(0, 5)} {r.timezone}
                        {r.weekdays.length ? ` · ${r.weekdays.map((d) => DAYS[d]).join(", ")}` : ""} · next {r.next_fire_at ? dateTime(r.next_fire_at, r.timezone) : "—"}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge tone={r.enabled ? "success" : "neutral"}>{r.enabled ? "On" : "Off"}</Badge>
                      <Switch aria-label={`${r.enabled ? "Disable" : "Enable"} ${r.title}`} checked={r.enabled} onCheckedChange={(enabled) => toggleReminder.mutate({ id: r.id, enabled })} />
                      <ConfirmDialog title="Delete reminder?" description={r.title} destructive confirmLabel="Delete" onConfirm={() => deleteReminder.mutateAsync(r.id)} trigger={<Button size="icon-sm" variant="ghost" aria-label={`Delete ${r.title}`}><Trash2 /></Button>} />
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mb-4 text-sm text-muted-foreground">No reminders yet.</p>
            )}
            <form
              className="grid gap-3 sm:grid-cols-4 sm:items-end"
              onSubmit={(e) => {
                e.preventDefault();
                addReminder.mutate();
              }}
            >
              <Field label="Type" htmlFor="r-kind2">
                <NativeSelect id="r-kind2" value={newKind} onChange={(e) => setNewKind(e.target.value)}>
                  <option value="weekly_review">Weekly business review</option>
                  <option value="task">Single task</option>
                </NativeSelect>
              </Field>
              {newKind === "task" ? (
                <Field label="Task" htmlFor="r-task">
                  <NativeSelect id="r-task" value={newTask} onChange={(e) => setNewTask(e.target.value)} required>
                    <option value="">Choose a task</option>
                    {tasks.data?.filter((t) => !["completed", "cancelled"].includes(t.status)).map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.title}
                      </option>
                    ))}
                  </NativeSelect>
                </Field>
              ) : (
                <fieldset>
                  <legend className="mb-1.5 text-sm font-medium">Days</legend>
                  <div className="flex flex-wrap gap-1">
                    {DAYS.map((d, i) => (
                      <label key={d} className={`cursor-pointer rounded-md border px-1.5 py-1 text-xs ${newDays.includes(i) ? "border-primary bg-primary text-primary-foreground" : "border-input"}`}>
                        <input type="checkbox" className="sr-only" checked={newDays.includes(i)} onChange={() => setNewDays((prev) => (prev.includes(i) ? prev.filter((x) => x !== i) : [...prev, i]))} />
                        {d}
                      </label>
                    ))}
                  </div>
                </fieldset>
              )}
              <Field label="Time" htmlFor="r-time">
                <Input id="r-time" type="time" value={newTime} onChange={(e) => setNewTime(e.target.value)} required />
              </Field>
              <Button type="submit" disabled={addReminder.isPending || (newKind === "task" && !newTask)}>
                {addReminder.isPending ? <LoaderCircle className="animate-spin" /> : <Plus />} Add reminder
              </Button>
            </form>
          </div>
        </CardContent>
      </Card>

      <Card className="border-[#f4c7c7]">
        <CardHeader>
          <CardTitle className="text-[#9b1c1c]">Delete this business</CardTitle>
          <CardDescription>Permanently deletes this workspace with its profile, conversations, analysis, reports, tasks and records.</CardDescription>
        </CardHeader>
        <CardContent>
          <ConfirmDialog
            title={`Delete ${business.name}?`}
            description="This cannot be undone. Other businesses in your account are not affected."
            confirmLabel="Delete business"
            destructive
            onConfirm={() => deleteBusiness.mutateAsync()}
            trigger={
              <Button variant="destructive">
                <Trash2 /> Delete business
              </Button>
            }
          />
        </CardContent>
      </Card>
    </div>
  );
}
