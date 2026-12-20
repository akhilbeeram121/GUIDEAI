import fs from "node:fs";
import { expect, test } from "@playwright/test";
import {
  apiAddBakeryAssumptions,
  apiGet,
  apiOnboardBakery,
  apiRunAnalysis,
  apiSend,
  capture,
  register,
  runAnalysisFromUi,
  setSearchOutage,
  uniqueEmail,
} from "./helpers";

/** PRD §27.3 step 4 and §27.4 steps 3–4 (FR-008, FR-009, FR-011, FR-013, FR-017, FR-018). */

test.afterEach(async ({ page }) => {
  // The outage switch is server-wide, so always restore it.
  await setSearchOutage(page, false).catch(() => undefined);
});

test("search outage: finance survives, gaps are disclosed, a retry keeps successful work (PRD §27.3 step 4)", async ({ page }) => {
  test.setTimeout(180_000);
  await register(page, uniqueEmail("outage"));
  const businessId = await apiOnboardBakery(page);
  await apiAddBakeryAssumptions(page, businessId);

  await page.goto("/app/account");
  await page.getByRole("button", { name: "Simulate search outage" }).click();
  await expect(page.getByText("Search outage simulated (demo mode).")).toBeVisible();
  await expect(page.getByRole("button", { name: "Restore search" })).toBeVisible();

  const runId = await runAnalysisFromUi(page, businessId);
  const market = page.locator('[data-module="market_research"]');
  const finance = page.locator('[data-module="financial_feasibility"]');
  await expect(market).toHaveAttribute("data-status", "failed");
  await expect(page.locator('[data-module="competitor_intelligence"]')).toHaveAttribute("data-status", /failed|partial|needs_input/);
  await expect(finance).toHaveAttribute("data-status", "completed");
  await expect(page.locator('[data-module="business_requirements"]')).toHaveAttribute("data-status", "completed");
  await expect(page.getByText("Analysis finished with gaps")).toBeVisible();
  await capture(page, "15-search-outage-run");

  // The saved report discloses the gap and keeps the finance results.
  await page.getByRole("link", { name: "Open report" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: "Market Research" })).toContainText("Failed");
  await expect(page.getByText("Market research unavailable")).toBeVisible();
  await expect(page.getByRole("tabpanel")).toContainText("GuidAI does not substitute invented research");
  await page.getByRole("tab", { name: "Financials" }).click();
  await expect(page.getByRole("tabpanel").locator('[data-metric="contribution_per_unit"]').first()).toContainText("₹20.00");

  // Restore search and retry only the failed module.
  await page.goto("/app/account");
  await page.getByRole("button", { name: "Restore search" }).click();
  await expect(page.getByText("Search restored.")).toBeVisible();
  await page.goto(`/app/b/${businessId}/analysis/${runId}`);
  await market.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByText("Retry started. Successful sections are kept.")).toBeVisible();
  await expect(market).toHaveAttribute("data-status", "completed", { timeout: 75_000 });
  await expect(market).toContainText("Attempt 2");
  await expect(finance).toHaveAttribute("data-status", "completed");
  await expect(finance).not.toContainText("Attempt");

  // Each pass saves a new report version; the first one is kept.
  await page.goto(`/app/b/${businessId}/reports`);
  await expect(page.locator('[data-report-version="1"]')).toBeVisible();
  await expect(page.locator('[data-report-version="2"]')).toBeVisible();
});

