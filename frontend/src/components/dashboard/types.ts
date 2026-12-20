export type PeriodKey = "monthly" | "quarterly" | "yearly";

export interface FinancialPeriodSummary {
  period_key: string | null;
  period_label: string | null;
  revenue: string | null;
  expenses: string | null;
  net_profit: string | null;
}

export interface FinancialSeriesPoint {
  key: string;
  label: string;
  revenue: number;
  expenses: number;
  net_profit: number;
  projected_revenue: number | null;
  projected_expenses: number | null;
}

export interface FinancialOverviewData {
  currency: string;
  has_actual_records: boolean;
  has_projections: boolean;
  projected_monthly: {
    revenue: string | null;
    expenses: string | null;
  };
  periods: Record<
    PeriodKey,
    {
      summary: FinancialPeriodSummary;
      series: FinancialSeriesPoint[];
    }
  >;
}

export interface AnalysisModuleItem {
  key: string;
  label: string;
  route: string;
  completed: boolean;
}

export interface AnalysisProgressData {
  completed_count: number;
  total_count: number;
  percent: number;
  all_complete: boolean;
  next_module: { key: string; label: string; route: string } | null;
  modules: AnalysisModuleItem[];
}

export interface UpcomingTaskItem {
  id: string;
  title: string;
  description: string;
  category: string;
  phase: string;
  priority: "critical" | "high" | "medium" | "low";
  status: string;
  due_date: string | null;
  due_status: "overdue" | "today" | "tomorrow" | "upcoming" | "unscheduled";
  due_label: string;
  due_start_day: number | null;
  due_end_day: number | null;
  rationale: string;
  success_criteria: string;
  dependencies: { id: string; title: string; status: string }[];
}

export interface UpcomingTasksData {
  has_roadmap: boolean;
  all_tasks_complete: boolean;
  items: UpcomingTaskItem[];
}

export interface OverviewData {
  user?: {
    id: string;
    email: string;
    full_name: string;
    first_name: string;
  };
  onboarding?: {
    status: "not_started" | "in_progress" | "awaiting_review" | "confirmed";
    completed_fields: number;
    total_fields: number;
    percent: number;
    completeness: number;
  };
  financial_overview?: FinancialOverviewData;
  analysis_progress?: AnalysisProgressData;
  upcoming_tasks?: UpcomingTasksData;
  notification_count?: number;
  profile_version: { id: string; revision: number; data: any } | null;
  latest_report: { id: string; version: number; status: string; created_at: string; is_demo: boolean; stale: boolean } | null;
  latest_run: { id: string; status: string; created_at: string; goals: string[] } | null;
  insights: { type: string; text: string; label?: string }[];
  risks: { type: string; text: string; url?: string }[];
  next_actions: { id: string; title: string; priority: string; status: string; due_start_day: number | null; due_end_day: number | null }[];
  tasks: { total: number; completed: number; blocked: number; in_progress: number };
  roadmap: { version: number; day: number; start_date: string } | null;
}
