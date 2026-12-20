import { Target, TrendingUp, TriangleAlert } from "lucide-react";
import { Link } from "react-router";

import type { ImprovementItem } from "@/components/viability/types";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface InsightCardsProps {
  businessId: string;
  strengths: string[];
  weaknesses: string[];
  improvements: ImprovementItem[];
}

export function InsightCards({ businessId, strengths, weaknesses, improvements }: InsightCardsProps) {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
      <Card className="rounded-[14px] border-[#E4E9F2] bg-white">
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-base font-semibold text-[#0B1B45]">
            <span className="grid size-7 place-items-center rounded-lg bg-[#ECFDF5] text-[#16A34A]">
              <TrendingUp className="size-4" aria-hidden="true" />
            </span>
            Key Strengths
          </CardTitle>
        </CardHeader>
        <CardContent>
          {strengths.length ? (
            <ul className="space-y-2 text-sm text-[#475467]">
              {strengths.slice(0, 3).map((s, i) => (
                <li key={i} className="flex items-start gap-2">
                  <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-[#16A34A]" aria-hidden="true" />
                  <span>{s}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-[#667085]">Complete more analysis modules to surface strengths.</p>
          )}
        </CardContent>
      </Card>

      <Card className="rounded-[14px] border-[#E4E9F2] bg-white">
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-base font-semibold text-[#0B1B45]">
            <span className="grid size-7 place-items-center rounded-lg bg-[#FFFBEB] text-[#D97706]">
              <TriangleAlert className="size-4" aria-hidden="true" />
            </span>
            Major Drawbacks
          </CardTitle>
        </CardHeader>
        <CardContent>
          {weaknesses.length ? (
            <ul className="space-y-2 text-sm text-[#475467]">
              {weaknesses.slice(0, 3).map((w, i) => (
                <li key={i} className="flex items-start gap-2">
                  <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-[#D97706]" aria-hidden="true" />
                  <span>{w}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-[#667085]">No major drawbacks identified from current evidence.</p>
          )}
        </CardContent>
      </Card>

      <Card className="rounded-[14px] border-[#E4E9F2] bg-white">
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-base font-semibold text-[#0B1B45]">
            <span className="grid size-7 place-items-center rounded-lg bg-[#EFF6FF] text-[#155EEF]">
              <Target className="size-4" aria-hidden="true" />
            </span>
            Recommended Improvements
          </CardTitle>
        </CardHeader>
        <CardContent>
          {improvements.length ? (
            <ul className="space-y-2.5 text-sm text-[#475467]">
              {improvements.slice(0, 3).map((imp, i) => (
                <li key={i} className="space-y-1">
                  <div className="flex items-start justify-between gap-2">
                    <Link
                      to={`/app/b/${businessId}/${imp.route || "roadmap"}`}
                      className="font-medium text-[#0B1B45] hover:text-[#155EEF] hover:underline"
                    >
                      {imp.action}
                    </Link>
                    <Badge tone={imp.priority === "high" ? "warning" : "info"} className="shrink-0 text-[10px] uppercase">
                      {imp.priority}
                    </Badge>
                  </div>
                  <p className="text-xs text-[#667085]">{imp.expected_benefit}</p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-[#667085]">No immediate improvements pending.</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
