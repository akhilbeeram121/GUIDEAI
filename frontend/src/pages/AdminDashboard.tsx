import { useQuery } from "@tanstack/react-query";
import { Activity, Building2, CheckCircle2, ShieldAlert, UserCheck, Users, XCircle } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TD, TH, THead, TR } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { dateTime } from "@/lib/format";

interface SummaryResponse {
  users: {
    total: number;
    entrepreneurs: number;
    mentors: number;
    admins: number;
    active: number;
    inactive: number;
    new_today: number;
    new_last_7_days: number;
    new_last_30_days: number;
  };
  businesses: { total: number; created_last_7_days: number; created_last_30_days: number };
  analyses: { total: number; completed: number; partial: number; failed: number; needs_input: number; last_7_days: number };
  reports: { total: number; generated_last_7_days: number; generated_last_30_days: number };
  mentor_access: { active_assignments: number; revoked_assignments: number; mentors_without_assignments: number };
  security: {
    successful_logins_last_24_hours: number;
    failed_logins_last_24_hours: number;
    denied_actions_last_24_hours: number;
    rate_limits_last_24_hours: number;
    audit_events_last_24_hours: number;
  };
  role_distribution_rule: string;
  role_distribution: { role: string; count: number }[];
  recent_activity: {
    id: string;
    action: string;
    outcome: "success" | "denied" | "failed";
    actor_email: string;
    target_type: string;
    target_id: string;
    workspace_name: string | null;
    created_at: string;
  }[];
  generated_at: string;
}

interface TrendsResponse {
  period: string;
  user_growth: { date: string; new_users: number; entrepreneurs: number; mentors: number; cumulative_users: number }[];
  business_growth: { date: string; new_businesses: number; cumulative_businesses: number }[];
  analysis_activity: { date: string; completed: number; partial: number; failed: number }[];
  security_activity: { date: string; successful_logins: number; failed_logins: number; denied_actions: number; rate_limits: number }[];
}

const OUTCOME_TONE: Record<string, "success" | "warning" | "danger"> = {
  success: "success",
  denied: "danger",
  failed: "warning",
};

