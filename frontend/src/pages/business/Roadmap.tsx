import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, CircleX, GitCompareArrows, LoaderCircle, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import { Callout, EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { DemoBadge } from "@/components/common/Evidence";
import { RoadmapTimeline } from "@/components/sections/RoadmapSection";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { keys } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { date, dateTime } from "@/lib/format";
import type { RoadmapVersion, Task } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";

interface RoadmapData {
  current: RoadmapVersion | null;
  day: number | null;
  tasks: Task[];
  proposals: RoadmapVersion[];
}

function DiffView({ diff }: { diff: any }) {
  if (!diff) return null;
  const sections: [string, any[], "success" | "warning" | "danger" | "info"][] = [
    ["Added", diff.added ?? [], "success"],
    ["Changed", diff.changed ?? [], "info"],
    ["Removed (will be cancelled)", diff.removed ?? [], "danger"],
    ["Completed and preserved", diff.preserved_completed ?? [], "warning"],
  ];
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {sections.map(([title, items, tone]) => (
        <div key={title} className="rounded-lg border border-border p-3">
          <p className="mb-2 flex items-center gap-2 text-sm font-semibold">
            <Badge tone={tone}>{items.length}</Badge> {title}
          </p>
          {items.length ? (
            <ul className="space-y-1 text-sm">
              {items.map((item: any, i: number) => (
                <li key={i}>
                  {item.title}
                  {item.changes ? <span className="text-xs text-muted-foreground"> — {Object.keys(item.changes).join(", ")}</span> : null}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-muted-foreground">None</p>
          )}
        </div>
      ))}
      <p className="text-xs text-muted-foreground md:col-span-2">{diff.unchanged ?? 0} task(s) unchanged.</p>
    </div>
  );
}

export default function Roadmap() {
  const { business } = useBusinessContext();
  const queryClient = useQueryClient();
  const [note, setNote] = useState("");
  const [waiting, setWaiting] = useState(false);
  const data = useQuery({
    queryKey: keys.roadmap(business.id),
    queryFn: () => api<RoadmapData>(`/businesses/${business.id}/roadmap/`),
    refetchInterval: waiting ? 2000 : false,
  });
  const versions = useQuery({ queryKey: [...keys.roadmap(business.id), "versions"], queryFn: () => api<RoadmapVersion[]>(`/businesses/${business.id}/roadmap/versions/`) });
  const proposalCount = data.data?.proposals.length ?? 0;
  useEffect(() => {
    if (waiting && proposalCount) setWaiting(false);
  }, [waiting, proposalCount]);
  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: keys.roadmap(business.id) });
    queryClient.invalidateQueries({ queryKey: keys.tasks(business.id) });
  };
  const request = useMutation({
    mutationFn: () => api(`/businesses/${business.id}/roadmap/revisions/`, { method: "POST", body: { note } }),
    onSuccess: () => {
      toast.success("Revision requested. GuidAI is preparing a proposal — nothing changes until you approve it.");
      setNote("");
      setWaiting(true);
      invalidate();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approve" | "reject" }) => api(`/roadmap-versions/${id}/${decision}/`, { method: "POST", body: {} }),
    onSuccess: (_, { decision }) => {
      toast.success(decision === "approve" ? "Revised plan approved. Completed tasks were preserved." : "Proposal rejected. Your current plan is unchanged.");
      invalidate();
      versions.refetch();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (data.isLoading) return <LoadingBlock label="Loading roadmap" />;
  if (data.error || !data.data) return <ErrorState error={data.error} onRetry={() => data.refetch()} />;
  const { current, day, tasks, proposals } = data.data;
  const statuses = new Map(tasks.map((t) => [t.spec_key, t.status]));

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Strategy & Roadmap Agent"
        title="30/60/90-day roadmap"
        description={current ? `Version ${current.version} · started ${date(current.start_date)} · today is day ${day}. Every task links to the finding, requirement, calculation or goal behind it.` : "No plan yet."}
        actions={
          current ? (
            <Button asChild variant="outline">
              <Link to={`/app/b/${business.id}/tasks`}>Manage tasks</Link>
            </Button>
          ) : null
        }
      />
      {!current ? (
        <EmptyState
          title="No roadmap yet"
          description="Run an analysis that includes the 30/60/90-day roadmap goal."
          action={
            <Button asChild>
              <Link to={`/app/b/${business.id}/analysis`}>Run analysis</Link>
            </Button>
          }
        />
      ) : (
        <>
          {current.is_demo ? <DemoBadge /> : null}
          {proposals.map((proposal) => (
            <Card key={proposal.id} className="border-primary/40">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <GitCompareArrows className="size-5" aria-hidden="true" /> Proposed revision — version {proposal.version}
                </CardTitle>
                <CardDescription>Prepared {dateTime(proposal.created_at, business.timezone)}. Review the differences, then approve or reject.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <DiffView diff={proposal.diff} />
                <div className="flex flex-wrap gap-2">
                  <Button onClick={() => decide.mutate({ id: proposal.id, decision: "approve" })} disabled={decide.isPending}>
                    <CircleCheck /> Approve revision
                  </Button>
                  <Button variant="outline" onClick={() => decide.mutate({ id: proposal.id, decision: "reject" })} disabled={decide.isPending}>
                    <CircleX /> Reject
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
          <RoadmapTimeline plan={current.plan} statuses={statuses} />
          {!proposals.length ? (
            <Card>
              <CardHeader>
                <CardTitle>Facts or results changed?</CardTitle>
                <CardDescription>GuidAI checks blocked and overdue tasks, new requirements and recorded performance, then proposes a revision with reasons.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="grid gap-1.5">
                  <Label htmlFor="revision-note">What changed? (optional)</Label>
                  <Textarea id="revision-note" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Supplier delayed delivery; first week sales were lower than planned." />
                </div>
                <Button onClick={() => request.mutate()} disabled={request.isPending || waiting}>
                  {request.isPending || waiting ? <LoaderCircle className="animate-spin" /> : <RefreshCw />} {waiting ? "Preparing proposal…" : "Request a revised plan"}
                </Button>
              </CardContent>
            </Card>
          ) : null}
          {versions.data && versions.data.length > 1 ? (
            <Card>
              <CardHeader>
                <CardTitle>Version history</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2 text-sm">
                  {versions.data.map((v) => (
                    <li key={v.id} className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">Version {v.version}</span>
                      <Badge tone={v.status === "approved" ? "success" : v.status === "proposed" ? "info" : "neutral"}>{v.status}</Badge>
                      <span className="text-xs text-muted-foreground">{dateTime(v.decided_at ?? v.created_at, business.timezone)}</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          ) : null}
        </>
      )}
      {current && !tasks.length ? <Callout tone="info">Tasks for this plan will appear on the Tasks page.</Callout> : null}
    </div>
  );
}
