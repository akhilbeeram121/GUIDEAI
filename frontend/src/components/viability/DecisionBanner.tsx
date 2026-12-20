import { ArrowRight, CircleCheck, CircleX, TriangleAlert } from "lucide-react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";

interface DecisionBannerProps {
  businessId: string;
  analysisId: string;
  decision: "yes" | "no" | "pending";
  summary: string;
}

export function DecisionBanner({ businessId, analysisId, decision, summary }: DecisionBannerProps) {
  const isYes = decision === "yes";
  const isNo = decision === "no";

  return (
    <section
      aria-labelledby="decision-heading"
      className={
        isYes
          ? "rounded-[14px] border border-[#BBF7D0] bg-[#ECFDF5] p-5 sm:p-6"
          : isNo
            ? "rounded-[14px] border border-[#FECACA] bg-[#FEF2F2] p-5 sm:p-6"
            : "rounded-[14px] border border-[#F6C98A] bg-[#FFFAF0] p-5 sm:p-6"
      }
    >
      <p id="decision-heading" className="text-xs font-semibold tracking-wider text-[#667085] uppercase">
        Should you proceed with this business idea?
      </p>

      <div className="mt-2 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          {isYes ? (
            <CircleCheck className="mt-0.5 size-7 shrink-0 text-[#16A34A]" aria-hidden="true" />
          ) : isNo ? (
            <CircleX className="mt-0.5 size-7 shrink-0 text-[#DC2626]" aria-hidden="true" />
          ) : (
            <TriangleAlert className="mt-0.5 size-7 shrink-0 text-[#D97706]" aria-hidden="true" />
          )}
          <div>
            <h2 className="text-xl font-bold text-[#0B1B45] sm:text-2xl">
              {isYes
                ? "YES — Proceed with the current plan"
                : isNo
                  ? "NO — Revise your plan before investing"
                  : "Decision pending — Complete the missing analysis."}
            </h2>
            <p className="mt-1 text-sm text-[#475467]">{summary}</p>
          </div>
        </div>

        {decision === "pending" ? (
          <Button asChild size="sm" className="shrink-0 bg-[#155EEF] text-white hover:bg-[#124BCC]">
            <Link to={`/app/b/${businessId}/profile?resumeRun=${analysisId}`}>
              Fix and Resume <ArrowRight className="size-4" aria-hidden="true" />
            </Link>
          </Button>
        ) : null}
      </div>
    </section>
  );
}
