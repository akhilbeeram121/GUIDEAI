import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MailPlus, RefreshCw, ShieldOff, UserCheck, UserPlus, XCircle } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { Callout, EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TD, TH, THead, TR } from "@/components/ui/misc";
import { api, errorMessage } from "@/lib/api";
import { dateTime } from "@/lib/format";

interface MentorRow {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  date_joined: string;
  last_login: string | null;
  active_assignments: number;
}

interface InvitationRow {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  status: "pending" | "accepted" | "expired" | "revoked";
  expires_at: string;
  created_at: string;
  development_setup_url?: string;
}

interface MentorDetail {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  date_joined: string;
  last_login: string | null;
  active_assignment_count: number;
  assignments: {
    access_id: string;
    workspace_id: string;
    business_name: string;
    owner_name: string;
    owner_email: string;
    can_view_profile: boolean;
    can_view_reports: boolean;
    can_view_financials: boolean;
    can_view_tasks: boolean;
    can_comment: boolean;
    granted_at: string;
    status: "active" | "revoked";
  }[];
}

export default function AdminMentors() {
  const queryClient = useQueryClient();
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteFirst, setInviteFirst] = useState("");
  const [inviteLast, setInviteLast] = useState("");
  const [devLink, setDevLink] = useState<string | null>(null);

  const [directEmail, setDirectEmail] = useState("");
  const [directName, setDirectName] = useState("");
  const [directPassword, setDirectPassword] = useState("");

  const [assignMentorId, setAssignMentorId] = useState("");
  const [assignWorkspaceId, setAssignWorkspaceId] = useState("");
  const [assignReason, setAssignReason] = useState("Assigned by admin for business review and recommendations");
  const [assignFinancials, setAssignFinancials] = useState(false);

  const [selectedMentorId, setSelectedMentorId] = useState<string | null>(null);

  const workspaces = useQuery({
    queryKey: ["admin", "mentor-workspaces"],
    queryFn: () => api<{ id: string; name: string; owner_email: string }[]>("/admin/mentors/workspaces/"),
  });

  const mentors = useQuery({
    queryKey: ["admin", "mentors"],
    queryFn: () => api<{ results: MentorRow[] }>("/admin/mentors/"),
  });

  const invitations = useQuery({
    queryKey: ["admin", "mentor-invitations"],
    queryFn: () => api<InvitationRow[]>("/admin/mentors/invitations/"),
  });

  const mentorDetail = useQuery({
    queryKey: ["admin", "mentor-detail", selectedMentorId],
    queryFn: () => api<MentorDetail>(`/admin/mentors/${selectedMentorId}/`),
    enabled: Boolean(selectedMentorId),
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      api<InvitationRow>("/admin/mentors/invite/", {
        method: "POST",
        body: { email: inviteEmail.trim(), first_name: inviteFirst.trim(), last_name: inviteLast.trim() },
      }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "mentor-invitations"] });
      setInviteEmail("");
      setInviteFirst("");
      setInviteLast("");
      setDevLink(res.development_setup_url ?? null);
      toast.success("Mentor invitation created");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const directCreateMutation = useMutation({
    mutationFn: () =>
      api("/admin/mentors/create/", {
        method: "POST",
        body: { email: directEmail.trim(), first_name: directName.trim(), temporary_password: directPassword },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "mentors"] });
      setDirectEmail("");
      setDirectName("");
      setDirectPassword("");
      toast.success("Mentor account created");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const resendMutation = useMutation({
    mutationFn: (id: string) => api<InvitationRow>(`/admin/mentors/invitations/${id}/resend/`, { method: "POST" }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "mentor-invitations"] });
      setDevLink(res.development_setup_url ?? null);
      toast.success("Invitation resent");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const revokeInvMutation = useMutation({
    mutationFn: (id: string) => api(`/admin/mentors/invitations/${id}/revoke/`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "mentor-invitations"] });
      toast.success("Invitation revoked");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const toggleMentorStatus = useMutation({
    mutationFn: ({ id, isActive }: { id: string; isActive: boolean }) =>
      api(`/admin/users/${id}/status/`, { method: "PATCH", body: { is_active: isActive } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "mentors"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "mentor-detail", selectedMentorId] });
      toast.success("Mentor status updated");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const revokeAssignment = useMutation({
    mutationFn: (accessId: string) => api(`/admin/mentors/assignments/${accessId}/revoke/`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "mentors"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "mentor-detail", selectedMentorId] });
      toast.success("Workspace assignment revoked");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const assignMutation = useMutation({
    mutationFn: () =>
      api("/admin/mentors/assignments/", {
        method: "POST",
        body: {
          mentor_id: assignMentorId,
          workspace_id: assignWorkspaceId,
          reason: assignReason.trim(),
          can_view_profile: true,
          can_view_reports: true,
          can_view_financials: assignFinancials,
          can_view_tasks: true,
          can_comment: true,
        },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "mentors"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "mentor-detail", selectedMentorId] });
      setAssignMentorId("");
      setAssignWorkspaceId("");
      toast.success("Mentor assigned to business workspace");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Administration"
        title="Mentor Management"
        description="Invite mentors securely with single-use hashed tokens, manage mentor accounts, and inspect or revoke workspace assignments."
      />

      {devLink ? (
        <Callout tone="warning" title="Development-only setup link (shown once)">
          <p className="font-mono text-xs break-all" data-testid="dev-setup-link">{devLink}</p>
        </Callout>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <MailPlus className="size-4" aria-hidden="true" /> Invite Mentor (Recommended)
            </CardTitle>
            <CardDescription>Generates a single-use 48-hour invitation token so the mentor sets their own password.</CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-3"
              onSubmit={(e) => {
                e.preventDefault();
                inviteMutation.mutate();
              }}
            >
              <Input aria-label="Invite mentor email" type="email" placeholder="mentor@example.com" value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} required />
              <div className="grid gap-2 sm:grid-cols-2">
                <Input aria-label="Mentor first name" placeholder="First name" value={inviteFirst} onChange={(e) => setInviteFirst(e.target.value)} />
                <Input aria-label="Mentor last name" placeholder="Last name" value={inviteLast} onChange={(e) => setInviteLast(e.target.value)} />
              </div>
              <Button type="submit" disabled={inviteMutation.isPending}>
                {inviteMutation.isPending ? "Inviting…" : "Send mentor invitation"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <UserPlus className="size-4" aria-hidden="true" /> Direct Mentor Creation
            </CardTitle>
            <CardDescription>Creates a mentor account with a temporary password (`must_change_password=true`).</CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-3"
              onSubmit={(e) => {
                e.preventDefault();
                directCreateMutation.mutate();
              }}
            >
              <Input aria-label="Direct mentor email" type="email" placeholder="mentor@example.com" value={directEmail} onChange={(e) => setDirectEmail(e.target.value)} required />
              <div className="grid gap-2 sm:grid-cols-2">
                <Input aria-label="Direct mentor name" placeholder="Full name" value={directName} onChange={(e) => setDirectName(e.target.value)} />
                <Input aria-label="Temporary password" type="password" minLength={8} placeholder="Temporary password" value={directPassword} onChange={(e) => setDirectPassword(e.target.value)} required />
              </div>
              <Button type="submit" variant="outline" disabled={directCreateMutation.isPending}>
                {directCreateMutation.isPending ? "Creating…" : "Create mentor account"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>

      {/* Assign Mentor to Workspace */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Assign Mentor to Business Workspace</CardTitle>
          <CardDescription>Admin assigns an active mentor to an entrepreneur's workspace so the mentor can provide suggestions and analysis improvements.</CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4"
            onSubmit={(e) => {
              e.preventDefault();
              assignMutation.mutate();
            }}
          >
            <select
              aria-label="Select mentor"
              className="rounded-md border border-border bg-background px-3 py-2 text-sm"
              value={assignMentorId}
              onChange={(e) => setAssignMentorId(e.target.value)}
              required
            >
              <option value="">Select mentor…</option>
              {(mentors.data?.results ?? []).filter((m) => m.is_active).map((m) => (
                <option key={m.id} value={m.id}>{m.full_name || m.email} ({m.email})</option>
              ))}
            </select>
            <select
              aria-label="Select business workspace"
              className="rounded-md border border-border bg-background px-3 py-2 text-sm"
              value={assignWorkspaceId}
              onChange={(e) => setAssignWorkspaceId(e.target.value)}
              required
            >
              <option value="">Select business workspace…</option>
              {(workspaces.data ?? []).map((w) => (
                <option key={w.id} value={w.id}>{w.name} ({w.owner_email})</option>
              ))}
            </select>
            <Input
              aria-label="Assignment reason"
              placeholder="Reason for assignment"
              value={assignReason}
              onChange={(e) => setAssignReason(e.target.value)}
              required
            />
            <div className="flex items-center justify-between gap-2">
              <label className="flex items-center gap-1.5 text-xs">
                <input type="checkbox" checked={assignFinancials} onChange={(e) => setAssignFinancials(e.target.checked)} />
                Financials
              </label>
              <Button type="submit" disabled={assignMutation.isPending}>
                {assignMutation.isPending ? "Assigning…" : "Assign"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Mentors Table */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <UserCheck className="size-5" aria-hidden="true" /> Mentors
          </CardTitle>
        </CardHeader>
        <CardContent>
          {mentors.isLoading ? (
            <LoadingBlock rows={2} />
          ) : mentors.error ? (
            <ErrorState error={mentors.error} onRetry={() => mentors.refetch()} />
          ) : !mentors.data?.results.length ? (
            <EmptyState title="No mentors yet" description="Invite or create a mentor above." />
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <THead>
                  <tr>
                    <TH>Mentor</TH>
                    <TH>Status</TH>
                    <TH className="text-right">Active Workspaces</TH>
                    <TH>Joined</TH>
                    <TH>Last Login</TH>
                    <TH>Actions</TH>
                  </tr>
                </THead>
                <tbody>
                  {mentors.data.results.map((m) => (
                    <TR key={m.id}>
                      <TD>
                        <p className="font-medium text-navy">{m.full_name || m.email}</p>
                        <p className="text-xs text-muted-foreground">{m.email}</p>
                      </TD>
                      <TD>
                        <Badge tone={m.is_active ? "success" : "danger"}>{m.is_active ? "Active" : "Inactive"}</Badge>
                      </TD>
                      <TD className="text-right">{m.active_assignments}</TD>
                      <TD className="text-xs">{dateTime(m.date_joined)}</TD>
                      <TD className="text-xs text-muted-foreground">{m.last_login ? dateTime(m.last_login) : "Never"}</TD>
                      <TD className="flex flex-wrap gap-1">
                        <Button size="sm" variant="outline" onClick={() => setSelectedMentorId(m.id)}>
                          Details
                        </Button>
                        {m.is_active ? (
                          <ConfirmDialog
                            trigger={
                              <Button size="sm" variant="outline">
                                Deactivate
                              </Button>
                            }
                            title="Deactivate mentor?"
                            description={`Deactivating ${m.email} immediately blocks login and API access.`}
                            confirmLabel="Deactivate"
                            destructive
                            onConfirm={() => toggleMentorStatus.mutate({ id: m.id, isActive: false })}
                          />
                        ) : (
                          <Button size="sm" variant="outline" onClick={() => toggleMentorStatus.mutate({ id: m.id, isActive: true })}>
                            Activate
                          </Button>
                        )}
                      </TD>
                    </TR>
                  ))}
                </tbody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Selected Mentor Detail & Assignments */}
      {selectedMentorId ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Mentor Details & Workspace Assignments</CardTitle>
            <CardDescription>Private business reports, financial records, and conversations are never shown here.</CardDescription>
          </CardHeader>
          <CardContent>
            {mentorDetail.isLoading ? (
              <LoadingBlock rows={2} />
            ) : mentorDetail.error ? (
              <ErrorState error={mentorDetail.error} onRetry={() => mentorDetail.refetch()} />
            ) : mentorDetail.data ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <div>
                    <p className="font-semibold text-navy">{mentorDetail.data.full_name || mentorDetail.data.email}</p>
                    <p className="text-xs text-muted-foreground">{mentorDetail.data.email}</p>
                  </div>
                  <Badge tone={mentorDetail.data.is_active ? "success" : "danger"}>
                    {mentorDetail.data.is_active ? "Active" : "Inactive"} · {mentorDetail.data.active_assignment_count} active
                  </Badge>
                </div>

                {!mentorDetail.data.assignments.length ? (
                  <p className="text-sm text-muted-foreground">No workspace assignments.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <Table>
                      <THead>
                        <tr>
                          <TH>Business</TH>
                          <TH>Owner</TH>
                          <TH>Capabilities</TH>
                          <TH>Status</TH>
                          <TH>Actions</TH>
                        </tr>
                      </THead>
                      <tbody>
                        {mentorDetail.data.assignments.map((a) => (
                          <TR key={a.access_id}>
                            <TD className="font-medium text-navy">{a.business_name}</TD>
                            <TD className="text-xs">{a.owner_email}</TD>
                            <TD className="text-xs">
                              {a.can_view_profile ? "Profile " : ""}
                              {a.can_view_reports ? "Reports " : ""}
                              {a.can_view_financials ? "Financials " : ""}
                              {a.can_view_tasks ? "Tasks " : ""}
                              {a.can_comment ? "Comment" : ""}
                            </TD>
                            <TD>
                              <Badge tone={a.status === "active" ? "success" : "neutral"}>{a.status}</Badge>
                            </TD>
                            <TD>
                              {a.status === "active" ? (
                                <ConfirmDialog
                                  trigger={
                                    <Button size="sm" variant="outline">
                                      <ShieldOff className="mr-1 size-3.5" aria-hidden="true" /> Revoke
                                    </Button>
                                  }
                                  title="Revoke workspace access?"
                                  description={`Revoke ${mentorDetail.data!.email}'s access to ${a.business_name}?`}
                                  confirmLabel="Revoke"
                                  destructive
                                  onConfirm={() => revokeAssignment.mutate(a.access_id)}
                                />
                              ) : null}
                            </TD>
                          </TR>
                        ))}
                      </tbody>
                    </Table>
                  </div>
                )}
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      {/* Invitations */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Mentor Invitations</CardTitle>
        </CardHeader>
        <CardContent>
          {invitations.isLoading ? (
            <LoadingBlock rows={2} />
          ) : !invitations.data?.length ? (
            <EmptyState title="No invitations" description="Sent mentor invitations will appear here." />
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <THead>
                  <tr>
                    <TH>Email</TH>
                    <TH>Status</TH>
                    <TH>Expires</TH>
                    <TH>Actions</TH>
                  </tr>
                </THead>
                <tbody>
                  {invitations.data.map((inv) => (
                    <TR key={inv.id}>
                      <TD className="text-sm">{inv.email}</TD>
                      <TD>
                        <Badge tone={inv.status === "accepted" ? "success" : inv.status === "pending" ? "info" : "neutral"}>
                          {inv.status}
                        </Badge>
                      </TD>
                      <TD className="text-xs">{dateTime(inv.expires_at)}</TD>
                      <TD className="flex flex-wrap gap-1">
                        {inv.status !== "accepted" ? (
                          <Button size="sm" variant="outline" onClick={() => resendMutation.mutate(inv.id)}>
                            <RefreshCw className="mr-1 size-3" aria-hidden="true" /> Resend
                          </Button>
                        ) : null}
                        {inv.status === "pending" ? (
                          <ConfirmDialog
                            trigger={
                              <Button size="sm" variant="outline">
                                <XCircle className="mr-1 size-3" aria-hidden="true" /> Revoke
                              </Button>
                            }
                            title="Revoke invitation?"
                            description={`Revoke the pending mentor invitation for ${inv.email}?`}
                            confirmLabel="Revoke"
                            destructive
                            onConfirm={() => revokeInvMutation.mutate(inv.id)}
                          />
                        ) : null}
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
