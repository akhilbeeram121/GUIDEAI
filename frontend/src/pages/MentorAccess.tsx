import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Shield, UserPlus, UserX } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, errorMessage } from "@/lib/api";
import { useBusinessContext } from "./business/BusinessLayout";

interface MentorAccessRow {
  id: string;
  mentor_email: string;
  mentor_name: string;
  status: "active" | "revoked";
  can_view_profile: boolean;
  can_view_reports: boolean;
  can_view_financials: boolean;
  can_view_tasks: boolean;
  can_comment: boolean;
  granted_at: string;
  revoked_at: string | null;
}

export default function MentorAccess() {
  const { business } = useBusinessContext();
  const queryClient = useQueryClient();
  const [mentorEmail, setMentorEmail] = useState("");
  const [canFinancials, setCanFinancials] = useState(false);

  const grants = useQuery({
    queryKey: ["business", business.id, "mentor-access"],
    queryFn: () => api<MentorAccessRow[]>(`/businesses/${business.id}/mentor-access/`),
  });

  const grantMutation = useMutation({
    mutationFn: () =>
      api(`/businesses/${business.id}/mentor-access/`, {
        method: "POST",
        body: {
          mentor_email: mentorEmail.trim(),
          can_view_profile: true,
          can_view_reports: true,
          can_view_financials: canFinancials,
          can_view_tasks: true,
          can_comment: true,
        },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business", business.id, "mentor-access"] });
      setMentorEmail("");
      toast.success("Mentor access granted");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const revokeMutation = useMutation({
    mutationFn: (accessId: string) => api(`/mentor-access/${accessId}/revoke/`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business", business.id, "mentor-access"] });
      toast.success("Mentor access revoked");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Access Control"
        title="Mentor Access"
        description="Share this workspace with an approved mentor (read-only by default) and revoke access at any time."
      />

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <UserPlus className="size-5" aria-hidden="true" /> Share workspace with mentor
          </CardTitle>
          <CardDescription>Only users with the mentor role can be granted access.</CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="flex flex-col gap-3 sm:flex-row sm:items-end"
            onSubmit={(e) => {
              e.preventDefault();
              grantMutation.mutate();
            }}
          >
            <div className="flex-1">
              <label htmlFor="mentor-email" className="block text-xs font-medium text-navy">Mentor email</label>
              <Input
                id="mentor-email"
                type="email"
                placeholder="mentor@guidai.local"
                value={mentorEmail}
                onChange={(e) => setMentorEmail(e.target.value)}
                required
              />
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={canFinancials} onChange={(e) => setCanFinancials(e.target.checked)} />
              Allow financial summaries
            </label>
            <Button type="submit" disabled={grantMutation.isPending}>
              {grantMutation.isPending ? "Sharing…" : "Grant access"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Shield className="size-5" aria-hidden="true" /> Access history
          </CardTitle>
        </CardHeader>
        <CardContent>
          {grants.isLoading ? (
            <LoadingBlock rows={2} />
          ) : grants.error ? (
            <ErrorState error={grants.error} onRetry={() => grants.refetch()} />
          ) : !grants.data?.length ? (
            <EmptyState title="No mentors assigned" description="Share this workspace with a mentor above to collaborate." />
          ) : (
            <ul className="space-y-3">
              {grants.data.map((g) => (
                <li key={g.id} className="flex flex-col justify-between gap-2 rounded-lg border border-border p-3 sm:flex-row sm:items-center">
                  <div>
                    <p className="font-semibold text-navy">{g.mentor_email}</p>
                    <p className="text-xs text-muted-foreground">
                      Profile: {g.can_view_profile ? "Yes" : "No"} · Reports: {g.can_view_reports ? "Yes" : "No"} · Financials: {g.can_view_financials ? "Yes" : "No"} · Tasks: {g.can_view_tasks ? "Yes" : "No"}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone={g.status === "active" ? "success" : "neutral"}>{g.status}</Badge>
                    {g.status === "active" ? (
                      <Button size="sm" variant="outline" onClick={() => revokeMutation.mutate(g.id)}>
                        <UserX className="mr-1 size-3.5" aria-hidden="true" /> Revoke
                      </Button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
