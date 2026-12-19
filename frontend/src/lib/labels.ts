import type { ExecStatus } from "./types";

export const MODULE_LABELS: Record<string, string> = {
  business_understanding: "Business Understanding",
  market_research: "Market Research",
  competitor_intelligence: "Competitor Intelligence",
  financial_feasibility: "Financial Feasibility",
  business_requirements: "Business Requirements",
  strategy_roadmap: "Strategy & Roadmap",
};

export const GOALS: { key: string; label: string; description: string; module: string }[] = [
  { key: "market", label: "Market research", description: "Demand signals, customer segments, trends — with sources.", module: "market_research" },
  { key: "competitors", label: "Competitors", description: "Evidence-backed comparison; unknowns stay unknown.", module: "competitor_intelligence" },
  { key: "financials", label: "Financial feasibility", description: "Unit economics, break-even and scenarios from your inputs.", module: "financial_feasibility" },
  { key: "requirements", label: "Licences & requirements", description: "Applicability labels with official sources and dates.", module: "business_requirements" },
  { key: "roadmap", label: "30/60/90-day roadmap", description: "Prioritised tasks grounded in the analysis.", module: "strategy_roadmap" },
];

export const STATUS_LABELS: Record<ExecStatus, string> = {
  not_started: "Not started",
  queued: "Queued",
  running: "Running",
  completed: "Completed",
  partial: "Partial",
  failed: "Failed",
  needs_input: "Needs input",
};

export const TASK_STATUS: Record<string, string> = {
  not_started: "Not started",
  in_progress: "In progress",
  blocked: "Blocked",
  completed: "Completed",
  cancelled: "Cancelled",
};

export const PRIORITY_LABELS: Record<string, string> = { critical: "Critical", high: "High", medium: "Medium", low: "Low" };

export const PHASE_LABELS: Record<string, string> = {
  days_1_30: "Days 1–30",
  days_31_60: "Days 31–60",
  days_61_90: "Days 61–90",
  unscheduled: "Unscheduled",
};

export const APPLICABILITY: Record<string, { label: string; tone: "danger" | "warning" | "info" | "success" | "neutral" }> = {
  mandatory: { label: "Mandatory", tone: "danger" },
  mandatory_verified: { label: "Mandatory — verified", tone: "danger" },
  conditional: { label: "Conditional", tone: "warning" },
  recommended: { label: "Recommended", tone: "info" },
  not_applicable: { label: "Not applicable based on current information", tone: "neutral" },
  needs_confirmation: { label: "Needs confirmation", tone: "warning" },
};

export const FINDING_LABELS: Record<string, string> = {
  fact: "Sourced fact",
  estimate: "Estimate",
  hypothesis: "Hypothesis",
  user_provided: "From you",
};

export const CATEGORY_LABELS: Record<string, string> = {
  industry_context: "Industry context",
  trend: "Trend",
  customer_need: "Customer need",
  demand_signal: "Demand signal",
  opportunity: "Opportunity",
  barrier: "Barrier",
  risk: "Risk",
};

export const ASSUMPTION_CATEGORIES: { value: string; label: string; unit: string; perProduct: boolean }[] = [
  { value: "price", label: "Selling price per unit", unit: "per unit", perProduct: true },
  { value: "variable_cost", label: "Variable cost per unit", unit: "per unit", perProduct: true },
  { value: "volume", label: "Expected units sold per month", unit: "units per month", perProduct: true },
  { value: "wastage", label: "Wastage (%)", unit: "%", perProduct: true },
  { value: "fixed_cost", label: "Fixed cost (monthly)", unit: "per month", perProduct: false },
  { value: "startup_cost", label: "Startup cost (one time)", unit: "one time", perProduct: false },
  { value: "working_capital", label: "Working capital", unit: "one time", perProduct: false },
];

export const SOURCE_TYPE_LABELS: Record<string, string> = {
  user_provided: "From you",
  sourced: "Sourced",
  assumed: "Assumed",
  web_search: "Web source",
  official: "Official source",
  library: "Reviewed library",
  demo_fixture: "Demo data",
};
