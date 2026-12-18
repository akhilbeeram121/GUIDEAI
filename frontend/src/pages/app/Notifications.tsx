import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck } from "lucide-react";
import { Link } from "react-router";

import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { keys, useNotifications } from "@/hooks/queries";
import { api } from "@/lib/api";
import { cn, dateTime } from "@/lib/format";

const KIND: Record<string, string> = { task_digest: "Tasks", task: "Task", weekly_review: "Weekly review", requirement_review: "Requirements review" };

export default function NotificationsPage() {
  const { data, isLoading, error, refetch } = useNotifications();
  const queryClient = useQueryClient();
  const markAll = useMutation({ mutationFn: () => api("/notifications/read-all/", { method: "POST" }), onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.notifications }) });
  const markOne = useMutation({ mutationFn: (id: string) => api(`/notifications/${id}/read/`, { method: "POST" }), onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.notifications }) });
  if (isLoading) return <LoadingBlock label="Loading notifications" />;
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  const items = data?.results ?? [];
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Notifications"
        description="In-app reminders you opted into for tasks and reviews. Manage them in each business's settings."
        actions={
          <Button variant="outline" onClick={() => markAll.mutate()} disabled={!data?.unread || markAll.isPending}>
            <CheckCheck /> Mark all read
          </Button>
        }
      />
      {items.length === 0 ? (
        <EmptyState icon={Bell} title="No notifications yet" description="Turn on task or review reminders in a business's settings to receive them here." />
      ) : (
        <ul className="space-y-3">
          {items.map((n) => (
            <li key={n.id}>
              <Card className={cn("flex flex-col gap-2 p-4 sm:flex-row sm:items-start sm:justify-between", !n.read_at && "border-primary/40 bg-[#f7faff]")}>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={n.read_at ? "neutral" : "info"}>{n.read_at ? "Read" : "Unread"}</Badge>
                    <Badge tone="outline">{KIND[n.kind] ?? n.kind}</Badge>
                    <span className="text-xs text-muted-foreground">{dateTime(n.created_at)}</span>
                  </div>
                  <p className="mt-2 font-semibold text-navy">{n.title}</p>
                  <p className="text-sm text-muted-foreground">{n.body}</p>
                </div>
                <div className="flex shrink-0 gap-2">
                  {n.link ? (
                    <Button asChild size="sm" variant="outline" onClick={() => !n.read_at && markOne.mutate(n.id)}>
                      <Link to={n.link}>Open</Link>
                    </Button>
                  ) : null}
                  {!n.read_at ? (
                    <Button size="sm" variant="ghost" onClick={() => markOne.mutate(n.id)}>
                      Mark read
                    </Button>
                  ) : null}
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
