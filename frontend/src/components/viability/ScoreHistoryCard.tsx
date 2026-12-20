import { History, TrendingDown, TrendingUp } from "lucide-react";
import { Link } from "react-router";

import type { ViabilityHistory } from "@/components/viability/types";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { dateTime } from "@/lib/format";

interface ScoreHistoryCardProps {
  businessId: string;
  history: ViabilityHistory;
  timezone?: string;
}

export function ScoreHistoryCard({ businessId, history, timezone }: ScoreHistoryCardProps) {
  if (history.points.length < 2) {
    return null;
  }

  const prev = history.points[history.points.length - 2];
  const curr = history.points[history.points.length - 1];
  const delta = history.delta ?? 0;

  return (
    <Card className="rounded-[14px] border-[#E4E9F2] bg-white">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center justify-between text-base font-semibold text-[#0B1B45]">
          <span className="flex items-center gap-2">
            <History className="size-4 text-[#155EEF]" aria-hidden="true" />
            Score Improvement History
          </span>
          <Badge tone={delta > 0 ? "success" : delta < 0 ? "danger" : "neutral"}>
            {delta > 0 ? <TrendingUp className="mr-1 size-3" /> : delta < 0 ? <TrendingDown className="mr-1 size-3" /> : null}
            {delta > 0 ? `+${delta}` : delta} points
          </Badge>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm text-[#475467]">
        <div className="flex flex-wrap items-center gap-6">
          <div>
            <span className="block text-xs text-[#667085]">Previous score</span>
            <span className="text-lg font-semibold text-[#0B1B45]">{prev.overall_score ?? "—"}</span>
          </div>
          <div>
            <span className="block text-xs text-[#667085]">Latest score</span>
            <span className="text-lg font-bold text-[#155EEF]">{curr.overall_score ?? "—"}</span>
          </div>
          {history.improved_categories.length ? (
            <div>
              <span className="block text-xs text-[#667085]">Improved</span>
              <span className="text-xs font-medium text-[#16A34A] capitalize">{history.improved_categories.join(", ")}</span>
            </div>
          ) : null}
          {history.declined_categories.length ? (
            <div>
              <span className="block text-xs text-[#667085]">Declined</span>
              <span className="text-xs font-medium text-[#DC2626] capitalize">{history.declined_categories.join(", ")}</span>
            </div>
          ) : null}
        </div>

        <div className="flex flex-wrap gap-2 pt-1">
          {history.points.slice(-4).map((pt) => (
            <div key={pt.id} className="rounded-lg border border-[#E4E9F2] bg-[#F8FBFF] px-3 py-1.5 text-xs">
              <span className="font-semibold text-[#0B1B45]">{pt.overall_score ?? "—"}</span>
              <span className="mx-1.5 text-[#667085]">·</span>
              <span className="text-[#667085]">{dateTime(pt.created_at, timezone)}</span>
              {pt.report_id ? (
                <Link to={`/app/b/${businessId}/reports/${pt.report_id}`} className="ml-2 font-medium text-[#155EEF] hover:underline">
                  Report
                </Link>
              ) : null}
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
