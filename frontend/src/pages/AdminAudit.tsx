import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldAlert, ShieldCheck, Users } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TD, TH, THead, TR } from "@/components/ui/misc";
import { api, errorMessage } from "@/lib/api";
import { dateTime } from "@/lib/format";

interface AuditLogRow {
  id: string;
  actor_email: string;
  actor_identifier: string;
  actor_roles: string[];
  action: string;
  outcome: "success" | "denied" | "failed";
  target_type: string;
  target_id: string;
  workspace_name: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

interface AuditResponse {
  results: AuditLogRow[];
  pagination: { page: number; page_size: number; total: number; total_pages: number };
}

interface AdminUserRow {
  id: string;
  email: string;
  full_name: string;
  roles: string[];
  primary_role: string;
  is_active: boolean;
}

const OUTCOME_TONE: Record<string, "success" | "warning" | "danger"> = {
  success: "success",
  denied: "danger",
  failed: "warning",
};

export default function AdminAudit() {
  const queryClient = useQueryClient();
  const [actor, setActor] = useState("");
  const [action, setAction] = useState("");
  const [outcome, setOutcome] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [page, setPage] = useState(1);
  const [mentorEmail, setMentorEmail] = useState("");
  const [mentorName, setMentorName] = useState("");
  const [mentorPassword, setMentorPassword] = useState("");

  const params = new URLSearchParams({ page: String(page), page_size: "20" });
  if (actor.trim()) params.set("actor", actor.trim());
  if (action.trim()) params.set("action", action.trim());
  if (outcome) params.set("outcome", outcome);
  if (startDate) params.set("start_date", startDate);
  if (endDate) params.set("end_date", endDate);

  const audit = useQuery({
    queryKey: ["admin", "audit-logs", actor, action, outcome, startDate, endDate, page],
    queryFn: () => api<AuditResponse>(`/admin/audit-logs/?${params.toString()}`),
  });

  const users = useQuery({
    queryKey: ["admin", "users"],
    queryFn: () => api<{ results: AdminUserRow[] }>("/admin/users/?page_size=50"),
  });

  const roleMutation = useMutation({
    mutationFn: ({ userId, op, role }: { userId: string; op: "assign" | "remove"; role: string }) =>
      api(`/admin/users/${userId}/roles/`, { method: "POST", body: { action: op, role } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "audit-logs"] });
      toast.success("Role updated");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const statusMutation = useMutation({
    mutationFn: ({ userId, isActive }: { userId: string; isActive: boolean }) =>
      api(`/admin/users/${userId}/status/`, { method: "POST", body: { is_active: isActive } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "audit-logs"] });
      toast.success("Account status updated");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const createMentorMutation = useMutation({
    mutationFn: () =>
      api("/admin/users/", {
        method: "POST",
        body: {
          email: mentorEmail.trim(),
          full_name: mentorName.trim(),
          password: mentorPassword,
          role: "mentor",
        },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "audit-logs"] });
      setMentorEmail("");
      setMentorName("");
      setMentorPassword("");
      toast.success("Mentor account created");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Security & Governance"
        title="Admin Audit Log & Roles"
        description="Read-only append-only security audit trail and role administration. Secrets and raw credentials are redacted."
      />

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ShieldAlert className="size-5" aria-hidden="true" /> Audit Log
          </CardTitle>
          <CardDescription>Filter by actor, action, outcome, or date range.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Input aria-label="Filter by user" placeholder="User email..." value={actor} onChange={(e) => { setActor(e.target.value); setPage(1); }} />
            <Input aria-label="Filter by action" placeholder="Action (e.g. auth.login)" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} />
            <select
              aria-label="Filter by outcome"
              className="rounded-md border border-border bg-background px-3 py-2 text-sm"
              value={outcome}
              onChange={(e) => { setOutcome(e.target.value); setPage(1); }}
            >
              <option value="">All outcomes</option>
              <option value="success">Success</option>
              <option value="denied">Denied</option>
              <option value="failed">Failed</option>
            </select>
            <Input aria-label="Start date" type="date" value={startDate} onChange={(e) => { setStartDate(e.target.value); setPage(1); }} />
            <Input aria-label="End date" type="date" value={endDate} onChange={(e) => { setEndDate(e.target.value); setPage(1); }} />
          </div>

          {audit.isLoading ? (
            <LoadingBlock rows={3} />
          ) : audit.error ? (
            <ErrorState error={audit.error} onRetry={() => audit.refetch()} />
          ) : !audit.data?.results.length ? (
            <EmptyState title="No audit events match" description="Try clearing or adjusting the filters above." />
          ) : (
            <>
              <div className="overflow-x-auto">
                <Table>
                  <caption className="sr-only">Security audit log</caption>
                  <THead>
                    <tr>
                      <TH>Time</TH>
                      <TH>Actor</TH>
                      <TH>Role</TH>
                      <TH>Action</TH>
                      <TH>Outcome</TH>
                      <TH>Target</TH>
                      <TH>Workspace</TH>
                      <TH>Metadata</TH>
                    </tr>
                  </THead>
                  <tbody>
                    {audit.data.results.map((row) => (
                      <TR key={row.id}>
                        <TD className="whitespace-nowrap text-xs">{dateTime(row.created_at)}</TD>
                        <TD className="text-xs">{row.actor_email || row.actor_identifier || "Anonymous"}</TD>
                        <TD className="text-xs">{row.actor_roles.join(", ") || "—"}</TD>
                        <TD className="font-mono text-xs">{row.action}</TD>
                        <TD>
                          <Badge tone={OUTCOME_TONE[row.outcome] ?? "neutral"}>{row.outcome}</Badge>
                        </TD>
                        <TD className="text-xs">{row.target_type ? `${row.target_type}:${row.target_id}` : "—"}</TD>
                        <TD className="text-xs">{row.workspace_name ?? "—"}</TD>
                        <TD className="max-w-xs truncate font-mono text-xs text-muted-foreground">{JSON.stringify(row.metadata)}</TD>
                      </TR>
                    ))}
                  </tbody>
                </Table>
              </div>
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>
                  Page {audit.data.pagination.page} of {audit.data.pagination.total_pages} ({audit.data.pagination.total} events)
                </span>
                <div className="flex gap-2">
                  <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                    Previous
                  </Button>
                  <Button size="sm" variant="outline" disabled={page >= audit.data.pagination.total_pages} onClick={() => setPage((p) => p + 1)}>
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Users className="size-5" aria-hidden="true" /> Users & Roles
          </CardTitle>
          <CardDescription>Create mentor accounts (admin-only), assign or remove roles, and manage user active status.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form
            className="grid gap-3 rounded-lg border border-border bg-[#faf9f5] p-3 sm:grid-cols-4"
            onSubmit={(e) => {
              e.preventDefault();
              createMentorMutation.mutate();
            }}
          >
            <Input
              aria-label="New mentor email"
              type="email"
              placeholder="Mentor email"
              value={mentorEmail}
              onChange={(e) => setMentorEmail(e.target.value)}
              required
            />
            <Input
              aria-label="New mentor name"
              placeholder="Full name (optional)"
              value={mentorName}
              onChange={(e) => setMentorName(e.target.value)}
            />
            <Input
              aria-label="New mentor password"
              type="password"
              placeholder="Temporary password (8+ chars)"
              minLength={8}
              value={mentorPassword}
              onChange={(e) => setMentorPassword(e.target.value)}
              required
            />
            <Button type="submit" disabled={createMentorMutation.isPending}>
              {createMentorMutation.isPending ? "Creating…" : "Create mentor"}
            </Button>
          </form>
          {users.isLoading ? (
            <LoadingBlock rows={2} />
          ) : users.error ? (
            <ErrorState error={users.error} onRetry={() => users.refetch()} />
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <THead>
                  <tr>
                    <TH>Email</TH>
                    <TH>Roles</TH>
                    <TH>Status</TH>
                    <TH>Actions</TH>
                  </tr>
                </THead>
                <tbody>
                  {(users.data?.results ?? []).map((u) => (
                    <TR key={u.id}>
                      <TD className="text-sm">{u.email}</TD>
                      <TD className="text-xs">
                        {u.roles.map((r) => (
                          <Badge key={r} tone="info" className="mr-1">{r}</Badge>
                        ))}
                      </TD>
                      <TD>
                        <Badge tone={u.is_active ? "success" : "danger"}>{u.is_active ? "Active" : "Deactivated"}</Badge>
                      </TD>
                      <TD className="flex flex-wrap gap-1">
                        {!u.roles.includes("mentor") ? (
                          <Button size="sm" variant="outline" onClick={() => roleMutation.mutate({ userId: u.id, op: "assign", role: "mentor" })}>
                            + Mentor
                          </Button>
                        ) : (
                          <Button size="sm" variant="outline" onClick={() => roleMutation.mutate({ userId: u.id, op: "remove", role: "mentor" })}>
                            - Mentor
                          </Button>
                        )}
                        <Button size="sm" variant="outline" onClick={() => statusMutation.mutate({ userId: u.id, isActive: !u.is_active })}>
                          <ShieldCheck className="mr-1 size-3.5" aria-hidden="true" />
                          {u.is_active ? "Deactivate" : "Activate"}
                        </Button>
                      </TD>
                    </TR>
                  ))}
                </tbody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
