import { expect, test } from "@playwright/test";
import { apiOnboard, apiRunAnalysis, createBusiness, register, runAnalysisFromUi, uniqueEmail } from "./helpers";

/**
 * PRD §26.2 minimum test profiles in the browser. The pre-launch bakery with a ₹2,00,000 budget is the
 * journey spec; the other four run here. Research comes from labelled demo fixtures (no live provider).
 */

test("home-based handmade products: missing location is asked for, not guessed", async ({ page }) => {
  await register(page, uniqueEmail("handmade"));
  const id = await apiOnboard(page, "Wick & Wax", ["I make handmade candles and soaps at home and sell them on Instagram. Just me, budget ₹25,000."]);
  await page.goto(`/app/b/${id}/profile`);
  await expect(page.locator('[data-field="premises.status"]')).toContainText(/home/i);
  await expect(page.locator('[data-field="location.city"]')).toContainText("Unknown");
  const run = await apiRunAnalysis(page, id, ["market", "competitors", "requirements", "roadmap"]);
  expect(run.status).toBe("partial");
  await page.goto(`/app/b/${id}/analysis/${run.id}`);
  await expect(page.locator('[data-module="competitor_intelligence"]')).toHaveAttribute("data-status", "needs_input");
  await expect(page.locator('[data-module="business_requirements"]')).toHaveAttribute("data-status", "needs_input");
  await expect(page.getByRole("heading", { name: "Information needed to continue" })).toBeVisible();
});

test("existing service business with declining sales: no food licence, diagnosis questions", async ({ page }) => {
  await register(page, uniqueEmail("salon"));
  const id = await apiOnboard(page, "Glow Salon", [
    "We have been running a beauty salon in Guntur, Andhra Pradesh for 3 years. Sales dropped in the last two months; monthly sales were ₹1,20,000. We have 4 staff.",
  ]);
  const run = await apiRunAnalysis(page, id, ["requirements", "roadmap"]);
  await page.goto(`/app/b/${id}/reports/${run.report_id}`);
  await page.getByRole("tab", { name: "Requirements" }).click();
  const panel = page.getByRole("tabpanel");
  await expect(panel.locator('[data-requirement="fssai-registration-licence"]')).toHaveCount(0);
  await expect(panel.locator('[data-requirement="esic-coverage"]')).toContainText("Not applicable based on current information");
  await page.getByRole("tab", { name: "Roadmap" }).click();
  await expect(page.getByRole("tabpanel")).toContainText("Record sales by product for the last three months");

  await page.goto(`/app/b/${id}/chat`);
  await page.getByRole("button", { name: "New conversation" }).first().click();
  await page.locator("#chat-input").fill("Sales fell last month.");
  await page.locator("#chat-input").press("Enter");
  await expect(page.locator('ol[aria-label="Conversation"] > li').last()).toContainText("Routed as “diagnosis”");
});

test("online D2C seller: packaged-goods labelling is conditional and out-of-coverage states are disclosed", async ({ page }) => {
  await register(page, uniqueEmail("d2c"));
  const id = await apiOnboard(page, "Glow Naturals", [
    "I run an online D2C skincare brand selling soaps and lotions on Amazon and my own website to working women. We are based in Bengaluru, Karnataka.",
  ]);
  await page.goto(`/app/b/${id}/profile`);
  await expect(page.locator('[data-field="business_models"]')).toContainText("D2C");
  const run = await apiRunAnalysis(page, id, ["requirements"]);
  await page.goto(`/app/b/${id}/reports/${run.report_id}`);
  await page.getByRole("tab", { name: "Requirements" }).click();
  const panel = page.getByRole("tabpanel");
  await expect(panel.locator('[data-requirement="legal-metrology-packaged"]')).toContainText("Conditional");
  await expect(panel).toContainText("Karnataka");
});

test("incomplete business profile: the briefing keeps unknowns and the analysis asks instead of guessing", async ({ page }) => {
  test.setTimeout(150_000);
  await register(page, uniqueEmail("incomplete"));
  const id = await createBusiness(page, "Food Idea");
  const messages = page.locator('ol[aria-label="Briefing conversation"] > li');
  await page.locator("#answer").fill("I want to start something with food.");
  await page.locator("#answer").press("Enter");
  await expect(page.getByText("Reading your answer…")).toBeHidden();
  const complete = page.getByText("Briefing complete — review and confirm your profile.");
  for (let i = 0; i < 25 && !(await complete.isVisible()); i++) {
    const before = await messages.count();
    await page.getByRole("button", { name: "Not sure" }).click();
    await expect.poll(() => messages.count()).toBeGreaterThanOrEqual(before + 2);
    await expect(page.getByText("Reading your answer…")).toBeHidden();
  }
  await expect(complete).toBeVisible();
  await page.getByRole("link", { name: "Review and confirm" }).click();
  await expect(page.locator('[data-field="location.city"]')).toContainText("Unknown");
  await expect(page.locator('[data-field="budget.amount"]')).toContainText("Unknown");
  await page.getByRole("button", { name: "Confirm profile" }).click();
  await expect(page).toHaveURL(`/app/b/${id}/analysis`);

  await runAnalysisFromUi(page, id, ["Competitors", "Financial feasibility", "Licences & requirements"]);
  for (const module of ["financial_feasibility", "business_requirements", "competitor_intelligence"]) {
    await expect(page.locator(`[data-module="${module}"]`)).toHaveAttribute("data-status", "needs_input");
  }
  await expect(page.locator('[data-module="market_research"]')).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Information needed to continue" })).toBeVisible();
  await page.getByRole("link", { name: "Open report" }).click();
  await expect(page.getByText("Needs input").first()).toBeVisible();
});
