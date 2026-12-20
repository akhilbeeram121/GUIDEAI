import { ArrowRight } from "lucide-react";
import { Link } from "react-router";

import type { DecisionReason } from "@/components/viability/types";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";

interface DecisionReasonsProps {
  businessId: string;
  reasons: DecisionReason[];
}

export function DecisionReasons({ businessId, reasons }: DecisionReasonsProps) {
  if (!reasons.length) return null;

  return (
    <section aria-labelledby="reasons-heading" className="space-y-3">
      <h2 id="reasons-heading" className="text-[20px] font-semibold text-[#0B1B45]">
        Why GuidAI reached this decision
      </h2>
      <div className="grid gap-3">
        {reasons.map((reason) => (
          <Card key={reason.rank} className="rounded-[12px] border-[#E4E9F2] bg-white p-4">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
              <div className="flex items-start gap-3">
                <span className="grid size-7 shrink-0 place-items-center rounded-full bg-[#EFF6FF] text-xs font-bold text-[#155EEF]">
                  {String(reason.rank).padStart(2, "0")}
                </span>
                <div>
                  <h3 className="text-[15px] font-semibold text-[#0B1B45]">{reason.heading}</h3>
                  <p className="mt-0.5 text-sm text-[#475467]">{reason.explanation}</p>
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-2.5 pl-10 sm:pl-0">
                <Badge
                  tone={
                    reason.impact === "positive"
                      ? "success"
                      : reason.impact === "negative"
                        ? "danger"
                        : "warning"
                  }
                >
                  {reason.impact === "positive"
                    ? "Positive"
                    : reason.impact === "negative"
                      ? "Negative"
                      : "Action required"}
                </Badge>
                <Link
                  to={`/app/b/${businessId}/${reason.source_route}`}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#155EEF] hover:underline"
                >
                  <span>{reason.source_label}</span>
                  <ArrowRight className="size-3" aria-hidden="true" />
                </Link>
              </div>
            </div>
          </Card>
        ))}
      </div>
    </section>
  );
}
