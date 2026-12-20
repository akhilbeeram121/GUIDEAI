export interface CategorySource {
  title?: string;
  url: string;
}

export interface CategoryDetail {
  score: number | null;
  status: string;
  reasons: string[];
  strengths: string[];
  weaknesses: string[];
  missing_info: string[];
  actions: string[];
  sources: CategorySource[];
  critical_blocker?: string | null;
}

export interface DecisionReason {
  rank: number;
  category: string;
  heading: string;
  explanation: string;
  impact: "positive" | "negative" | "action_required";
  source_label: string;
  source_route: string;
}

export interface ImprovementItem {
  action: string;
  reason: string;
  priority: "high" | "medium" | "low";
  expected_benefit: string;
  route: string;
}

export interface ViabilityAssessment {
  id: string;
  business_id: string;
  analysis_id: string;
  report_id: string | null;
  profile_version: string | null;
  profile_revision: number | null;
  overall_score: number | null;
  classification: string;
  market_score: number | null;
  financial_score: number | null;
  competition_score: number | null;
  operational_score: number | null;
  compliance_score: number | null;
  risk_score: number | null;
  category_details: Record<string, CategoryDetail>;
  evidence_confidence: "high_confidence" | "moderate_confidence" | "low_confidence" | "insufficient_evidence";
  confidence_details: {
    completed_agents?: number;
    partial_agents?: number;
    profile_completeness?: number;
    source_count?: number;
    missing_count?: number;
    explanation?: string;
  };
  decision: "yes" | "no" | "pending";
  decision_summary: string;
  decision_reasons: DecisionReason[];
  strengths: string[];
  weaknesses: string[];
  recommended_improvements: ImprovementItem[];
  critical_blockers: string[];
  missing_information: string[];
  evidence_references: CategorySource[];
  scoring_version: string;
  evaluation_status: "completed" | "incomplete" | "failed";
  is_demo: boolean;
  is_outdated: boolean;
  created_at: string;
  updated_at: string;
}

export interface ViabilityHistoryPoint {
  id: string;
  analysis_id: string;
  report_id: string | null;
  overall_score: number | null;
  classification: string;
  decision: string;
  created_at: string;
  scores: Record<string, number | null>;
}

export interface ViabilityHistory {
  scoring_version: string;
  points: ViabilityHistoryPoint[];
  delta: number | null;
  improved_categories: string[];
  declined_categories: string[];
}
