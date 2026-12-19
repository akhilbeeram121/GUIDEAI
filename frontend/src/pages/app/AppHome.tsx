import { ArrowRight, Building2, Plus } from "lucide-react";
import { useEffect } from "react";
import { Link, Navigate } from "react-router";

import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Progress } from "@/components/ui/misc";
import { useBusinesses } from "@/hooks/queries";
import { useAuth } from "@/hooks/useAuth";
import { relative } from "@/lib/format";

const ONBOARDING_LABEL: Record<string, string> = {
  not_started: "Briefing not started",
  in_progress: "Briefing in progress",
  awaiting_review: "Profile ready for review",
  confirmed: "Profile confirmed",
};

function AutoOpen({ to }: { to: string }) {
  useEffect(() => {
    sessionStorage.setItem("guidai.autoOpened", "1");
  }, []);
  return <Navigate to={to} replace />;
}

export default function AppHome() {
  const { user } = useAuth();
  const { data, isLoading, error, refetch } = useBusinesses();
  if (user?.roles?.includes("admin")) return <Navigate to="/admin" replace />;
  if (isLoading) return <LoadingBlock label="Loading your businesses" />;
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  const businesses = data ?? [];
  // Open the only business, or once per browser session the last active one (rendering stays free of side effects).
  const remembered = businesses.find((b) => b.id === localStorage.getItem("guidai.activeBusiness"));
  const target = businesses.length === 1 ? businesses[0] : sessionStorage.getItem("guidai.autoOpened") !== "1" ? remembered : undefined;
  if (target) return <AutoOpen to={target.onboarding_status === "confirmed" ? `/app/b/${target.id}` : `/app/b/${target.id}/onboarding`} />;
  return (
    <div>
      <PageHeader
        title="Your businesses"
        description="Each business is an isolated workspace with its own profile, analysis, plan and records."
        actions={
          <Button asChild>
            <Link to="/app/new">
              <Plus /> New business
            </Link>
          </Button>
        }
      />
      {businesses.length === 0 ? (
        <EmptyState
          icon={Building2}
          title="Create your first business workspace"
          description="Start a short conversational briefing. GuidAI builds a structured profile you can review before any analysis runs."
          action={
            <Button asChild variant="accent">
              <Link to="/app/new">
                Start a business briefing <ArrowRight />
              </Link>
            </Button>
          }
        />
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {businesses.map((b) => (
            <li key={b.id}>
              <Card className="h-full p-5 transition hover:border-primary/40 hover:shadow-md">
                <Link to={b.onboarding_status === "confirmed" ? `/app/b/${b.id}` : `/app/b/${b.id}/onboarding`} className="block focus-visible:outline-2 focus-visible:outline-ring">
                  <div className="flex items-start justify-between gap-2">
                    <h2 className="text-lg font-semibold">{b.name}</h2>
                    <Badge tone={b.onboarding_status === "confirmed" ? "success" : "warning"}>{ONBOARDING_LABEL[b.onboarding_status]}</Badge>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {b.short_id} · {b.currency} · {b.timezone} · updated {relative(b.updated_at)}
                  </p>
                  <div className="mt-4">
                    <div className="mb-1 flex justify-between text-xs text-muted-foreground">
                      <span>Profile completeness</span>
                      <span>{Math.round(b.completeness * 100)}%</span>
                    </div>
                    <Progress value={b.completeness * 100} label={`${b.name} profile completeness`} />
                  </div>
                </Link>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
