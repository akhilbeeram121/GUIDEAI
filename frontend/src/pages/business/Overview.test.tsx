import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { toast } from "sonner";
import { describe, expect, it, vi } from "vitest";

import { authenticated, envelope, mockApi, renderWithProviders } from "@/test/utils";
import Overview from "./Overview";

const mockBusiness = {
  id: "biz-1",
  short_id: "BUS-BIZ1",
  name: "Bean & Bloom",
  currency: "INR",
  locale: "en-IN",
  timezone: "Asia/Kolkata",
  status: "active",
  onboarding_status: "confirmed" as const,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-18T00:00:00Z",
  completeness: 1,
  latest_revision: 1,
  location: "Kakinada",
  profile: { facts: {}, canonical: {}, state: { draft_revision: 1, completeness: 1, latest_version: null, has_unconfirmed_changes: false, pending_changes: [] } },
};

let currentBusiness = { ...mockBusiness };

vi.mock("./BusinessLayout", () => ({
  useBusinessContext: () => ({ business: currentBusiness, refetch: vi.fn() }),
}));

const activeOverviewPayload = {
  user: { id: "u-1", email: "arjun@example.com", full_name: "Arjun Rao", first_name: "Arjun" },
  onboarding: { status: "confirmed", completed_fields: 12, total_fields: 12, percent: 100, completeness: 1 },
  financial_overview: {
    currency: "INR",
    has_actual_records: true,
    has_projections: false,
    projected_monthly: { revenue: null, expenses: null },
    periods: {
      monthly: {
        summary: { period_key: "2026-06", period_label: "Jun 2026", revenue: "80000.00", expenses: "50000.00", net_profit: "30000.00" },
        series: [
          { key: "2026-05", label: "May 2026", revenue: 60000, expenses: 40000, net_profit: 20000, projected_revenue: null, projected_expenses: null },
          { key: "2026-06", label: "Jun 2026", revenue: 80000, expenses: 50000, net_profit: 30000, projected_revenue: null, projected_expenses: null },
        ],
      },
      quarterly: {
        summary: { period_key: "2026-Q2", period_label: "Q2 2026", revenue: "140000.00", expenses: "90000.00", net_profit: "50000.00" },
        series: [],
      },
      yearly: {
        summary: { period_key: "2026", period_label: "2026", revenue: "140000.00", expenses: "90000.00", net_profit: "50000.00" },
        series: [],
      },
    },
  },
  analysis_progress: {
    completed_count: 4,
    total_count: 6,
    percent: 67,
    all_complete: false,
    next_module: { key: "compliance_review", label: "Compliance review", route: "requirements" },
    modules: [
      { key: "business_profile", label: "Business profile", route: "profile", completed: true },
      { key: "market_research", label: "Market research", route: "market", completed: true },
      { key: "competitor_analysis", label: "Competitor analysis", route: "competitors", completed: true },
      { key: "financial_analysis", label: "Financial analysis", route: "financials", completed: true },
      { key: "compliance_review", label: "Compliance review", route: "requirements", completed: false },
      { key: "growth_strategy", label: "Growth strategy", route: "roadmap", completed: false },
    ],
  },
  upcoming_tasks: {
    has_roadmap: true,
    all_tasks_complete: false,
    items: [
      {
        id: "task-1",
        title: "Compare local café prices",
        description: "Check 5 nearby cafés.",
        category: "Competitor analysis",
        phase: "days_1_30",
        priority: "high",
        status: "not_started",
        due_date: "2026-12-20",
        due_status: "today",
        due_label: "Today",
        due_start_day: 1,
        due_end_day: 5,
        rationale: "Set competitive pricing.",
        success_criteria: "5 cafés recorded.",
        dependencies: [],
      },
    ],
  },
  notification_count: 2,
  profile_version: { id: "pv-1", revision: 1, data: {} },
  latest_report: { id: "rep-1", version: 1, status: "complete", created_at: "2026-12-18T10:00:00Z", is_demo: false, stale: false },
  latest_run: null,
  insights: [],
  risks: [],
  next_actions: [],
  tasks: { total: 3, completed: 1, blocked: 0, in_progress: 0 },
  roadmap: { version: 1, day: 5, start_date: "2026-12-15" },
};

