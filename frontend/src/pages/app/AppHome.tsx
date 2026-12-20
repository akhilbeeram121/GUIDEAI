import { ArrowRight, Plus } from "lucide-react";
import { useEffect } from "react";
import { Link, Navigate } from "react-router";

import { ErrorState } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Progress, Skeleton } from "@/components/ui/misc";
import { useBusinesses } from "@/hooks/queries";
import { useAuth } from "@/hooks/useAuth";
import { relative } from "@/lib/format";

const ONBOARDING_LABEL: Record<string, string> = {
  not_started: "Briefing not started",
  in_progress: "Briefing in progress",
  awaiting_review: "Profile ready for review",
  confirmed: "Profile confirmed",
};

const HOW_IT_WORKS_STEPS = [
  {
    number: "01",
    title: "Share your idea",
    description: "Answer a few questions.",
  },
  {
    number: "02",
    title: "Review your profile",
    description: "Check and edit the details.",
  },
  {
    number: "03",
    title: "Run your analysis",
    description: "Explore your market and costs.",
  },
] as const;

function AutoOpen({ to }: { to: string }) {
  useEffect(() => {
    sessionStorage.setItem("guidai.autoOpened", "1");
  }, []);
  return <Navigate to={to} replace />;
}

function BusinessesSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading your businesses">
      <div className="space-y-2">
        <Skeleton className="h-9 w-56" />
        <Skeleton className="h-5 w-80" />
      </div>
      <Skeleton className="h-[280px] w-full rounded-[18px]" />
    </div>
  );
}

export default function AppHome() {
  const { user } = useAuth();
  const { data, isLoading, error, refetch } = useBusinesses();

  if (user?.roles?.includes("admin")) return <Navigate to="/admin" replace />;
  if (isLoading) return <BusinessesSkeleton />;
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;

  const businesses = data ?? [];
  const remembered = businesses.find((b) => b.id === localStorage.getItem("guidai.activeBusiness"));
  const target =
    businesses.length === 1
      ? businesses[0]
      : sessionStorage.getItem("guidai.autoOpened") !== "1"
        ? remembered
        : undefined;
  if (target) {
    return <AutoOpen to={target.onboarding_status === "confirmed" ? `/app/b/${target.id}` : `/app/b/${target.id}/onboarding`} />;
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-[30px] leading-tight font-bold tracking-tight text-[#101828]">Your businesses</h1>
          <p className="mt-1.5 text-[15px] text-[#667085]">Manage your business profiles, plans and reports.</p>
        </div>
        {businesses.length > 0 ? (
          <Button asChild className="h-10 rounded-[10px] bg-[#155EEF] px-4 text-sm font-semibold text-white hover:bg-[#124BCC]">
            <Link to="/app/new">
              <Plus className="size-4" /> New business
            </Link>
          </Button>
        ) : null}
      </div>

      {businesses.length === 0 ? (
        <>
          <section
            aria-labelledby="onboarding-banner-heading"
            className="grid min-h-[280px] w-full grid-cols-1 overflow-hidden rounded-[18px] border border-[#C8DCFF] bg-[#EDF5FF] lg:grid-cols-[45%_55%]"
          >
            <div className="flex flex-col justify-center p-6 sm:p-8 lg:p-10">
              <span className="text-[12px] font-semibold tracking-[0.08em] text-[#155EEF] uppercase">GET STARTED</span>
              <h2 id="onboarding-banner-heading" className="mt-2 text-2xl font-bold tracking-tight text-[#101828] sm:text-[28px]">
                Create your first business
              </h2>
              <p className="mt-2.5 max-w-md text-[15px] leading-relaxed text-[#475467]">
                Tell GuidAI what you do and where you work. Review your profile before running an analysis.
              </p>
              <div className="mt-6">
                <Link
                  to="/app/new"
                  className="inline-flex h-[46px] w-full items-center justify-center gap-2 rounded-[10px] bg-[#155EEF] px-[22px] text-[15px] font-semibold text-white transition-colors duration-150 hover:bg-[#124BCC] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#155EEF] sm:w-auto"
                >
                  <span>Start business briefing</span>
                  <ArrowRight className="size-4" aria-hidden="true" />
                </Link>
              </div>
            </div>

            <div className="flex items-end justify-end px-4 pt-2 lg:px-6 lg:pt-4">
              <img
                src="/assets/illustrations/business-onboarding.png"
                alt="Cafe storefront illustration"
                className="max-h-[260px] w-auto object-contain object-right-bottom select-none"
              />
            </div>
          </section>

          <section aria-labelledby="how-it-works-heading" className="pt-2">
            <h2 id="how-it-works-heading" className="text-lg font-semibold text-[#101828]">
              How it works
            </h2>
            <div className="mt-5 grid grid-cols-1 gap-6 md:grid-cols-3 md:gap-0 md:divide-x md:divide-[#E4E9F2]">
              {HOW_IT_WORKS_STEPS.map((step, index) => (
                <div
                  key={step.number}
                  className={index === 0 ? "md:pr-8" : index === 1 ? "md:px-8" : "md:pl-8"}
                >
                  <div className="flex size-[42px] items-center justify-center rounded-full bg-[#EDF5FF] text-sm font-semibold text-[#155EEF]">
                    {step.number}
                  </div>
                  <h3 className="mt-3.5 text-[16px] font-semibold text-[#101828]">{step.title}</h3>
                  <p className="mt-1 text-[14px] text-[#667085]">{step.description}</p>
                </div>
              ))}
            </div>
          </section>
        </>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {businesses.map((b) => {
            const workspacePath = b.onboarding_status === "confirmed" ? `/app/b/${b.id}` : `/app/b/${b.id}/onboarding`;
            return (
              <li key={b.id}>
                <Card className="flex h-full flex-col justify-between rounded-[14px] border-[#E4E9F2] bg-white p-5 transition hover:border-[#155EEF]/40 hover:shadow-sm">
                  <Link to={workspacePath} className="block focus-visible:outline-2 focus-visible:outline-[#155EEF]">
                    <div className="flex items-start justify-between gap-2">
                      <h2 className="text-lg font-semibold text-[#101828]">{b.name}</h2>
                      <Badge tone={b.onboarding_status === "confirmed" ? "success" : "warning"}>
                        {ONBOARDING_LABEL[b.onboarding_status] ?? b.onboarding_status}
                      </Badge>
                    </div>
                    <p className="mt-1.5 text-xs text-[#667085]">
                      {[b.location, b.short_id, b.currency].filter(Boolean).join(" · ")}
                      {` · updated ${relative(b.updated_at)}`}
                    </p>
                    <div className="mt-4">
                      <div className="mb-1 flex justify-between text-xs text-[#667085]">
                        <span>Profile completeness</span>
                        <span>{Math.round(b.completeness * 100)}%</span>
                      </div>
                      <Progress value={b.completeness * 100} label={`${b.name} profile completeness`} />
                    </div>
                  </Link>
                  <div className="mt-4 flex items-center justify-between border-t border-[#E4E9F2] pt-3">
                    <Link
                      to={workspacePath}
                      className="inline-flex items-center gap-1 text-sm font-medium text-[#155EEF] hover:text-[#124BCC]"
                    >
                      Open Workspace <ArrowRight className="size-3.5" aria-hidden="true" />
                    </Link>
                    <Link
                      to={`/app/b/${b.id}/settings`}
                      className="text-xs font-medium text-[#667085] hover:text-[#101828]"
                    >
                      Settings
                    </Link>
                  </div>
                </Card>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