test("roadmap revisions: reject keeps the plan, approve preserves completed tasks; versions compare and export (PRD §27.4 step 3)", async ({ page }) => {
  test.setTimeout(180_000);
  await register(page, uniqueEmail("revise"));
  const businessId = await apiOnboardBakery(page);
  await apiAddBakeryAssumptions(page, businessId);
  await apiRunAnalysis(page, businessId, ["financials", "requirements", "roadmap"]);
  const [done] = await apiGet<any[]>(page, `/businesses/${businessId}/tasks/`);
  await apiSend(page, "PATCH", `/tasks/${done.id}/`, { status: "completed" });

  await page.goto(`/app/b/${businessId}/roadmap`);
  await expect(page.getByText(/Version 1 · started/)).toBeVisible();
  for (const phase of ["Days 1–30", "Days 31–60", "Days 61–90"]) await expect(page.getByRole("heading", { name: new RegExp(phase) })).toBeVisible();

  await page.getByRole("button", { name: "Request a revised plan" }).click();
  await expect(page.getByText(/Proposed revision — version 2/)).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText("Proposal rejected. Your current plan is unchanged.")).toBeVisible();
  await expect(page.getByText(/Version 1 · started/)).toBeVisible();
  await expect(page.getByText(/Proposed revision/)).toBeHidden();

  await page.locator("#revision-note").fill("The supplier delayed the oven delivery by a week.");
  await page.getByRole("button", { name: "Request a revised plan" }).click();
  await expect(page.getByText(/Proposed revision — version 3/)).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/task\(s\) unchanged\./)).toBeVisible();
  await page.getByRole("button", { name: "Approve revision" }).click();
  await expect(page.getByText("Revised plan approved. Completed tasks were preserved.")).toBeVisible();
  await expect(page.getByText(/Version 3 · started/)).toBeVisible();
  const history = page.getByRole("list").filter({ hasText: "Version 2" });
  await expect(history.getByRole("listitem").filter({ hasText: "Version 2" })).toContainText("rejected");
  await expect(history.getByRole("listitem").filter({ hasText: "Version 3" })).toContainText("approved");
  const preserved = (await apiGet<any[]>(page, `/businesses/${businessId}/tasks/`)).find((t) => t.id === done.id);
  expect(preserved?.status).toBe("completed");

  // Compare the first and the latest report versions, and export both as PDF.
  await page.goto(`/app/b/${businessId}/reports`);
  const versions = page.locator("[data-report-version]");
  await expect.poll(() => versions.count()).toBeGreaterThanOrEqual(2);
  const latest = await versions.first().getAttribute("data-report-version");
  await page.locator("#compare-base").selectOption({ label: "Version 1" });
  await page.locator("#compare-target").selectOption({ label: `Version ${latest}` });
  await expect(page.getByText("Profile changes")).toBeVisible();
  await expect(page.getByText("Same profile")).toBeVisible();
  await expect(page.getByText("Roadmap tasks", { exact: false }).first()).toBeVisible();
  for (const version of ["1", latest!]) {
    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: `Download PDF of version ${version}` }).click();
    const file = await (await downloadPromise).path();
    expect(fs.readFileSync(file).subarray(0, 5).toString()).toBe("%PDF-");
  }
});

test("competitors are saved and removed while old reports keep them; the library shows review dates and coverage gaps (PRD §27.4 step 4)", async ({ page }) => {
  test.setTimeout(150_000);
  await register(page, uniqueEmail("rivals"));
  const businessId = await apiOnboardBakery(page);

  await page.goto(`/app/b/${businessId}/competitors`);
  await page.locator("#c-name").fill("Baker Street");
  await page.locator("#c-location").fill("Benz Circle, Vijayawada");
  await page.locator("#c-website").fill("bakerstreet");
  await page.getByRole("button", { name: "Add competitor" }).click();
  await expect(page.locator("#c-website-error")).toHaveText("Enter a full URL starting with https://");
  await page.locator("#c-website").fill("https://bakerstreet.example");
  await page.locator("#c-products").fill("bread, cakes");
  await page.getByRole("button", { name: "Add competitor" }).click();
  await expect(page.locator('[data-competitor="Baker Street"]')).toBeVisible();

  const run = await apiRunAnalysis(page, businessId, ["competitors"]);
  const reportUrl = `/app/b/${businessId}/reports/${run.report_id}`;
  await page.goto(reportUrl);
  await page.getByRole("tab", { name: "Competitors" }).click();
  const panel = page.getByRole("tabpanel");
  await expect(panel.getByRole("row").filter({ hasText: "Baker Street" })).toContainText("Added by you");
  // A competitor claim taken from a source links to that source.
  const sourced = panel.getByRole("row").filter({ hasText: "From sources" }).first();
  await expect(sourced.getByRole("link").first()).toHaveAttribute("href", /^https:\/\//);
  await capture(page, "16-report-competitors");

  await page.goto(`/app/b/${businessId}/competitors`);
  await page.getByRole("button", { name: "Remove Baker Street" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(page.locator('[data-competitor="Baker Street"]')).toHaveCount(0);
  await page.getByRole("switch", { name: "Show removed competitors" }).click();
  await expect(page.locator('[data-competitor="Baker Street"]')).toContainText("Removed");

  await page.goto(reportUrl);
  await page.getByRole("tab", { name: "Competitors" }).click();
  await expect(page.getByRole("tabpanel")).toContainText("Baker Street");

  await page.goto(`/app/b/${businessId}/requirements`);
  await page.locator("#library-q").fill("Do I need an FSSAI licence for my bakery?");
  await page.getByRole("button", { name: "Search" }).click();
  const first = page.getByRole("list", { name: "Library matches" }).getByRole("listitem").first();
  await expect(first).toContainText("FSSAI");
  await expect(first).toContainText(/Reviewed \d{1,2} \w{3} \d{4}/);
  await page.locator("#library-q").fill("aviation fuel permit drones");
  await page.getByRole("button", { name: "Search" }).click();
  await expect(page.getByText("Coverage gap", { exact: true })).toBeVisible();

  // Providers without configuration show an unavailable state instead of a simulated success.
  await page.goto("/app/account");
  await expect(page.getByText("Configuration required")).toBeVisible();
  await expect(page.getByText("Demo fixtures")).toBeVisible();
});