export default function AdminDashboard() {
  const [period, setPeriod] = useState<"7d" | "30d" | "90d">("30d");

  const summary = useQuery({
    queryKey: ["admin", "dashboard", "summary"],
    queryFn: () => api<SummaryResponse>("/admin/dashboard/summary/"),
  });

  const trends = useQuery({
    queryKey: ["admin", "dashboard", "trends", period],
    queryFn: () => api<TrendsResponse>(`/admin/dashboard/trends/?period=${period}`),
  });

  const s = summary.data;
  const analysisBarData = s
    ? [
        { status: "Completed", count: s.analyses.completed },
        { status: "Partial", count: s.analyses.partial },
        { status: "Failed", count: s.analyses.failed },
        { status: "Needs input", count: s.analyses.needs_input },
      ]
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Platform Administration"
        title="Admin Dashboard"
        description="Aggregate platform health, user & mentor activity, and security monitoring. Private business plans and financial records are never exposed."
        actions={
          <div className="flex flex-wrap gap-2">
            {(["7d", "30d", "90d"] as const).map((p) => (
              <Button
                key={p}
                size="sm"
                variant={period === p ? "default" : "outline"}
                onClick={() => setPeriod(p)}
                aria-pressed={period === p}
              >
                {p === "7d" ? "7 days" : p === "30d" ? "30 days" : "90 days"}
              </Button>
            ))}
          </div>
        }
      />

      {summary.isLoading ? (
        <LoadingBlock rows={3} />
      ) : summary.error ? (
        <ErrorState error={summary.error} onRetry={() => summary.refetch()} />
      ) : s ? (
        <>
          {/* Summary Cards */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5" aria-label="Platform summary metrics">
            <Card className="p-4" data-stat="total-users">
              <p className="text-xs text-muted-foreground">Total users</p>
              <p className="mt-1 text-2xl font-bold text-navy">{s.users.total}</p>
              <p className="text-xs text-muted-foreground">+{s.users.new_last_7_days} last 7d</p>
            </Card>
            <Card className="p-4" data-stat="entrepreneurs">
              <p className="text-xs text-muted-foreground">Entrepreneurs</p>
              <p className="mt-1 text-2xl font-bold text-navy">{s.users.entrepreneurs}</p>
              <p className="text-xs text-muted-foreground">Primary role</p>
            </Card>
            <Card className="p-4" data-stat="mentors">
              <p className="text-xs text-muted-foreground">Mentors</p>
              <p className="mt-1 text-2xl font-bold text-navy">{s.users.mentors}</p>
              <p className="text-xs text-muted-foreground">{s.mentor_access.mentors_without_assignments} unassigned</p>
            </Card>
            <Card className="p-4" data-stat="active-users">
              <p className="text-xs text-muted-foreground">Active users</p>
              <p className="mt-1 text-2xl font-bold text-navy">{s.users.active}</p>
              <p className="text-xs text-muted-foreground">{s.users.inactive} inactive</p>
            </Card>
            <Card className="p-4" data-stat="total-businesses">
              <p className="text-xs text-muted-foreground">Total businesses</p>
              <p className="mt-1 text-2xl font-bold text-navy">{s.businesses.total}</p>
              <p className="text-xs text-muted-foreground">+{s.businesses.created_last_7_days} last 7d</p>
            </Card>
            <Card className="p-4" data-stat="analyses-completed">
              <p className="text-xs text-muted-foreground">Analyses completed</p>
              <p className="mt-1 flex items-center gap-1.5 text-2xl font-bold text-navy">
                <CheckCircle2 className="size-5 text-emerald-600" aria-hidden="true" />
                {s.analyses.completed}
              </p>
              <p className="text-xs text-muted-foreground">of {s.analyses.total} total</p>
            </Card>
            <Card className="p-4" data-stat="analyses-failed">
              <p className="text-xs text-muted-foreground">Analyses failed</p>
              <p className="mt-1 flex items-center gap-1.5 text-2xl font-bold text-navy">
                <XCircle className="size-5 text-rose-600" aria-hidden="true" />
                {s.analyses.failed}
              </p>
              <p className="text-xs text-muted-foreground">{s.analyses.partial} partial</p>
            </Card>
            <Card className="p-4" data-stat="active-assignments">
              <p className="text-xs text-muted-foreground">Active mentor assignments</p>
              <p className="mt-1 flex items-center gap-1.5 text-2xl font-bold text-navy">
                <UserCheck className="size-5 text-primary" aria-hidden="true" />
                {s.mentor_access.active_assignments}
              </p>
              <p className="text-xs text-muted-foreground">{s.mentor_access.revoked_assignments} revoked</p>
            </Card>
            <Card className="p-4" data-stat="failed-logins">
              <p className="text-xs text-muted-foreground">Failed logins (24h)</p>
              <p className="mt-1 text-2xl font-bold text-navy">{s.security.failed_logins_last_24_hours}</p>
              <p className="text-xs text-muted-foreground">{s.security.successful_logins_last_24_hours} succeeded</p>
            </Card>
            <Card className="p-4" data-stat="denied-actions">
              <p className="text-xs text-muted-foreground">Denied actions (24h)</p>
              <p className="mt-1 flex items-center gap-1.5 text-2xl font-bold text-navy">
                <ShieldAlert className="size-5 text-amber-600" aria-hidden="true" />
                {s.security.denied_actions_last_24_hours}
              </p>
              <p className="text-xs text-muted-foreground">{s.security.rate_limits_last_24_hours} rate-limited</p>
            </Card>
          </div>

          {/* Charts */}
          {trends.isLoading ? (
            <LoadingBlock rows={3} />
          ) : trends.error ? (
            <ErrorState error={trends.error} onRetry={() => trends.refetch()} />
          ) : trends.data ? (
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Users className="size-4" aria-hidden="true" /> User Growth ({period})
                  </CardTitle>
                  <CardDescription>Daily new registrations and cumulative user count.</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="h-64 w-full" role="img" aria-label="User growth line chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={trends.data.user_growth}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e5e3dc" />
                        <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
                        <Tooltip />
                        <Legend />
                        <Line type="monotone" dataKey="new_users" name="New users" stroke="#0078ff" strokeWidth={2} dot={false} />
                        <Line type="monotone" dataKey="cumulative_users" name="Cumulative" stroke="#ff8a00" strokeWidth={2} dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Role Distribution</CardTitle>
                  <CardDescription>{s.role_distribution_rule}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="h-52 w-full" role="img" aria-label="Role distribution bar chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={s.role_distribution}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e5e3dc" />
                        <XAxis dataKey="role" tick={{ fontSize: 12 }} />
                        <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
                        <Tooltip />
                        <Bar dataKey="count" name="Users" fill="#0b1f3a" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="flex flex-wrap gap-2 text-xs">
                    {s.role_distribution.map((r) => (
                      <Badge key={r.role} tone="info">{r.role}: {r.count}</Badge>
                    ))}
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Building2 className="size-4" aria-hidden="true" /> Business Growth ({period})
                  </CardTitle>
                  <CardDescription>Daily workspaces created and cumulative total.</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="h-64 w-full" role="img" aria-label="Business growth line chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={trends.data.business_growth}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e5e3dc" />
                        <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
                        <Tooltip />
                        <Legend />
                        <Line type="monotone" dataKey="new_businesses" name="New businesses" stroke="#0078ff" strokeWidth={2} dot={false} />
                        <Line type="monotone" dataKey="cumulative_businesses" name="Cumulative" stroke="#16a34a" strokeWidth={2} dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Analysis Status</CardTitle>
                  <CardDescription>Completed, partial, failed, and needs-input analysis runs.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="h-52 w-full" role="img" aria-label="Analysis status bar chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={analysisBarData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e5e3dc" />
                        <XAxis dataKey="status" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
                        <Tooltip />
                        <Bar dataKey="count" name="Runs" fill="#0078ff" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="flex flex-wrap gap-2 text-xs">
                    {analysisBarData.map((a) => (
                      <Badge key={a.status} tone="neutral">{a.status}: {a.count}</Badge>
                    ))}
                  </div>
                </CardContent>
              </Card>

              <Card className="lg:col-span-2">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <ShieldAlert className="size-4" aria-hidden="true" /> Security Activity ({period})
                  </CardTitle>
                  <CardDescription>Daily successful logins, failed logins, denied actions, and rate-limit events.</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="h-64 w-full" role="img" aria-label="Security activity bar chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={trends.data.security_activity}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e5e3dc" />
                        <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
                        <Tooltip />
                        <Legend />
                        <Bar dataKey="successful_logins" name="Successful logins" fill="#16a34a" />
                        <Bar dataKey="failed_logins" name="Failed logins" fill="#f59e0b" />
                        <Bar dataKey="denied_actions" name="Denied actions" fill="#dc2626" />
                        <Bar dataKey="rate_limits" name="Rate limits" fill="#6366f1" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </CardContent>
              </Card>
            </div>
          ) : null}

          {/* Recent Activity & Quick Actions */}
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Activity className="size-4" aria-hidden="true" /> Recent Security & Admin Activity
                </CardTitle>
              </CardHeader>
              <CardContent>
                {!s.recent_activity.length ? (
                  <EmptyState title="No recent audit events" description="Audit events will appear here as actions occur." />
                ) : (
                  <div className="overflow-x-auto">
                    <Table>
                      <caption className="sr-only">Recent security activity</caption>
                      <THead>
                        <tr>
                          <TH>Time</TH>
                          <TH>Actor</TH>
                          <TH>Action</TH>
                          <TH>Outcome</TH>
                        </tr>
                      </THead>
                      <tbody>
                        {s.recent_activity.map((ev) => (
                          <TR key={ev.id}>
                            <TD className="whitespace-nowrap text-xs">{dateTime(ev.created_at)}</TD>
                            <TD className="text-xs">{ev.actor_email || "Anonymous"}</TD>
                            <TD className="font-mono text-xs">{ev.action}</TD>
                            <TD>
                              <Badge tone={OUTCOME_TONE[ev.outcome] ?? "neutral"}>{ev.outcome}</Badge>
                            </TD>
                          </TR>
                        ))}
                      </tbody>
                    </Table>
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Quick Actions</CardTitle>
                <CardDescription>Admin governance workflows</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-2">
                <Button asChild variant="outline" className="justify-start">
                  <Link to="/admin/mentors">Manage & invite mentors</Link>
                </Button>
                <Button asChild variant="outline" className="justify-start">
                  <Link to="/admin/users">Manage users & roles</Link>
                </Button>
                <Button asChild variant="outline" className="justify-start">
                  <Link to="/admin/audit-logs">Inspect full audit logs</Link>
                </Button>
              </CardContent>
            </Card>
          </div>
        </>
      ) : null}
    </div>
  );
}
