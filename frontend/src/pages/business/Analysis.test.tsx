import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { authenticated, mockApi, renderWithProviders } from "@/test/utils";
import Analysis from "./Analysis";

function makeBusiness(confirmed: boolean) {
  return {
    id: "biz1",
    name: "Cheddy Shop",
    short_id: "BUS-DD630E4E",
    currency: "INR",
    locale: "en-IN",
    timezone: "Asia/Kolkata",
    status: "active",
    onboarding_status: confirmed ? "confirmed" : "in_progress",
    completeness: 0.7,
    latest_revision: 1,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-18T10:00:00Z",
    profile: {
      facts: {},
      canonical: {},
      state: {
        draft_revision: 1,
        completeness: 0.7,
        latest_version: confirmed ? { id: "pv1", revision: 1 } : null,
        has_unconfirmed_changes: false,
        pending_changes: [],
      },
    },
  };
}

let currentBusiness = makeBusiness(false);

vi.mock("./BusinessLayout", () => ({
  useBusinessContext: () => ({ business: currentBusiness, refetch: vi.fn() }),
}));

describe("Analysis page", () => {
  it("shows profile confirmation banner and disables Run analysis when unconfirmed", async () => {
    currentBusiness = makeBusiness(false);
    mockApi([
      authenticated,
      { path: "/api/businesses/biz1/analysis-runs/", body: { ok: true, data: [] } },
    ]);

    renderWithProviders(<Analysis />, {
      route: "/app/b/biz1/analysis",
      path: "/app/b/:businessId/analysis",
      stubs: ["/app/b/:businessId/profile"],
    });

    expect(await screen.findByText("Confirm your business profile before running analysis.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Review profile/i })).toHaveAttribute("href", "/app/b/biz1/profile");
    expect(screen.getByText("5 selected")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Run analysis/i })).toBeDisabled();
  });

  it("toggles cards, supports Clear all / Select all, and submits goals + question when confirmed", async () => {
    currentBusiness = makeBusiness(true);
    let postedBody: unknown = null;
    mockApi([
      authenticated,
      { path: "/api/businesses/biz1/analysis-runs/", method: "GET", body: { ok: true, data: [] } },
      {
        path: "/api/businesses/biz1/analysis-runs/",
        method: "POST",
        handler: (init) => {
          postedBody = init?.body ? JSON.parse(String(init.body)) : null;
          return new Response(
            JSON.stringify({
              ok: true,
              data: {
                id: "run-1",
                status: "queued",
                goals: ["competitors", "financials", "requirements", "roadmap"],
                trigger: "manual",
                profile_revision: 1,
                is_demo: false,
                created_at: "2026-12-20T10:00:00Z",
                modules: [],
              },
            }),
            { status: 201, headers: { "Content-Type": "application/json" } },
          );
        },
      },
    ]);

    renderWithProviders(<Analysis />, {
      route: "/app/b/biz1/analysis",
      path: "/app/b/:businessId/analysis",
      stubs: ["/app/b/:businessId/analysis/:runId"],
    });

    expect(await screen.findByText("Ready to run analysis")).toBeInTheDocument();
    expect(screen.queryByText("Confirm your business profile before running analysis.")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Clear all" }));
    expect(screen.getByText("0 selected")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Run analysis/i })).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: "Select all" }));
    expect(screen.getByText("5 selected")).toBeInTheDocument();

    const marketCheckbox = screen.getByLabelText(/Market/i);
    fireEvent.click(marketCheckbox);
    expect(screen.getByText("4 selected")).toBeInTheDocument();

    const textarea = screen.getByLabelText(/Specific question/i);
    fireEvent.change(textarea, { target: { value: "Is there demand near Benz Circle?" } });

    fireEvent.click(screen.getByRole("button", { name: /Run analysis/i }));
    expect(await screen.findByTestId("location")).toHaveTextContent("/app/b/biz1/analysis/run-1");
    expect(postedBody).toEqual({
      goals: ["competitors", "financials", "requirements", "roadmap"],
      question: "Is there demand near Benz Circle?",
      profile_version_id: "pv1",
    });
  });

  it("restores completed analysis on refresh without triggering a new run", async () => {
    currentBusiness = makeBusiness(true);
    localStorage.removeItem("guidai.analysis.draft.biz1");
    mockApi([
      authenticated,
      {
        path: "/api/businesses/biz1/analysis-runs/",
        method: "GET",
        body: {
          ok: true,
          data: [
            {
              id: "run-done",
              business_id: "biz1",
              profile_version: "pv1",
              profile_revision: 1,
              goals: ["market"],
              question: "",
              trigger: "user",
              status: "completed",
              routing: {},
              summary: { message: "All done" },
              external_calls_used: 1,
              pass_count: 1,
              is_demo: false,
              is_outdated: false,
              created_at: "2026-12-20T10:00:00Z",
              started_at: "2026-12-20T10:00:01Z",
              finished_at: "2026-12-20T10:00:10Z",
              report_id: "rep-1",
              modules: [
                { id: "m1", run: "run-done", agent_key: "market_research", label: "Market Research", status: "completed", attempt: 1, is_current: true, input_version: "1", error: {}, warnings: [], missing_inputs: [], prompt_version: "v1", schema_version: "v1", provider: {}, external_calls: 1, is_demo: false, created_at: "2026-12-20T10:00:00Z", started_at: null, finished_at: null, duration_ms: 1000 },
              ],
            },
          ],
        },
      },
    ]);

    renderWithProviders(<Analysis />, {
      route: "/app/b/biz1/analysis",
      path: "/app/b/:businessId/analysis",
      stubs: ["/app/b/:businessId/reports/:reportId", "/app/b/:businessId/analysis/:runId"],
    });

    expect(await screen.findByText("Latest business analysis is complete")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /View report/i })).toHaveAttribute("href", "/app/b/biz1/reports/rep-1");
    expect(screen.getByRole("button", { name: /Run new analysis/i })).toBeInTheDocument();
  });
});
