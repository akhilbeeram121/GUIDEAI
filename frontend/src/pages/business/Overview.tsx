import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { Link } from "react-router";

import { AiAssistantInput } from "@/components/dashboard/AiAssistantInput";
import { AnalysisProgressCard } from "@/components/dashboard/AnalysisProgressCard";
import { FinancialOverviewCard } from "@/components/dashboard/FinancialOverviewCard";
import { QuickAccessModules } from "@/components/dashboard/QuickAccessModules";
import { UpcomingTasksCard } from "@/components/dashboard/UpcomingTasksCard";
import type { OverviewData } from "@/components/dashboard/types";
import { ErrorState, LoadingBlock } from "@/components/common/States";
import { Button } from "@/components/ui/button";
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

  return (
    <div className="space-y-5 sm:space-y-6">
      {/* 1. Personalized Welcome Section */}
      <section aria-labelledby="welcome-heading" className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 id="welcome-heading" className="text-[26px] font-bold tracking-tight text-[#0F172A] sm:text-[32px]">
            {isNewUser ? t("welcome.newUser") : t("welcome.returning", { name: firstName })}
          </h1>
          <p className="mt-1 text-[15px] text-[#64748B] sm:text-base">
            {isNewUser ? t("welcome.newUserSub") : t("welcome.returningSub")}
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

      {/* 2. AI Business Assistant Input */}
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
    </div>
  );
}
