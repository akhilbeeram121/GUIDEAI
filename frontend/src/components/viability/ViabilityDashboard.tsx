import { ArrowRight, FileText, Map, RefreshCw } from "lucide-react";
import { Link } from "react-router";

import { ReadAloudButton } from "@/components/accessibility/ReadAloudButton";
import { CategoryBreakdown } from "@/components/viability/CategoryBreakdown";
import { DecisionBanner } from "@/components/viability/DecisionBanner";
import { DecisionReasons } from "@/components/viability/DecisionReasons";
import { InsightCards } from "@/components/viability/InsightCards";
import { ScoreHistoryCard } from "@/components/viability/ScoreHistoryCard";
import type { ViabilityAssessment, ViabilityHistory } from "@/components/viability/types";
import { ViabilityScoreGauge } from "@/components/viability/ViabilityScoreGauge";
import { Callout } from "@/components/common/States";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

interface ViabilityDashboardProps {
  businessId: string;
  businessName: string;
  timezone?: string;
  assessment: ViabilityAssessment;
  history?: ViabilityHistory;
  animateScore?: boolean;
}

export function ViabilityDashboard({
  businessId,
  businessName,
  timezone,
  assessment,
  history,
  animateScore = true,
}: ViabilityDashboardProps) {
  const spokenSummary = [
    `Business viability score for ${businessName} is ${assessment.overall_score ?? "pending"} out of 100 (${assessment.classification}).`,
    `Recommendation: ${assessment.decision === "yes" ? "Proceed with the current plan." : assessment.decision === "no" ? "Revise your plan before investing." : "Decision pending."}`,
    assessment.strengths[0] ? `Key strength: ${assessment.strengths[0]}` : "",
    assessment.weaknesses[0] ? `Main risk: ${assessment.weaknesses[0]}` : "",
    assessment.recommended_improvements[0]?.action ? `Next action: ${assessment.recommended_improvements[0].action}` : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className="space-y-6 animate-in fade-in-0 slide-in-from-bottom-3 duration-500 motion-reduce:animate-none">
      {/* Section 1: Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-[24px] font-bold tracking-tight text-[#0B1B45] sm:text-[28px]">
            Business Analysis Results
          </h2>
          <p className="text-sm text-[#667085]">{businessName}</p>
        </div>
        <ReadAloudButton
          text={spokenSummary}
          autoTranslate
          size="sm"
          variant="outline"
          sectionKey="viability-summary"
          label="Listen to analysis summary"
        />
      </div>

      {assessment.is_outdated ? (
        <Callout tone="warning" title="Business details have changed since your last analysis.">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-sm">Your profile was updated after this score was calculated.</span>
            <Button asChild size="sm" className="bg-[#155EEF] text-white hover:bg-[#124BCC]">
              <Link to={`/app/b/${businessId}/analysis`}>
                <RefreshCw className="size-3.5" aria-hidden="true" /> Re-analyse
              </Link>
            </Button>
          </div>
        </Callout>
      ) : null}

      {/* Section 2: Gauge (45%) + Category Breakdown (55%) */}
      <Card className="rounded-[16px] border-[#E4E9F2] bg-white p-5 sm:p-6">
        <div className="grid grid-cols-1 gap-8 lg:grid-cols-[45fr_55fr] lg:items-center">
          <ViabilityScoreGauge
            score={assessment.overall_score}
            classification={assessment.classification}
            confidence={assessment.evidence_confidence}
            confidenceExplanation={assessment.confidence_details?.explanation}
            analyzedAt={assessment.created_at}
            timezone={timezone}
            animate={animateScore}
          />
          <CategoryBreakdown
            scores={{
              market: assessment.market_score,
              financial: assessment.financial_score,
              competition: assessment.competition_score,
              operational: assessment.operational_score,
              compliance: assessment.compliance_score,
              risk: assessment.risk_score,
            }}
            details={assessment.category_details}
          />
        </div>
      </Card>

      {/* Section 3: YES / NO Decision Banner */}
      <DecisionBanner
        businessId={businessId}
        analysisId={assessment.analysis_id}
        decision={assessment.decision}
        summary={assessment.decision_summary}
      />

      {/* Section 4: Strengths, Drawbacks, Improvements */}
      <InsightCards
        businessId={businessId}
        strengths={assessment.strengths}
        weaknesses={assessment.weaknesses}
        improvements={assessment.recommended_improvements}
      />

      {/* Section 5: Minimum Five Impactful Decision Reasons */}
      <DecisionReasons businessId={businessId} reasons={assessment.decision_reasons} />

      {/* Section 6: View Full Analysis Report + Roadmap */}
      <div className="flex flex-col gap-3 pt-2 sm:flex-row sm:items-center">
        {assessment.report_id ? (
          <Link
            to={`/app/b/${businessId}/reports/${assessment.report_id}`}
            className="inline-flex h-[50px] w-full items-center justify-center gap-2 rounded-[12px] bg-[#155EEF] px-6 text-[15px] font-semibold text-white transition-colors hover:bg-[#124BCC] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#155EEF] sm:w-auto"
          >
            <FileText className="size-4" aria-hidden="true" />
            <span>View Full Analysis Report</span>
            <ArrowRight className="size-4" aria-hidden="true" />
          </Link>
        ) : null}
        <Button asChild variant="outline" className="h-[50px] rounded-[12px] px-5 text-sm font-semibold">
          <Link to={`/app/b/${businessId}/roadmap`}>
            <Map className="size-4" aria-hidden="true" /> View improvement roadmap
          </Link>
        </Button>
      </div>

      {/* Section 7: Score History */}
      {history ? <ScoreHistoryCard businessId={businessId} history={history} timezone={timezone} /> : null}
    </div>
  );
}
