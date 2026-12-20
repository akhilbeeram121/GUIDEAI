import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/format";
import { useLocale } from "@/lib/i18n";
import type { AnalysisProgressData } from "./types";

const DEFAULT_MODULES = [
  { key: "business_profile", label: "Business profile", route: "profile", completed: false },
  { key: "market_research", label: "Market research", route: "market", completed: false },
  { key: "competitor_analysis", label: "Competitor analysis", route: "competitors", completed: false },
  { key: "financial_analysis", label: "Financial analysis", route: "financials", completed: false },
  { key: "compliance_review", label: "Compliance review", route: "requirements", completed: false },
  { key: "growth_strategy", label: "Growth strategy", route: "roadmap", completed: false },
];

export function AnalysisProgressCard({
  businessId,
  data,
  latestReportId,
}: {
  businessId: string;
  data?: AnalysisProgressData;
  latestReportId?: string | null;
}) {
  const { t } = useLocale();
  const modules = data?.modules ?? DEFAULT_MODULES;
  const completedCount = data?.completed_count ?? 0;
  const totalCount = data?.total_count ?? 6;
  const allComplete = Boolean(data?.all_complete);
  const nextModule = data?.next_module ?? modules.find((m) => !m.completed) ?? null;

  return (
    <section
      aria-labelledby="analysis-progress-heading"
      className="rounded-2xl border border-[#E2E8F0] bg-white p-5 shadow-2xs sm:p-6"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 id="analysis-progress-heading" className="text-[20px] font-semibold tracking-tight text-[#0F172A]">
          {t("progress.title")}
        </h2>
        <span className="text-sm font-medium text-[#64748B]">
          {t("progress.ofComplete", { completed: completedCount, total: totalCount })}
        </span>
      </div>

      <div
        className="mt-4 grid grid-cols-6 gap-1.5"
        role="progressbar"
        aria-valuenow={data?.percent ?? 0}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={t("progress.ofComplete", { completed: completedCount, total: totalCount })}
      >
        {modules.map((mod) => (
          <div
            key={mod.key}
            title={mod.label}
            className={cn(
              "h-2 rounded-full transition-colors duration-200",
              mod.completed ? "bg-[#16A34A]" : "bg-[#E2E8F0]",
            )}
          />
        ))}
      </div>

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
        {allComplete ? (
          <>
            <p className="text-sm font-medium text-[#0F172A]">{t("progress.allComplete")}</p>
            <Button asChild size="sm" className="h-9 rounded-lg bg-[#091A36] px-4 text-white hover:bg-[#172F57]">
              <Link to={latestReportId ? `/app/b/${businessId}/reports/${latestReportId}` : `/app/b/${businessId}/reports`}>
                {t("progress.viewReport")}
              </Link>
            </Button>
          </>
        ) : (
          <>
            <p className="text-sm text-[#0F172A]">
              <span className="text-[#64748B]">{t("progress.nextStep")} </span>
              <span className="font-semibold">{nextModule?.label ?? "Business profile"}</span>
            </p>
            <Button asChild size="sm" className="h-9 rounded-lg bg-[#091A36] px-5 text-white hover:bg-[#172F57]">
              <Link to={`/app/b/${businessId}/${nextModule?.route ?? "profile"}`}>
                {t("progress.continue")}
              </Link>
            </Button>
          </>
        )}
      </div>
    </section>
  );
}
