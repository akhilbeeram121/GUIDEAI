export type ExecStatus = "not_started" | "queued" | "running" | "completed" | "partial" | "failed" | "needs_input";

export interface User {
  id: string;
  email: string;
  full_name: string;
  status: string;
  created_at: string;
  is_staff: boolean;
  roles?: string[];
  primary_role?: string;
}

export interface Fact {
  value: any;
  status: "known" | "unknown";
  source: string;
  method: string;
  message_id?: string | null;
  quote?: string | null;
  confidence?: string;
  updated_at: string;
}
export type Facts = Record<string, Fact>;

export interface FieldOption {
  value: string;
  label: string;
}

export interface FieldDef {
  key: string;
  label: string;
  group: string;
  kind: "text" | "enum" | "multi_enum" | "list" | "money" | "currency" | "int" | "number";
  options: FieldOption[];
  core: boolean;
  required_for: string[];
  help: string;
}

export interface ProfileSchema {
  groups: { key: string; label: string }[];
  fields: FieldDef[];
}

export interface ProfileState {
  draft_revision: number;
  completeness: number;
  latest_version: { id: string; revision: number; confirmed_at: string; completeness: number } | null;
  has_unconfirmed_changes: boolean;
  pending_changes: { key: string; label: string; previous: any; value: any }[];
}

export interface Workspace {
  id: string;
  short_id: string;
  name: string;
  currency: string;
  locale: string;
  timezone: string;
  status: string;
  onboarding_status: "not_started" | "in_progress" | "awaiting_review" | "confirmed";
  created_at: string;
  updated_at: string;
  completeness: number;
  latest_revision: number | null;
  location?: string;
}

export interface WorkspaceDetail extends Workspace {
  profile: { facts: Facts; canonical: any; state: ProfileState };
}

export interface Question {
  key: string;
  text: string;
  why: string;
  fields: string[];
  group: string;
  input_hint: string;
  options: FieldOption[];
  options_field: string | null;
  multi: boolean;
  allow_unknown: boolean;
  correction?: boolean;
  conflict_id?: string;
}

export interface Progress {
  groups: { key: string; label: string; status: "complete" | "partial" | "pending"; answered: number; total: number }[];
  completed: number;
  total: number;
  percent: number;
}

export interface Message {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  metadata: Record<string, any>;
  created_at: string;
}

export interface Conversation {
  id: string;
  business_id: string;
  kind: "onboarding" | "followup";
  title: string;
  status: string;
  created_at: string;
  updated_at: string;
  message_count: number;
  last_message: { role: string; content: string; created_at: string } | null;
  messages?: Message[];
}

export interface OnboardingState {
  conversation: Conversation & { messages: Message[] };
  next_question: Question | null;
  progress: Progress;
  onboarding_status: Workspace["onboarding_status"];
  facts: Facts;
}

export interface ProfileVersion {
  id: string;
  revision: number;
  data: any;
  facts: Facts;
  completeness: number;
  change_summary: { key: string; label: string; previous: any; value: any }[];
  confirmed_at: string;
}

export interface Execution {
  id: string;
  run: string | null;
  agent_key: string;
  label: string;
  status: ExecStatus;
  attempt: number;
  is_current: boolean;
  input_version: string;
  output?: { data: any; warnings: string[]; assumptions: string[]; missing_inputs: MissingInput[]; is_demo: boolean; status: string };
  error: { code?: string; message?: string } | Record<string, never>;
  error_category?:
    | "MISSING_REQUIRED_INPUT"
    | "INVALID_INPUT"
    | "TEMPORARY_API_FAILURE"
    | "PROVIDER_CONFIGURATION_ERROR"
    | "NO_VERIFIED_DATA"
    | "DEPENDENCY_FAILURE"
    | "AUTHENTICATION_OR_PERMISSION_ERROR"
    | null;
  recovery_action?: string | null;
  warnings: string[];
  missing_inputs: MissingInput[];
  prompt_version: string;
  schema_version: string;
  provider: Record<string, any>;
  external_calls: number;
  is_demo: boolean;
  is_outdated?: boolean;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
}

export interface MissingInput {
  field: string;
  question: string;
  why: string;
  blocks?: string;
  module?: string;
}

export interface AnalysisRun {
  id: string;
  business_id: string;
  profile_version: string;
  profile_revision: number;
  goals: string[];
  question: string;
  trigger: string;
  status: ExecStatus;
  routing: any;
  summary: { message?: string; questions?: MissingInput[]; retryable_modules?: string[]; failed_modules?: string[] };
  external_calls_used: number;
  pass_count: number;
  is_demo: boolean;
  is_outdated?: boolean;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  modules: Execution[];
  report_id: string | null;
}

export interface Evidence {
  id: string;
  source_title: string;
  url: string;
  publisher: string;
  source_type: string;
  excerpt: string;
  accessed_at: string;
  published_at: string;
  geographic_relevance: string;
  confidence: string;
  limitations: string;
  is_demo: boolean;
}

export interface Metric {
  key: string;
  label: string;
  value: string | null;
  exact_value: string | null;
  unit: string;
  formula_key: string;
  formula: string;
  inputs: Record<string, string | null>;
  status: "ok" | "unavailable";
  reason: string | null;
}

export interface ReportSummary {
  id: string;
  version: number;
  status: "complete" | "partial" | "needs_input" | "failed";
  title: string;
  is_demo: boolean;
  is_outdated?: boolean;
  created_at: string;
  run_id: string | null;
  profile_revision: number | null;
}