describe("Overview dashboard", () => {
  it("renders personalized welcome, 6 modules, financials, analysis progress, and upcoming tasks", async () => {
    currentBusiness = { ...mockBusiness };
    mockApi([
      authenticated,
      { path: "/api/businesses/biz-1/overview/", body: envelope(activeOverviewPayload) },
      { path: "/api/tasks/task-1/", method: "PATCH", body: envelope({ id: "task-1", status: "completed" }) },
    ]);

    renderWithProviders(<Overview />, {
      route: "/app/b/biz-1",
      path: "/app/b/:businessId",
      stubs: ["/app/b/:businessId/profile", "/app/b/:businessId/market", "/app/b/:businessId/competitors", "/app/b/:businessId/financials", "/app/b/:businessId/requirements", "/app/b/:businessId/roadmap"],
    });

    expect(await screen.findByRole("heading", { level: 1, name: "Welcome back, Arjun" })).toBeInTheDocument();
    expect(screen.getByPlaceholderText("Ask about your business, market or finances")).toBeInTheDocument();

    // 6 Quick access modules
    expect(screen.getByRole("link", { name: "Business profile" })).toHaveAttribute("href", "/app/b/biz-1/profile");
    expect(screen.getByRole("link", { name: "Market research" })).toHaveAttribute("href", "/app/b/biz-1/market");
    expect(screen.getByRole("link", { name: "Competitors" })).toHaveAttribute("href", "/app/b/biz-1/competitors");
    expect(screen.getByRole("link", { name: "Financials" })).toHaveAttribute("href", "/app/b/biz-1/financials");
    expect(screen.getByRole("link", { name: "Compliance" })).toHaveAttribute("href", "/app/b/biz-1/requirements");
    expect(screen.getByRole("link", { name: "Growth strategy" })).toHaveAttribute("href", "/app/b/biz-1/roadmap");

    // Financial metrics
    expect(screen.getByText("₹80,000")).toBeInTheDocument();
    expect(screen.getByText("₹50,000")).toBeInTheDocument();
    expect(screen.getByText("₹30,000")).toBeInTheDocument();

    // Analysis progress
    expect(screen.getByText("4 of 6 complete")).toBeInTheDocument();
    expect(screen.getByText("Compliance review")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Continue" })).toHaveAttribute("href", "/app/b/biz-1/requirements");

    // Upcoming tasks & completion
    expect(screen.getByText("Compare local café prices")).toBeInTheDocument();
    expect(screen.getByText("Today")).toBeInTheDocument();
    const toastSpy = vi.spyOn(toast, "success");
    const checkbox = screen.getByRole("checkbox", { name: 'Mark "Compare local café prices" complete' });
    await userEvent.click(checkbox);
    await waitFor(() => {
      expect(toastSpy).toHaveBeenCalledWith("Task marked complete", expect.objectContaining({ action: expect.any(Object) }));
    });
  });

  it("adapts to first-time user with empty states", async () => {
    currentBusiness = { ...mockBusiness, onboarding_status: "not_started" as unknown as "confirmed" };
    mockApi([
      authenticated,
      {
        path: "/api/businesses/biz-1/overview/",
        body: envelope({
          ...activeOverviewPayload,
          onboarding: { status: "not_started", completed_fields: 0, total_fields: 12, percent: 0, completeness: 0 },
          financial_overview: {
            ...activeOverviewPayload.financial_overview,
            has_actual_records: false,
            periods: {
              monthly: { summary: { period_key: null, period_label: null, revenue: null, expenses: null, net_profit: null }, series: [] },
              quarterly: { summary: { period_key: null, period_label: null, revenue: null, expenses: null, net_profit: null }, series: [] },
              yearly: { summary: { period_key: null, period_label: null, revenue: null, expenses: null, net_profit: null }, series: [] },
            },
          },
          upcoming_tasks: { has_roadmap: false, all_tasks_complete: false, items: [] },
        }),
      },
    ]);

    renderWithProviders(<Overview />, {
      route: "/app/b/biz-1",
      path: "/app/b/:businessId",
      stubs: ["/app/b/:businessId/onboarding", "/app/b/:businessId/financials", "/app/b/:businessId/performance", "/app/b/:businessId/roadmap"],
    });

    expect(await screen.findByRole("heading", { level: 1, name: "Welcome to GuidAI" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Start business setup/ })).toHaveAttribute("href", "/app/b/biz-1/onboarding");
    expect(screen.getByText("No financial records available yet.")).toBeInTheDocument();
    expect(screen.getByText("Create your business roadmap to start tracking tasks.")).toBeInTheDocument();
  });
});
