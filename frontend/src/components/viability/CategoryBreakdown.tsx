import {
  ChartNoAxesCombined,
  ChevronDown,
  ExternalLink,
  Info,
  ShieldCheck,
  TrendingUp,
  TriangleAlert,
  Users,
  Wallet,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";

import type { CategoryDetail } from "@/components/viability/types";
import { Tooltip } from "@/components/ui/misc";
import { cn } from "@/lib/format";

interface CategoryRowConfig {
  key: string;
  label: string;
  weight: string;
  icon: LucideIcon;
  score: number | null;
}

function barColor(score: number | null): string {
  if (score === null) return "bg-[#CBD5E1]";
  if (score >= 85) return "bg-[#059669]";
  if (score >= 70) return "bg-[#16A34A]";
  if (score >= 55) return "bg-[#EAB308]";
  if (score >= 40) return "bg-[#F97316]";
  return "bg-[#DC2626]";
}

interface CategoryBreakdownProps {
  scores: {
    market: number | null;
    financial: number | null;
    competition: number | null;
    operational: number | null;
    compliance: number | null;
    risk: number | null;
  };
  details: Record<string, CategoryDetail>;
}

export function CategoryBreakdown({ scores, details }: CategoryBreakdownProps) {
  const [expanded, setExpanded] = useState<string | null>(null);

  const rows: CategoryRowConfig[] = [
    { key: "market", label: "Market Demand", weight: "25%", icon: TrendingUp, score: scores.market },
    { key: "financial", label: "Financial Feasibility", weight: "25%", icon: Wallet, score: scores.financial },
    { key: "competition", label: "Competitive Position", weight: "15%", icon: Users, score: scores.competition },
    { key: "operational", label: "Operational Readiness", weight: "15%", icon: ChartNoAxesCombined, score: scores.operational },
    { key: "compliance", label: "Compliance Readiness", weight: "10%", icon: ShieldCheck, score: scores.compliance },
    { key: "risk", label: "Risk Management", weight: "10%", icon: TriangleAlert, score: scores.risk },
  ];

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-[18px] font-semibold text-[#0B1B45]">What&apos;s driving your score?</h3>
        <span className="text-xs text-[#667085]">Click a category for evidence</span>
      </div>

      <div className="space-y-2.5">
        {rows.map((row) => {
          const detail = details[row.key];
          const isOpen = expanded === row.key;
          const pct = row.score !== null ? Math.max(0, Math.min(100, row.score)) : 0;
          return (
            <div key={row.key} className="rounded-xl border border-[#E4E9F2] bg-white transition-colors hover:border-[#C8DCFF]">
              <button
                type="button"
                onClick={() => setExpanded(isOpen ? null : row.key)}
                aria-expanded={isOpen}
                className="flex w-full cursor-pointer flex-col gap-1.5 px-3.5 py-2.5 text-left focus-visible:outline-2 focus-visible:outline-[#155EEF]"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-2 text-sm font-medium text-[#0B1B45]">
                    <row.icon className="size-4 shrink-0 text-[#155EEF]" aria-hidden="true" />
                    <span>{row.label}</span>
                    <Tooltip content={`Weight: ${row.weight} of total viability score`}>
                      <span className="inline-flex text-[#667085]">
                        <Info className="size-3.5" aria-hidden="true" />
                      </span>
                    </Tooltip>
                  </span>
                  <span className="flex items-center gap-2">
                    <span className="text-xs font-medium text-[#667085]">{detail?.status ?? "Pending"}</span>
                    <span className="min-w-[44px] text-right text-sm font-bold text-[#0B1B45]">
                      {row.score !== null ? `${Math.round(row.score)}` : "—"}
                    </span>
                    <ChevronDown
                      className={cn("size-4 text-[#667085] transition-transform duration-150", isOpen && "rotate-180")}
                      aria-hidden="true"
                    />
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-[#F1F5F9]">
                  <div
                    className={cn("h-full rounded-full transition-all duration-500", barColor(row.score))}
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </button>

              {isOpen && detail ? (
                <div className="space-y-2 border-t border-[#E4E9F2] bg-[#F8FBFF] px-3.5 py-3 text-xs text-[#475467]">
                  {detail.reasons?.length ? (
                    <p className="font-medium text-[#0B1B45]">{detail.reasons.join(" ")}</p>
                  ) : null}
                  {detail.weaknesses?.length ? (
                    <ul className="list-inside list-disc space-y-0.5 text-[#9A3412]">
                      {detail.weaknesses.map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  ) : null}
                  {detail.missing_info?.length ? (
                    <p className="text-[#B45309]">Missing: {detail.missing_info.join(", ")}</p>
                  ) : null}
                  {detail.actions?.length ? (
                    <p className="text-[#155EEF]">Recommended: {detail.actions[0]}</p>
                  ) : null}
                  {detail.sources?.length ? (
                    <div className="flex flex-wrap gap-2 pt-1">
                      {detail.sources.map((src, i) => (
                        <a
                          key={i}
                          href={src.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 rounded-md border border-[#C8DCFF] bg-white px-2 py-0.5 text-[11px] font-medium text-[#155EEF] hover:underline"
                        >
                          <span className="max-w-[180px] truncate">{src.title || src.url}</span>
                          <ExternalLink className="size-3" aria-hidden="true" />
                        </a>
                      ))}
                    </div>
                  ) : null}
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}
