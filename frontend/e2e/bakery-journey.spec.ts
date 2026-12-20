import fs from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { BAKERY_FIRST_ANSWER, capture, createBusiness, register, uniqueEmail, waitForRunToFinish } from "./helpers";

/** PRD §27.3: the pre-launch bakery with a ₹2,00,000 budget, end to end through the browser. */

const conversation = (page: Page) => page.locator('ol[aria-label="Briefing conversation"] > li');

async function expectLatestReply(page: Page, text: string | RegExp) {
  await expect(page.getByText("Reading your answer…")).toBeHidden();
  await expect(conversation(page).last()).toContainText(text);
}

async function answer(page: Page, text: string, next: string | RegExp) {
  await page.locator("#answer").fill(text);
  await page.locator("#answer").press("Enter");
  await expectLatestReply(page, next);
}

test("pre-launch bakery: briefing, correction, analysis, report, tasks, revision and PDF", async ({ page }) => {
  test.setTimeout(300_000);
  await register(page, uniqueEmail("bakery"));
  const businessId = await createBusiness(page, "Sweet Crust Bakery");
  const base = `/app/b/${businessId}`;

  await test.step("conversational briefing asks one question at a time and keeps unknowns unknown (FR-002–FR-004)", async () => {
    await expect(conversation(page).last()).toContainText("Tell me about your business idea.");
    await answer(page, BAKERY_FIRST_ANSWER, "What stage is the business at");
    const facts = page.locator("aside").filter({ hasText: "What I have so far" });
    await expect(facts).toContainText("Vijayawada");
    await expect(facts).toContainText("₹2,00,000");
    await expect(facts).toContainText("bread, cakes, puffs");

    // Quick replies: a single-choice option and a multi-select confirmed together.
    await page.getByRole("button", { name: "Pre-launch — preparing to open" }).click();
    await expectLatestReply(page, "What do you most want help with right now?");
    await page.getByRole("button", { name: "Estimate costs and profitability" }).click();
    await page.getByRole("button", { name: "Understand licences and requirements" }).click();
    await expect(page.getByRole("button", { name: "Estimate costs and profitability" })).toHaveAttribute("aria-pressed", "true");
    await page.getByRole("button", { name: "Confirm selection" }).click();
    await expectLatestReply(page, "Who are your target customers");

    await answer(page, "Families, students and office workers nearby. Walk-in shop sales and WhatsApp orders.", "how big is the shop");
    await capture(page, "03-onboarding-conversation");
    await answer(page, "About 400 square feet", "What equipment do you already have");
    await page.getByRole("button", { name: "Not sure" }).click();
    await expectLatestReply(page, /marked that as unknown/);
    await expect(conversation(page).last()).toContainText("How much can you produce or serve per day");
    await answer(page, "About 120 loaves a day", "What opening hours are you planning?");

    // Back / edit: the previous question is asked again and the new answer replaces the old one.
    await page.getByRole("button", { name: "Back / edit previous answer" }).click();
    await expectLatestReply(page, /revisit this\. How much can you produce/);
    await answer(page, "About 150 loaves a day", "What opening hours are you planning?");
    await answer(page, "8 am to 9 pm, every day", "selling price and the variable cost per unit");
    await answer(page, "Bread sells for ₹40 a loaf and the variable cost is ₹20 per loaf.", "Saved as editable financial assumptions");
    await expect(page.getByText("Your business details are ready. Let's review your profile before starting the analysis.")).toBeVisible();
    await expect(facts).toContainText("150 loaves a day");
    await expect(facts).not.toContainText("120 loaves a day");
  });

  await test.step("profile review: correct the budget, survive a reload, confirm version 1 (FR-005)", async () => {
    await page.getByRole("link", { name: "Review and confirm" }).click();
    await expect(page).toHaveURL(`${base}/profile`);
    await expect(page.locator('[data-field="location.city"]')).toContainText("Vijayawada");
    await expect(page.locator('[data-field="budget.amount"]')).toContainText("₹2,00,000");
    await expect(page.locator('[data-field="equipment"]')).toContainText("Unknown");
    await expect(page.locator('[data-field="target_customers"]')).toContainText("students");

    await page.getByRole("button", { name: "Edit Budget" }).click();
    await page.locator("#edit-budget-amount").fill("-5");
    await page.locator('[data-field="budget.amount"]').getByRole("button", { name: "Save" }).click();
    await expect(page.locator("#edit-budget-amount-error")).toHaveText("Enter a number that is zero or more.");
    await page.locator("#edit-budget-amount").fill("1,80,000");
    await page.locator('[data-field="budget.amount"]').getByRole("button", { name: "Save" }).click();
    await expect(page.locator('[data-field="budget.amount"]')).toContainText("₹1,80,000");

    await page.reload();
    await expect(page.locator('[data-field="budget.amount"]')).toContainText("₹1,80,000");
    await capture(page, "04-profile-review");

    await page.getByRole("button", { name: "Confirm profile" }).click();
    await expect(page).toHaveURL(`${base}/analysis`);
    await expect(page.getByText("Profile version 1 confirmed")).toBeVisible();
  });

  await test.step("financial inputs: briefing assumptions plus monthly volume and fixed costs (FR-010)", async () => {
    await page.goto(`${base}/financials`);
    await page.getByRole("tab", { name: "Assumptions" }).click();
    await expect(page.getByRole("cell", { name: "Selling price — bread", exact: true })).toBeVisible();
    await expect(page.getByRole("row").filter({ hasText: "Selling price — bread" })).toContainText("₹40.00");
    await expect(page.getByRole("row").filter({ hasText: "Variable cost — bread" })).toContainText("₹20.00");

    await page.getByRole("button", { name: "Add", exact: true }).click();
    await page.locator("#a-category").selectOption("volume");
    await page.locator("#a-label").fill("Loaves per month");
    await page.locator("#a-product").fill("bread");
    await page.locator("#a-amount").fill("1,500");
    await page.getByRole("button", { name: "Add assumption" }).click();
    await expect(page.getByRole("row").filter({ hasText: "Loaves per month" })).toContainText("1,500");

    await page.getByRole("button", { name: "Add", exact: true }).click();
    await page.locator("#a-category").selectOption("fixed_cost");
    await page.locator("#a-label").fill("Rent, salaries and utilities");
    await page.locator("#a-amount").fill("-25000");
    await page.getByRole("button", { name: "Add assumption" }).click();
    await expect(page.locator("#a-amount-error")).toHaveText("Must not be negative.");
    await page.locator("#a-amount").fill("25000");
    await page.getByRole("button", { name: "Add assumption" }).click();
    await expect(page.getByRole("row").filter({ hasText: "Rent, salaries and utilities" })).toContainText("₹25,000.00");

    await page.getByRole("button", { name: "Add", exact: true }).click();
    await page.locator("#a-category").selectOption("startup_cost");
    await page.locator("#a-label").fill("Oven, renovation and deposit");
    await page.locator("#a-amount").fill("1,70,000");
    await page.getByRole("button", { name: "Add assumption" }).click();
    await expect(page.getByRole("row").filter({ hasText: "Oven, renovation and deposit" })).toContainText("₹1,70,000.00");
  });

  let reportUrl = "";
  await test.step("orchestrated analysis runs every module and labels demo research (FR-006–FR-012)", async () => {
    await page.goto(`${base}/analysis`);
    await expect(page.getByRole("heading", { name: "Analysis areas" })).toBeVisible();
    await expect(page.getByText("5 selected", { exact: true })).toBeVisible();
    await page.locator("#analysis-question").fill("Is there demand for custom cakes near Benz Circle?");
    await page.getByRole("button", { name: "Run analysis" }).click();
    await expect(page).toHaveURL(/\/analysis\/[0-9a-f-]+$/);
    await waitForRunToFinish(page);
    for (const module of ["business_understanding", "financial_feasibility", "business_requirements", "strategy_roadmap"]) {
      await expect(page.locator(`[data-module="${module}"]`)).toHaveAttribute("data-status", "completed");
    }
    for (const module of ["market_research", "competitor_intelligence"]) {
      await expect(page.locator(`[data-module="${module}"]`)).toHaveAttribute("data-status", /completed|partial/);
    }
    await expect(page.getByText("Demo data").first()).toBeVisible();
    await capture(page, "05-analysis-run");
    const runUrl = page.url();
    // Run history lists the run with its module states (PRD §28 phase 1 check).
    await page.goto(`${base}/analysis`);
    const history = page.getByRole("region", { name: "Execution history" });
    await expect(history.getByRole("listitem")).toHaveCount(1);
    await expect(history.getByRole("listitem").first()).toContainText("Business Understanding: completed");
    await history.getByRole("link", { name: "Details" }).click();
    await expect(page).toHaveURL(runUrl);
    await page.getByRole("link", { name: "Open report" }).click();
    await expect(page).toHaveURL(/\/reports\/[0-9a-f-]+$/);
    reportUrl = page.url();
  });

  await test.step("report: sourced market findings with limitations, transparent numbers, labelled requirements (FR-008–FR-013)", async () => {
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("tabpanel")).toContainText("Limitations and data gaps");
    await expect(page.getByRole("tabpanel").getByText("Demo data").first()).toBeVisible();
    await expect(page.getByRole("tabpanel").getByRole("link", { name: /example\.org|\[Demo\]/ }).first()).toBeVisible();
    await capture(page, "06-report-market");

    await page.getByRole("tab", { name: "Financials" }).click();
    const metric = (key: string) => page.getByRole("tabpanel").locator(`[data-metric="${key}"]`).first();
    await expect(metric("contribution_per_unit")).toContainText("₹20.00");
    await expect(metric("contribution_margin_ratio")).toContainText("50.0%");
    await expect(metric("revenue")).toContainText("₹60,000.00");
    await expect(metric("operating_profit")).toContainText("₹5,000.00");
    await expect(metric("break_even_units")).toContainText("1,250");
    await metric("contribution_per_unit").getByText("Formula").click();
    await expect(metric("contribution_per_unit")).toContainText(/price/i);
    await capture(page, "07-report-financials");

    await page.getByRole("tab", { name: "Requirements" }).click();
    const fssai = page.getByRole("tabpanel").locator('[data-requirement="fssai-registration-licence"]');
    await expect(fssai).toContainText("Mandatory — verified");
    await expect(fssai.getByRole("link").first()).toHaveAttribute("href", /fssai\.gov\.in/);
    await expect(page.getByRole("tabpanel").locator('[data-requirement="gst-registration"]')).toContainText("Conditional");
    await expect(page.getByRole("tabpanel")).toContainText("General guidance, not a legal determination");
    await capture(page, "08-report-requirements");

    await page.getByRole("tab", { name: "Roadmap" }).click();
    await expect(page.getByRole("tabpanel")).toContainText("Days 1–30");
    await page.getByRole("tab", { name: /Evidence/ }).click();
    await expect(page.getByRole("tabpanel").locator("ol > li").first()).toContainText("accessed");
  });

  await test.step("PDF export downloads a real PDF (FR-018)", async () => {
    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export PDF" }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toMatch(/\.pdf$/);
    const file = await download.path();
    const header = fs.readFileSync(file).subarray(0, 5).toString();
    expect(header).toBe("%PDF-");
    expect(fs.statSync(file).size).toBeGreaterThan(2000);
  });

  await test.step("tasks: blocking needs a reason and persists (FR-015)", async () => {
    await page.goto(`${base}/tasks`);
    await expect(page.getByRole("heading", { level: 1, name: "Tasks" })).toBeVisible();
    const first = page.getByRole("button", { name: /^Edit task / }).first();
    const title = (await first.getAttribute("data-task-title")) ?? "";
    await first.click();
    await page.locator("#t-status").selectOption("blocked");
    await page.getByRole("button", { name: "Save task" }).click();
    await expect(page.locator("#t-blocked-error")).toHaveText("Explain what is blocking this task.");
    await page.locator("#t-blocked").fill("Waiting for the landlord's NOC");
    await page.getByRole("button", { name: "Save task" }).click();
    await expect(page.getByText("Task updated")).toBeVisible();
    const card = page.getByRole("button", { name: `Edit task ${title}` });
    await expect(card).toContainText("Blocked: Waiting for the landlord's NOC");
    await page.reload();
    await expect(page.getByRole("button", { name: `Edit task ${title}` })).toContainText("Blocked: Waiting for the landlord's NOC");
    await page.locator("#task-filter").selectOption("blocked");
    await expect(page.getByRole("button", { name: /^Edit task / })).toHaveCount(1);
    await capture(page, "09-tasks");
  });

  await test.step("roadmap revision is proposed with reasons and needs approval (FR-017)", async () => {
    await page.goto(`${base}/roadmap`);
    await expect(page.getByRole("heading", { name: "30/60/90-day roadmap" })).toBeVisible();
    await expect(page.getByText(/Version 1 · started/)).toBeVisible();
    await page.locator("#revision-note").fill("The landlord NOC is delayed by two weeks.");
    await page.getByRole("button", { name: "Request a revised plan" }).click();
    await expect(page.getByText(/Proposed revision — version 2/)).toBeVisible({ timeout: 60_000 });
    await capture(page, "10-roadmap-revision");
    await page.getByRole("button", { name: "Approve revision" }).click();
    await expect(page.getByText(/Version 2 · started/)).toBeVisible();
    await expect(page.getByText(/Proposed revision/)).toBeHidden();
  });

  await test.step("saved reports list every version and keep the original snapshot (FR-013, FR-018)", async () => {
    await page.goto(`${base}/reports`);
    await expect(page.locator('[data-report-version="1"]')).toBeVisible();
    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download PDF of version 1" }).click();
    expect((await downloadPromise).suggestedFilename()).toMatch(/\.pdf$/);
    await page.goto(reportUrl);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.goto(base);
    await expect(page.getByRole("button", { name: /Sweet Crust Bakery/ })).toBeVisible();
    await expect(page.getByText(/bakery · Vijayawada, Andhra Pradesh · .* · Profile v1/)).toBeVisible();
    await expect(page.getByRole("status").filter({ hasText: "Loading" })).toHaveCount(0);
    await capture(page, "11-overview");
  });
});
