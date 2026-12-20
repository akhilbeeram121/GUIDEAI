import { AnalysisCard, type AnalysisCardOption } from "@/components/analysis/AnalysisCard";
import { CompetitorAnalysisGraphic } from "@/components/analysis/graphics/CompetitorAnalysisGraphic";
import { ComplianceAnalysisGraphic } from "@/components/analysis/graphics/ComplianceAnalysisGraphic";
import { FinancialAnalysisGraphic } from "@/components/analysis/graphics/FinancialAnalysisGraphic";
import { MarketAnalysisGraphic } from "@/components/analysis/graphics/MarketAnalysisGraphic";
import { RoadmapAnalysisGraphic } from "@/components/analysis/graphics/RoadmapAnalysisGraphic";

export const ANALYSIS_OPTIONS: AnalysisCardOption[] = [
  {
    key: "market",
    title: "Market",
    description: "Customers & demand",
    Graphic: MarketAnalysisGraphic,
  },
  {
    key: "competitors",
    title: "Competitors",
    description: "Nearby businesses",
    Graphic: CompetitorAnalysisGraphic,
  },
  {
    key: "financials",
    title: "Financials",
    description: "Costs & profit",
    Graphic: FinancialAnalysisGraphic,
  },
  {
    key: "requirements",
    title: "Compliance",
    description: "Permits & licences",
    Graphic: ComplianceAnalysisGraphic,
  },
  {
    key: "roadmap",
    title: "Roadmap",
    description: "90-day plan",
    Graphic: RoadmapAnalysisGraphic,
  },
];

interface AnalysisSelectionProps {
  selectedGoals: string[];
  onToggleGoal: (key: string) => void;
  onClearAll: () => void;
  onSelectAll: () => void;
}

export function AnalysisSelection({
  selectedGoals,
  onToggleGoal,
  onClearAll,
  onSelectAll,
}: AnalysisSelectionProps) {
  const count = selectedGoals.length;
  const allCleared = count === 0;

  return (
    <section aria-labelledby="analysis-areas-heading" className="@container space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <h2 id="analysis-areas-heading" className="text-[20px] font-semibold tracking-tight text-[#0B1B45]">
            Analysis areas
          </h2>
          <span className="rounded-full bg-[#F1F5F9] px-2.5 py-0.5 text-xs font-medium text-[#475467]">
            {count} selected
          </span>
        </div>

        <button
          type="button"
          onClick={allCleared ? onSelectAll : onClearAll}
          className="cursor-pointer text-sm font-semibold text-[#155EEF] transition-colors hover:text-[#003FD9] focus-visible:outline-2 focus-visible:outline-[#155EEF]"
        >
          {allCleared ? "Select all" : "Clear all"}
        </button>
      </div>

      <fieldset>
        <legend className="sr-only">Select analysis areas</legend>
        <div className="grid grid-cols-1 gap-4 min-[360px]:grid-cols-2 @min-[760px]:grid-cols-3 @min-[1020px]:grid-cols-5">
          {ANALYSIS_OPTIONS.map((option) => (
            <AnalysisCard
              key={option.key}
              option={option}
              checked={selectedGoals.includes(option.key)}
              onToggle={onToggleGoal}
            />
          ))}
        </div>
      </fieldset>
    </section>
  );
}
