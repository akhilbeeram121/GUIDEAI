import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, Users } from "lucide-react";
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

interface AdminUserItem {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  full_name: string;
  roles: string[];
  is_active: boolean;
  date_joined: string;
  last_login: string | null;
  owned_business_count: number;
  active_mentor_assignments: number;
}

interface UsersResponse {
  results: AdminUserItem[];
  pagination: { page: number; page_size: number; total: number; total_pages: number };
}

export default function AdminUsers() {
  const queryClient = useQueryClient();
  const [q, setQ] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sort, setSort] = useState("-created_at");
  const [page, setPage] = useState(1);

  const params = new URLSearchParams({ page: String(page), page_size: "20", sort });
  if (q.trim()) params.set("q", q.trim());
  if (roleFilter) params.set("role", roleFilter);
  if (statusFilter) params.set("status", statusFilter);

  const users = useQuery({
    queryKey: ["admin", "users", q, roleFilter, statusFilter, sort, page],
    queryFn: () => api<UsersResponse>(`/admin/users/?${params.toString()}`),
  });

  const roleMutation = useMutation({
    mutationFn: ({ userId, op, role }: { userId: string; op: "assign" | "remove"; role: string }) =>
      api(`/admin/users/${userId}/roles/`, { method: "POST", body: { action: op, role } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin"] });
      toast.success("Role updated");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const statusMutation = useMutation({
    mutationFn: ({ userId, isActive }: { userId: string; isActive: boolean }) =>
      api(`/admin/users/${userId}/status/`, { method: "PATCH", body: { is_active: isActive } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin"] });
      toast.success("User status updated");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Administration"
        title="User Management"
        description="Search users, filter by role or status, and manage roles and account activation."
      />

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Users className="size-5" aria-hidden="true" /> Users
          </CardTitle>
          <CardDescription>Only safe account metadata and aggregate counts are shown.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Input
              aria-label="Search users"
              placeholder="Search name or email..."
              value={q}
              onChange={(e) => { setQ(e.target.value); setPage(1); }}
            />
            <select
              aria-label="Filter by role"
              className="rounded-md border border-border bg-background px-3 py-2 text-sm"
              value={roleFilter}
              onChange={(e) => { setRoleFilter(e.target.value); setPage(1); }}
            >
              <option value="">All roles</option>
              <option value="entrepreneur">Entrepreneur</option>
              <option value="mentor">Mentor</option>
              <option value="admin">Admin</option>
            </select>
            <select
              aria-label="Filter by status"
              className="rounded-md border border-border bg-background px-3 py-2 text-sm"
              value={statusFilter}
              onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            >
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </select>
            <select
              aria-label="Sort users"
              className="rounded-md border border-border bg-background px-3 py-2 text-sm"
              value={sort}
              onChange={(e) => { setSort(e.target.value); setPage(1); }}
            >
              <option value="-created_at">Newest joined</option>
              <option value="created_at">Oldest joined</option>
              <option value="-last_login">Recent login</option>
            </select>
          </div>

          {users.isLoading ? (
            <LoadingBlock rows={3} />
          ) : users.error ? (
            <ErrorState error={users.error} onRetry={() => users.refetch()} />
          ) : !users.data?.results.length ? (
            <EmptyState title="No users found" description="Try adjusting your search or filters." />
          ) : (
            <>
              <div className="overflow-x-auto">
                <Table>
                  <caption className="sr-only">Platform users</caption>
                  <THead>
                    <tr>
                      <TH>User</TH>
                      <TH>Roles</TH>
                      <TH>Status</TH>
                      <TH className="text-right">Businesses</TH>
                      <TH className="text-right">Mentor Links</TH>
                      <TH>Last Login</TH>
                      <TH>Actions</TH>
                    </tr>
                  </THead>
                  <tbody>
                    {users.data.results.map((u) => (
                      <TR key={u.id}>
                        <TD>
                          <p className="font-medium text-navy">{u.full_name || u.email}</p>
                          <p className="text-xs text-muted-foreground">{u.email}</p>
                        </TD>
                        <TD>
                          <div className="flex flex-wrap gap-1">
                            {u.roles.map((r) => (
                              <Badge key={r} tone="info">{r}</Badge>
                            ))}
                          </div>
                        </TD>
                        <TD>
                          <Badge tone={u.is_active ? "success" : "danger"}>{u.is_active ? "Active" : "Inactive"}</Badge>
                        </TD>
                        <TD className="text-right">{u.owned_business_count}</TD>
                        <TD className="text-right">{u.active_mentor_assignments}</TD>
                        <TD className="text-xs text-muted-foreground">{u.last_login ? dateTime(u.last_login) : "Never"}</TD>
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
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>
                  Page {users.data.pagination.page} of {users.data.pagination.total_pages} ({users.data.pagination.total} users)
                </span>
                <div className="flex gap-2">
                  <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</Button>
                  <Button size="sm" variant="outline" disabled={page >= users.data.pagination.total_pages} onClick={() => setPage((p) => p + 1)}>Next</Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
