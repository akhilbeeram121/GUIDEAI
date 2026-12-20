import { useQuery } from "@tanstack/react-query";
import { ArrowRight, CircleAlert, FileText, Map, Sparkles, TriangleAlert } from "lucide-react";
import { Link } from "react-router";

import { AiAssistantInput } from "@/components/dashboard/AiAssistantInput";
import type { ViabilityAssessment } from "@/components/viability/types";
import { AnalysisProgressCard } from "@/components/dashboard/AnalysisProgressCard";
import { FinancialOverviewCard } from "@/components/dashboard/FinancialOverviewCard";
import { QuickAccessModules } from "@/components/dashboard/QuickAccessModules";
import { UpcomingTasksCard } from "@/components/dashboard/UpcomingTasksCard";
import type { OverviewData } from "@/components/dashboard/types";
import { Callout, ErrorState, LoadingBlock } from "@/components/common/States";
import { ReportStatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { keys } from "@/hooks/queries";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/lib/api";
import { useLocale } from "@/lib/i18n";
import { useBusinessContext } from "./BusinessLayout";

export default function Overview() {
  const { business } = useBusinessContext();
  const { user } = useAuth();
  const { t } = useLocale();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: keys.overview(business.id),
    queryFn: () => api<OverviewData>(`/businesses/${business.id}/overview/`),
  });
  const viability = useQuery({
    queryKey: keys.viabilityLatest(business.id),
    queryFn: () => api<ViabilityAssessment>(`/businesses/${business.id}/viability/latest/`),
    retry: false,
  });

  if (isLoading) return <LoadingBlock label="Loading dashboard" />;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;

  const firstName =
    data.user?.first_name ||
    (user?.full_name || user?.email || "").split(" ")[0] ||
    "there";

  const onboardingStatus = data.onboarding?.status ?? business.onboarding_status;
  const completedFields = data.onboarding?.completed_fields ?? 0;
  const totalFields = data.onboarding?.total_fields ?? 0;
  const isNewUser = onboardingStatus === "not_started" && completedFields === 0;
  const isProfileIncomplete = onboardingStatus !== "confirmed";
  const profile = data.profile_version?.data;
  const activity = profile?.classification?.activity;
  const location = profile?.location;
  const base = `/app/b/${business.id}`;
  const STAGE_LABELS: Record<string, string> = {
    idea: "Idea",
    pre_launch: "Pre-launch",
    new: "New",
    existing: "Existing",
    expanding: "Expanding",
  };
  const contextLine = profile
    ? [
        activity?.detail ?? activity?.primary,
        [location?.city, location?.state].filter(Boolean).join(", "),
        STAGE_LABELS[profile.stage],
        data.profile_version?.revision ? `Profile v${data.profile_version.revision}` : null,
      ]
        .filter(Boolean)
        .join(" · ")
    : null;

  return (
    <div className="space-y-5 sm:space-y-6">
      {/* 1. Personalized Welcome Section */}
      <section aria-labelledby="welcome-heading" className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 id="welcome-heading" className="text-[26px] font-bold tracking-tight text-[#0F172A] sm:text-[32px]">
            {isNewUser ? t("welcome.newUser") : t("welcome.returning", { name: firstName })}
          </h1>
          <p className="mt-1 text-[15px] text-[#64748B] sm:text-base">
            {isNewUser ? t("welcome.newUserSub") : contextLine || t("welcome.returningSub")}
          </p>
        </div>

        {isNewUser ? (
          <Button asChild size="sm" className="h-9 rounded-lg bg-[#091A36] px-4 text-white hover:bg-[#172F57]">
            <Link to={`/app/b/${business.id}/onboarding`}>
              {t("welcome.startSetup")} <ArrowRight className="size-4" aria-hidden="true" />
            </Link>
          </Button>
        ) : isProfileIncomplete && totalFields > 0 ? (
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[#E2E8F0] bg-white px-3.5 py-2 text-xs shadow-2xs">
            <span className="font-medium text-[#64748B]">
              {t("welcome.fieldsCompleted", { completed: completedFields, total: totalFields })}
            </span>
            <Link
              to={`/app/b/${business.id}/onboarding`}
              className="inline-flex items-center gap-1 font-semibold text-[#091A36] hover:underline"
            >
              {t("welcome.resumeSetup")} <ArrowRight className="size-3.5" aria-hidden="true" />
            </Link>
          </div>
        ) : null}
      </section>

      {/* 1b. Continue where you left off */}
      {isProfileIncomplete && !isNewUser && totalFields > 0 ? (
        <Card className="rounded-[12px] border-[#C8DCFF] bg-[#F6F9FF] px-5 py-3.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-semibold text-[#101828]">Continue where you left off — Complete your business profile</p>
              <p className="text-xs text-[#667085]">{completedFields} of {totalFields} required details completed.</p>
            </div>
            <Button asChild size="sm" className="bg-[#155EEF] text-white hover:bg-[#124BCC]">
              <Link to={`${base}/onboarding`}>
                Continue setup <ArrowRight className="size-3.5" aria-hidden="true" />
              </Link>
            </Button>
          </div>
        </Card>
      ) : data.latest_run && ["queued", "running"].includes(data.latest_run.status) ? (
        <Card className="rounded-[12px] border-[#C8DCFF] bg-[#F6F9FF] px-5 py-3.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-semibold text-[#101828]">Continue where you left off — Your business analysis is in progress</p>
              <p className="text-xs text-[#667085]">
                {data.analysis_progress
                  ? `${data.analysis_progress.completed_count} of ${data.analysis_progress.total_count} modules completed.`
                  : "Analysis running in background."}
              </p>
            </div>
            <Button asChild size="sm" className="bg-[#155EEF] text-white hover:bg-[#124BCC]">
              <Link to={`${base}/analysis/${data.latest_run.id}`}>
                View progress <ArrowRight className="size-3.5" aria-hidden="true" />
              </Link>
            </Button>
          </div>
        </Card>
      ) : null}

      {/* 2. Unconfirmed Profile Notice (from classic Overview) */}
      {isProfileIncomplete && !isNewUser ? (
        <Callout tone="warning" title="Your business profile is not confirmed yet">
          <p className="text-sm">Analysis uses a confirmed profile version so that recommendations stay traceable.</p>
          <div className="mt-2.5 flex flex-wrap gap-2">
            <Button asChild size="sm">
              <Link to={`${base}/onboarding`}>Continue briefing</Link>
            </Button>
            <Button asChild size="sm" variant="outline">
              <Link to={`${base}/profile`}>Review profile</Link>
            </Button>
          </div>
        </Callout>
      ) : null}

      {/* 3. AI Business Assistant Input */}
      <AiAssistantInput
        businessId={business.id}
        onboardingStatus={onboardingStatus}
        highlight={isNewUser}
      />

      {/* 3. Quick Access Business Modules */}
      <QuickAccessModules businessId={business.id} />

      {/* 4. Main Dashboard Grid (54% / 46% on desktop, mobile order: Progress -> Tasks -> Financials) */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[54fr_46fr] lg:items-stretch lg:gap-6">
        <div className="order-2 flex flex-col lg:order-1">
          <FinancialOverviewCard
            businessId={business.id}
            data={data.financial_overview}
            currency={business.currency}
          />
        </div>

        <div className="order-1 flex flex-col gap-5 lg:order-2 lg:gap-6">
          <AnalysisProgressCard
            businessId={business.id}
            data={data.analysis_progress}
            latestReportId={data.latest_report?.id}
          />
          <UpcomingTasksCard
            businessId={business.id}
            data={data.upcoming_tasks}
            timezone={business.timezone}
          />
        </div>
      </div>

      {/* 4b. Compact Business Viability Summary */}
      {viability.data ? (
        <Card className="rounded-[14px] border-[#E4E9F2] bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-4">
              <div className="grid size-14 shrink-0 place-items-center rounded-xl bg-[#EDF5FF] text-xl font-bold text-[#0B1B45]">
                {viability.data.overall_score !== null ? Math.round(viability.data.overall_score) : "—"}
              </div>
              <div>
                <p className="text-xs font-semibold tracking-wider text-[#667085] uppercase">Business Viability</p>
                <p className="text-base font-semibold text-[#0B1B45]">
                  {viability.data.classification}
                  {viability.data.decision === "yes"
                    ? " · YES — Proceed"
                    : viability.data.decision === "no"
                      ? " · NO — Revise plan"
                      : " · Decision pending"}
                </p>
                {viability.data.is_outdated ? (
                  <p className="text-xs text-[#D97706]">Business details changed since last analysis.</p>
                ) : null}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button asChild size="sm" variant="outline">
                <Link to={`${base}/analysis/${viability.data.analysis_id}`}>View viability dashboard</Link>
              </Button>
              {viability.data.report_id ? (
                <Button asChild size="sm" className="bg-[#155EEF] text-white hover:bg-[#124BCC]">
                  <Link to={`${base}/reports/${viability.data.report_id}`}>View report</Link>
                </Button>
              ) : null}
            </div>
          </div>
        </Card>
      ) : null}

      {/* 5. Key Insights, Risks & Latest Report / Roadmap Snapshot */}
      {(data.insights?.length > 0 || data.risks?.length > 0 || data.latest_report || data.roadmap) ? (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2 lg:gap-6">
          {data.insights?.length > 0 ? (
            <Card className="rounded-[14px] border-[#E4E9F2] bg-white">
              <CardHeader className="flex flex-row items-center justify-between pb-3">
                <CardTitle className="flex items-center gap-2 text-base font-semibold text-[#101828]">
                  <Sparkles className="size-4 text-[#155EEF]" aria-hidden="true" />
                  Key Insights
                </CardTitle>
                <Link to={`${base}/market`} className="text-xs font-medium text-[#155EEF] hover:underline">
                  View market
                </Link>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {data.insights.slice(0, 4).map((item, idx) => (
                  <div key={idx} className="flex items-start gap-2.5 rounded-lg border border-[#E4E9F2] bg-[#F6F9FF] px-3 py-2.5 text-sm text-[#475467]">
                    <CircleAlert className="mt-0.5 size-4 shrink-0 text-[#155EEF]" aria-hidden="true" />
                    <div className="min-w-0">
                      {item.label ? <span className="mr-1.5 font-semibold text-[#101828]">{item.label}:</span> : null}
                      <span>{item.text}</span>
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          ) : null}

          {data.risks?.length > 0 ? (
            <Card className="rounded-[14px] border-[#E4E9F2] bg-white">
              <CardHeader className="flex flex-row items-center justify-between pb-3">
                <CardTitle className="flex items-center gap-2 text-base font-semibold text-[#101828]">
                  <TriangleAlert className="size-4 text-[#F59E0B]" aria-hidden="true" />
                  Risks & Compliance Alerts
                </CardTitle>
                <Link to={`${base}/requirements`} className="text-xs font-medium text-[#155EEF] hover:underline">
                  View requirements
                </Link>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {data.risks.slice(0, 4).map((risk, idx) => (
                  <div key={idx} className="flex items-start gap-2.5 rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2.5 text-sm text-[#78350F]">
                    <TriangleAlert className="mt-0.5 size-4 shrink-0 text-[#D97706]" aria-hidden="true" />
                    <span>{risk.text}</span>
                  </div>
                ))}
              </CardContent>
            </Card>
          ) : null}

          {(data.latest_report || data.roadmap) ? (
            <Card className="rounded-[14px] border-[#E4E9F2] bg-white lg:col-span-2">
              <CardContent className="flex flex-wrap items-center justify-between gap-4 py-4">
                {data.latest_report ? (
                  <div className="flex items-center gap-3">
                    <div className="grid size-9 place-items-center rounded-lg bg-[#EDF5FF] text-[#155EEF]">
                      <FileText className="size-4" aria-hidden="true" />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-[#101828]">
                          Latest Report v{data.latest_report.version}
                        </span>
                        <ReportStatusBadge status={data.latest_report.status} />
                      </div>
                      <Link to={`${base}/reports/${data.latest_report.id}`} className="text-xs font-medium text-[#155EEF] hover:underline">
                        Open full report →
                      </Link>
                    </div>
                  </div>
                ) : null}

                {data.roadmap ? (
                  <div className="flex items-center gap-3">
                    <div className="grid size-9 place-items-center rounded-lg bg-[#EDF5FF] text-[#155EEF]">
                      <Map className="size-4" aria-hidden="true" />
                    </div>
                    <div>
                      <div className="text-sm font-semibold text-[#101828]">
                        Roadmap v{data.roadmap.version} · Day {data.roadmap.day}
                      </div>
                      <Link to={`${base}/roadmap`} className="text-xs font-medium text-[#155EEF] hover:underline">
                        Open execution roadmap →
                      </Link>
                    </div>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