export interface Report extends ReportSummary {
  sections: any;
  warnings: string[];
  assumptions: string[];
  stale: boolean;
}

export interface Task {
  id: string;
  spec_key: string;
  title: string;
  description: string;
  rationale: string;
  priority: "critical" | "high" | "medium" | "low";
  priority_reason: string;
  status: "not_started" | "in_progress" | "blocked" | "completed" | "cancelled";
  blocked_reason: string;
  phase: "days_1_30" | "days_31_60" | "days_61_90" | "unscheduled";
  due_start_day: number | null;
  due_end_day: number | null;
  due_date: string | null;
  effort: string;
  success_criteria: string;
  source_refs: { type: string; id: string; label: string }[];
  notes: string;
  origin: "roadmap" | "user";
  order: number;
  dependencies: { id: string; title: string; status: string }[];
  dependents: { id: string; title: string; status: string }[];
  roadmap_version: string | null;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface RoadmapVersion {
  id: string;
  version: number;
  status: "proposed" | "approved" | "rejected" | "superseded";
  plan: any;
  rationale: string;
  diff: any;
  start_date: string | null;
  is_demo: boolean;
  is_outdated?: boolean;
  created_at: string;
  decided_at: string | null;
  decision_note: string;
  source_run: string | null;
}

export interface Assumption {
  id: string;
  category: string;
  label: string;
  product: string;
  amount: string;
  unit: string;
  source_type: string;
  source_note: string;
  effective_date: string | null;
  created_at: string;
  updated_at: string;
}

export interface FinancialRecord {
  id: string;
  kind: "sale" | "expense";
  amount: string;
  currency: string;
  occurred_on: string;
  settled: boolean;
  nature: "actual" | "estimate";
  category: string;
  description: string;
  source: string;
  source_id: string;
  created_at: string;
  updated_at: string;
}

export interface CashFlow {
  currency: string;
  opening_cash: string;
  cash_received: string;
  cash_paid: string;
  net_cash_movement: string;
  closing_cash: string;
  excluded_unsettled_records: number;
  excluded_estimate_records: number;
  rules: string[];
  formulas: Record<string, string>;
}

export interface Competitor {
  id: string;
  name: string;
  location: string;
  website: string;
  products: string[];
  pricing_evidence: { item: string; price_text: string; evidence_id: string | null }[];
  channels: string[];
  positioning: string;
  unknown_fields: string[];
  notes: string;
  origin: "discovered" | "user_added";
  is_active: boolean;
  evidence: Evidence[];
  is_demo: boolean;
  is_outdated?: boolean;
  created_at: string;
  removed_at: string | null;
}

export interface NotificationItem {
  id: string;
  business_id: string | null;
  kind: string;
  title: string;
  body: string;
  link: string;
  read_at: string | null;
  created_at: string;
}

export interface Reminder {
  id: string;
  kind: "task_digest" | "task" | "weekly_review" | "requirement_review";
  task: string | null;
  task_title: string | null;
  title: string;
  local_time: string;
  weekdays: number[];
  timezone: string;
  enabled: boolean;
  next_fire_at: string | null;
  last_fired_at: string | null;
}

export interface Preferences {
  in_app_enabled: boolean;
  task_reminders: boolean;
  review_reminders: boolean;
  reminder_time: string;
  timezone: string;
}

export interface Connection {
  id: string;
  provider: "csv_upload" | "sandbox_accounting";
  display_name: string;
  status: "connected" | "disconnected" | "error";
  scopes: string[];
  account_label: string;
  is_test_adapter: boolean;
  connected_at: string;
  disconnected_at: string | null;
  last_synced_at: string | null;
  last_error: string;
  has_credentials: boolean;
  source_key: string;
}

export interface ImportRow {
  line: number;
  data: Record<string, any>;
  errors: string[];
  status: "valid" | "invalid" | "new" | "duplicate" | "changed";
  previous?: Record<string, any>;
}

export interface ImportBatch {
  id: string;
  connection: string;
  connection_name: string;
  status: "preview" | "committed" | "discarded";
  filename: string;
  rows: ImportRow[];
  summary: Record<string, number>;
  created_at: string;
  committed_at: string | null;
}

export interface Forecast {
  id: string;
  status: "shown" | "suppressed" | "ineligible";
  reason: string;
  method: string;
  baseline: string;
  currency: string;
  history_start: string | null;
  history_end: string | null;
  months_used: number;
  series: { month: string; value: string | null; known: boolean }[];
  backtest: { month: string; actual: string; method_prediction: string; baseline_prediction: string; method_error: string; baseline_error: string }[];
  mae_method: string | null;
  mae_baseline: string | null;
  forecast_month: string | null;
  forecast_value: string | null;
  uncertainty: { low?: string; high?: string; mae?: string; basis?: string };
  limitations: string[];
  thresholds: Record<string, number>;
  created_at: string;
}

export interface SystemStatus {
  demo_mode: boolean;
  paid_calls_enabled: boolean;
  llm: { provider: string; available: boolean; reason?: string; message?: string; model?: string };
  search: { provider: string; available: boolean; reason?: string; message?: string; demo?: boolean };
  search_failure_simulated: boolean;
  dev_tools: boolean;
  limits: Record<string, number>;
  usage_today: { llm_calls: number; search_calls: number; tokens: number };
  requirements_coverage: { country: string; states: string[]; description: string };
  worker: { queued_jobs: number; running_jobs: number; eager_mode: boolean };
  sandbox_connector_enabled: boolean;
}
