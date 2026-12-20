import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TooltipProvider } from "@/components/ui/misc";
import { VoiceModeProvider } from "@/hooks/useVoiceMode";
import { renderWithProviders } from "@/test/utils";
import { ViabilityDashboard } from "./ViabilityDashboard";
import type { ViabilityAssessment, ViabilityHistory } from "./types";

const sampleAssessment: ViabilityAssessment = {
  id: "va-1",
  business_id: "biz1",
  analysis_id: "run-1",
  report_id: "rep-9",
  profile_version: "pv-1",
  profile_revision: 1,
  overall_score: 78,
  classification: "Promising",
  market_score: 82,
  financial_score: 76,
  competition_score: 72,
  operational_score: 80,
  compliance_score: 75,
  risk_score: 74,
  category_details: {
    market: { score: 82, status: "Promising", reasons: ["3 market demand findings identified."], strengths: ["Good demand"], weaknesses: [], missing_info: [], actions: ["Monitor trends"], sources: [{ title: "Demand Source", url: "https://example.com" }] },
    financial: { score: 76, status: "Promising", reasons: ["Positive monthly net profit."], strengths: ["Healthy margin"], weaknesses: [], missing_info: [], actions: ["Track actuals"], sources: [] },
    competition: { score: 72, status: "Promising", reasons: ["Moderate competition."], strengths: [], weaknesses: ["2 nearby competitors"], missing_info: [], actions: ["Differentiate menu"], sources: [] },
    operational: { score: 80, status: "Promising", reasons: ["Location confirmed."], strengths: [], weaknesses: [], missing_info: [], actions: [], sources: [] },
    compliance: { score: 75, status: "Promising", reasons: ["FSSAI identified."], strengths: [], weaknesses: ["1 mandatory registration"], missing_info: [], actions: ["Register FSSAI"], sources: [] },
    risk: { score: 74, status: "Promising", reasons: ["Risks manageable."], strengths: [], weaknesses: [], missing_info: [], actions: [], sources: [] },
  },
  evidence_confidence: "high_confidence",
  confidence_details: { explanation: "Supported by completed research and financial inputs." },
  decision: "yes",
  decision_summary: "The available evidence supports proceeding with your business plan, subject to the identified risks and recommended actions.",
  decision_reasons: [
    { rank: 1, category: "market", heading: "Market Demand (82/100)", explanation: "3 market demand findings identified.", impact: "positive", source_label: "View market details", source_route: "market" },
    { rank: 2, category: "financial", heading: "Financial Feasibility (76/100)", explanation: "Positive monthly net profit.", impact: "positive", source_label: "View financials details", source_route: "financials" },
    { rank: 3, category: "competition", heading: "Competitive Position (72/100)", explanation: "Moderate competition.", impact: "positive", source_label: "View competitors details", source_route: "competitors" },
    { rank: 4, category: "operational", heading: "Operational Readiness (80/100)", explanation: "Location confirmed.", impact: "positive", source_label: "View profile details", source_route: "profile" },
    { rank: 5, category: "compliance", heading: "Compliance Readiness (75/100)", explanation: "FSSAI identified.", impact: "action_required", source_label: "View compliance details", source_route: "requirements" },
  ],
  strengths: ["Good local demand", "Healthy margin", "Location confirmed"],
  weaknesses: ["2 nearby competitors", "1 mandatory registration"],
  recommended_improvements: [
    { action: "Register FSSAI", reason: "Mandatory before launch", priority: "high", expected_benefit: "Avoids regulatory delay.", route: "requirements" },
  ],
  critical_blockers: [],
  missing_information: [],
  evidence_references: [],
  scoring_version: "viability.v1",
  evaluation_status: "completed",
  is_demo: false,
  is_outdated: false,
  created_at: "2026-12-20T10:00:00Z",
  updated_at: "2026-12-20T10:00:00Z",
};

const sampleHistory: ViabilityHistory = {
  scoring_version: "viability.v1",
  points: [
    { id: "va-0", analysis_id: "run-0", report_id: "rep-8", overall_score: 64, classification: "Needs Improvement", decision: "no", created_at: "2026-12-10T10:00:00Z", scores: { market: 70 } },
    { id: "va-1", analysis_id: "run-1", report_id: "rep-9", overall_score: 78, classification: "Promising", decision: "yes", created_at: "2026-12-20T10:00:00Z", scores: { market: 82 } },
  ],
  delta: 14,
  improved_categories: ["market"],
  declined_categories: [],
};

describe("ViabilityDashboard", () => {
  it("renders score gauge, breakdown, YES decision, 5 reasons, report link, and history delta", () => {
    renderWithProviders(
      <VoiceModeProvider>
        <TooltipProvider>
          <ViabilityDashboard
            businessId="biz1"
            businessName="Cheddy Shop"
            assessment={sampleAssessment}
            history={sampleHistory}
            animateScore={false}
          />
        </TooltipProvider>
      </VoiceModeProvider>,
      {
        route: "/app/b/biz1/analysis/run-1",
        path: "/app/b/:businessId/analysis/:runId",
        stubs: ["/app/b/:businessId/reports/:reportId", "/app/b/:businessId/roadmap"],
      },
    );

    expect(screen.getByText("Business Analysis Results")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Business Viability Score 78 out of 100, Promising/i })).toBeInTheDocument();
    expect(screen.getAllByText("Promising").length).toBeGreaterThan(0);
    expect(screen.getByText("YES — Proceed with the current plan")).toBeInTheDocument();
    expect(screen.getByText("Why GuidAI reached this decision")).toBeInTheDocument();
    expect(screen.getByText("Market Demand (82/100)")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /View Full Analysis Report/i })).toHaveAttribute("href", "/app/b/biz1/reports/rep-9");
    expect(screen.getByText("+14 points")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Market Demand/i }));
    expect(screen.getByText("Demand Source")).toBeInTheDocument();
  });

  it("renders pending decision with Fix and Resume action when evidence is incomplete", () => {
    renderWithProviders(
      <VoiceModeProvider>
        <TooltipProvider>
          <ViabilityDashboard
            businessId="biz1"
            businessName="Cheddy Shop"
            assessment={{
              ...sampleAssessment,
              overall_score: null,
              classification: "Insufficient Evidence",
              evidence_confidence: "insufficient_evidence",
              decision: "pending",
              decision_summary: "Decision pending — Complete the missing analysis.",
            }}
            animateScore={false}
          />
        </TooltipProvider>
      </VoiceModeProvider>,
      {
        route: "/app/b/biz1/analysis/run-1",
        path: "/app/b/:businessId/analysis/:runId",
        stubs: ["/app/b/:businessId/profile"],
      },
    );

    expect(screen.getByRole("heading", { name: "Decision pending — Complete the missing analysis." })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Fix and Resume/i })).toHaveAttribute("href", "/app/b/biz1/profile?resumeRun=run-1");
  });
});
