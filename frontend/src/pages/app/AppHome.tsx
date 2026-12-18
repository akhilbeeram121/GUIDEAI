import { ArrowRight, Building2, Plus } from "lucide-react";
import { Link, Navigate } from "react-router";

import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Progress } from "@/components/ui/misc";
import { useBusinesses } from "@/hooks/queries";
import { relative } from "@/lib/format";

const ONBOARDING_LABEL: Record<string, string> = {
  not_started: "Briefing not started",
  in_progress: "Briefing in progress",
  awaiting_review: "Profile ready for review",
  confirmed: "Profile confirmed",
};

export default function AppHome() {
  const { data, isLoading, error, refetch } = useBusinesses();
  if (isLoading) return <LoadingBlock label="Loading your businesses" />;
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  const businesses = data ?? [];
  const remembered = localStorage.getItem("guidai.activeBusiness");
  if (businesses.length === 1 || (remembered && businesses.some((b) => b.id === remembered) && sessionStorage.getItem("guidai.autoOpened") !== "1")) {
    const target = businesses.find((b) => b.id === remembered) ?? businesses[0];
    sessionStorage.setItem("guidai.autoOpened", "1");
    return <Navigate to={target.onboarding_status === "confirmed" ? `/app/b/${target.id}` : `/app/b/${target.id}/onboarding`} replace />;
  }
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
