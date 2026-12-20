import fs from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import {
  apiAddBakeryAssumptions,
  apiCreateTask,
  apiGet,
  apiOnboardBakery,
  apiRaw,
  apiRunAnalysis,
  capture,
  createBusiness,
  isoDate,
  login,
  PASSWORD,
  register,
  uniqueEmail,
} from "./helpers";

/** PRD §27.3 steps 2, 3 and 5 and §27.4 steps 1, 2 and 5 (FR-007, FR-014–FR-016, FR-019). */

const chatMessages = (page: Page) => page.locator('ol[aria-label="Conversation"] > li');

async function ask(page: Page, question: string) {
  const before = await chatMessages(page).count();
  await page.locator("#chat-input").fill(question);
  await page.locator("#chat-input").press("Enter");
  await expect(page.getByText("Thinking with your saved context…")).toBeHidden({ timeout: 30_000 });
  await expect.poll(() => chatMessages(page).count()).toBeGreaterThan(before);
  return chatMessages(page).last();
}

test("chat: contribution per loaf runs only the finance specialist and keeps context (FR-007, FR-014)", async ({ page }) => {
  await register(page, uniqueEmail("chat"));
  const businessId = await apiOnboardBakery(page);
  await page.goto(`/app/b/${businessId}/chat`);
  await page.getByRole("button", { name: "New conversation" }).first().click();
  await expect(page).toHaveURL(/\/chat\/[0-9a-f-]+$/);
  const conversationUrl = page.url();

  const first = await ask(page, "At ₹40 selling price and ₹20 variable cost, what is my contribution per loaf?");
  await expect(first).toContainText("contributes ₹20.00 (50.0% contribution margin)");
  await expect(first).toContainText("Routed as “finance” · ran Business Understanding + Financial Feasibility");
  // No research, licensing or planning run was started (PRD §27.3 step 2).
  expect(await apiGet(page, `/businesses/${businessId}/analysis-runs/`)).toHaveLength(0);

  const second = await ask(page, "If I sell 50 loaves and fixed costs are ₹805 in the same day?");
  await expect(second).toContainText("revenue is ₹2,000.00 and total contribution is ₹1,000.00");
  await expect(second).toContainText("operating profit estimate is ₹195.00");
  await expect(second).toContainText("at least 41 loaves per day");
  await capture(page, "12-chat-contribution");

  await page.getByRole("button", { name: "Save these figures as assumptions" }).last().click();
  await expect(page.getByText("Saved as editable financial assumptions.")).toBeVisible();
  const saved = await apiGet<any[]>(page, `/businesses/${businessId}/assumptions/`);
  expect(saved.map((a) => [a.category, Number(a.amount)]).sort()).toEqual([["price", 40], ["variable_cost", 20]]);

  // PRD §27.3 step 3: zero contribution has no finite break-even; a missing cost triggers a question.
  const zero = await ask(page, "What if the variable cost is ₹40 with 50 loaves and fixed costs of ₹805 per day?");
  await expect(zero).toContainText("contributes ₹0.00");
  await expect(zero).toContainText(/no finite break-even/i);

  await page.reload();
  await expect(page).toHaveURL(conversationUrl);
  await expect(chatMessages(page).filter({ hasText: "what is my contribution per loaf?" })).toHaveCount(1);
  await expect(chatMessages(page)).toHaveCount(6);

  await page.getByRole("button", { name: "New conversation" }).first().click();
  await expect(page).not.toHaveURL(conversationUrl);
  // A new conversation reuses the saved price and cost, and asks for the inputs that are still missing.
  await expect(page.getByText("Ask about this business")).toBeVisible();
  const missing = await ask(page, "Can I profit at this price?");
  await expect(missing).toContainText("contributes ₹20.00");
  await expect(missing).toContainText("How many loaves do you expect to sell per month?");
  await expect(missing).toContainText("What are your monthly fixed costs");
});

test("actual records: cash flow from received sales and paid expenses, then a correction (FR-016)", async ({ page }) => {
  await register(page, uniqueEmail("cash"));
  const businessId = await apiOnboardBakery(page);
  const today = isoDate();
  await page.goto(`/app/b/${businessId}/financials`);
  await page.getByRole("tab", { name: "Actuals & cash flow" }).click();
  await expect(page.getByText("No records yet")).toBeVisible();

  await page.locator("#opening").fill("500");
  await page.locator("#opening-date").fill(today);
  await page.locator("form").filter({ has: page.locator("#opening") }).getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Opening cash saved")).toBeVisible();

  const recordForm = page.locator("form").filter({ has: page.locator("#r-amount") });
  async function addRecord(kind: "sale" | "expense", amount: string, { settled = true, estimate = false } = {}) {
    await page.getByRole("button", { name: "Add record" }).first().click();
    await page.locator("#r-kind").selectOption(kind);
    await page.locator("#r-amount").fill(amount);
    await page.locator("#r-date").fill(today);
    await page.locator("#r-settled").selectOption(String(settled));
    if (estimate) await page.locator("#r-nature").selectOption("estimate");
    await recordForm.getByRole("button", { name: "Add record" }).click();
    await expect(recordForm).toHaveCount(0);
  }

  // Validation before anything is written.
  await page.getByRole("button", { name: "Add record" }).first().click();
  await page.locator("#r-amount").fill("0");
  await recordForm.getByRole("button", { name: "Add record" }).click();
  await expect(page.locator("#r-amount-error")).toHaveText("Amount must be greater than zero.");
  await recordForm.getByRole("button", { name: "Cancel" }).click();

  await addRecord("sale", "2000");
  await addRecord("expense", "750");
  await addRecord("sale", "300", { settled: false });
  await addRecord("expense", "100", { estimate: true });

  await expect(page.getByTestId("opening-cash")).toHaveText("₹500.00");
  await expect(page.getByTestId("cash-received")).toHaveText("₹2,000.00");
  await expect(page.getByTestId("cash-paid")).toHaveText("₹750.00");
  await expect(page.getByTestId("net-cash-movement")).toHaveText("₹1,250.00");
  await expect(page.getByTestId("closing-cash")).toHaveText("₹1,750.00");
  await expect(page.getByText("Excluded: 1 unpaid/unreceived · 1 estimate(s).")).toBeVisible();

  // Mixed currencies are rejected by the API.
  const mixed = await apiRaw(page, "POST", `/businesses/${businessId}/financial-records/`, { kind: "sale", amount: "10", currency: "USD", occurred_on: today });
  expect(mixed.status()).toBe(400);
  expect((await mixed.json()).errors[0].message).toContain("Mixed currencies");

  await page.getByRole("row").filter({ hasText: "Expense" }).filter({ hasText: "₹750.00" }).getByRole("button", { name: "Correct record" }).click();
  const dialog = page.getByRole("dialog", { name: "Correct record" });
  await dialog.locator("#r-amount").fill("800");
  await dialog.getByRole("button", { name: "Save correction" }).click();
  await expect(page.getByText("Record corrected")).toBeVisible();
  await expect(page.getByTestId("closing-cash")).toHaveText("₹1,700.00");
  await capture(page, "13-cash-flow");

  await page.reload();
  await page.getByRole("tab", { name: "Actuals & cash flow" }).click();
  await expect(page.getByTestId("closing-cash")).toHaveText("₹1,700.00");
});

test("multiple businesses: resume a draft, switch, isolated weekly plan, circular dependencies rejected (FR-014, FR-015, FR-019)", async ({ page }) => {
  test.setTimeout(180_000);
  await register(page, uniqueEmail("multi"));
  const bakery = await apiOnboardBakery(page);
  await apiAddBakeryAssumptions(page, bakery);
  const run = await apiRunAnalysis(page, bakery, ["financials", "requirements", "roadmap"]);
  expect(["completed", "partial"]).toContain(run.status);
  const bakeryTasks = (await apiGet<any[]>(page, `/businesses/${bakery}/tasks/`)).map((t) => t.title as string);
  expect(bakeryTasks.length).toBeGreaterThan(3);

  // Second business, left as a draft part-way through the briefing.
  const salon = await createBusiness(page, "Glow Salon");
  await page.locator("#answer").fill("We have been running a beauty salon in Guntur, Andhra Pradesh for 3 years.");
  await page.locator("#answer").press("Enter");
  await expect(page.getByText("Reading your answer…")).toBeHidden();
  await expect(page.locator('ol[aria-label="Briefing conversation"] > li').last()).toContainText("Noted");

  // Opening the app resumes the active draft.
  await page.goto("/app");
  await expect(page).toHaveURL(`/app/b/${salon}/onboarding`);
  await expect(page.locator('ol[aria-label="Briefing conversation"]')).toContainText("beauty salon in Guntur");
  await page.goto("/app");
  await expect(page.getByRole("heading", { level: 1, name: "Your businesses" })).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: "Sweet Crust Bakery" })).toContainText("Profile confirmed");
  await expect(page.getByRole("listitem").filter({ hasText: "Glow Salon" })).toContainText("Briefing in progress");
  await capture(page, "14-businesses");

  // Switch with the business switcher.
  await page.getByRole("link", { name: /Sweet Crust Bakery/ }).click();
  await expect(page.getByRole("button", { name: /Sweet Crust Bakery/ })).toBeVisible();
  await page.getByRole("button", { name: /My business: Sweet Crust Bakery/ }).click();
  await page.getByRole("menuitem", { name: "Glow Salon" }).click();
  await expect(page).toHaveURL(`/app/b/${salon}`);
  await expect(page.getByRole("button", { name: /Glow Salon/ })).toBeVisible();

  // Edit the draft's profile.
  await page.goto(`/app/b/${salon}/profile`);
  await expect(page.locator('[data-field="location.city"]')).toContainText("Guntur");
  await page.getByRole("button", { name: "Edit Team size" }).click();
  await page.locator("#edit-team-size").fill("4");
  await page.locator('[data-field="team.size"]').getByRole("button", { name: "Save" }).click();
  await expect(page.locator('[data-field="team.size"]')).toContainText("4");

  // "What should I do this week?" only uses the active business.
  await page.goto(`/app/b/${salon}/chat`);
  await page.getByRole("button", { name: "New conversation" }).first().click();
  const salonReply = await ask(page, "What should I do this week?");
  await expect(salonReply).toContainText("You don't have a saved plan for this business yet.");
  for (const title of bakeryTasks) await expect(salonReply).not.toContainText(title);

  await page.getByRole("button", { name: "Switch business" }).click();
  await page.getByRole("menuitem", { name: "Sweet Crust Bakery" }).click();
  await page.goto(`/app/b/${bakery}/chat`);
  await page.getByRole("button", { name: "New conversation" }).first().click();
  const bakeryReply = await ask(page, "What should I do this week?");
  await expect(bakeryReply).toContainText(/You are on day \d+ of your plan \(version 1\)/);
  await expect(bakeryReply).toContainText("This week, focus on:");
  const replyText = (await bakeryReply.textContent()) ?? "";
  expect(bakeryTasks.some((title) => replyText.includes(title))).toBe(true);

  // Circular dependencies are rejected.
  const one = await apiCreateTask(page, bakery, "E2E prepare launch checklist");
  await apiCreateTask(page, bakery, "E2E print launch flyers", [one.id]);
  await page.goto(`/app/b/${bakery}/tasks`);
  await page.getByRole("button", { name: "Edit task E2E prepare launch checklist" }).click();
  const dialog = page.getByRole("dialog", { name: "Edit task" });
  await dialog.locator("label").filter({ hasText: "E2E print launch flyers" }).click();
  await dialog.getByRole("button", { name: "Save task" }).click();
  await expect(dialog.getByText("This would create a circular dependency.")).toBeVisible();
});

test("account isolation, data export and account deletion (FR-019, PRD §27.3 step 5, §27.4 step 5)", async ({ page, browser }) => {
  test.setTimeout(150_000);
  await register(page, uniqueEmail("owner-a"));
  const bakery = await apiOnboardBakery(page);
  await apiAddBakeryAssumptions(page, bakery);
  const run = await apiRunAnalysis(page, bakery, ["financials", "requirements"]);
  expect(run.report_id).toBeTruthy();

  const otherContext = await browser.newContext();
  const other = await otherContext.newPage();
  const otherEmail = await register(other, uniqueEmail("owner-b"));

  // The other owner cannot see the first owner's report or business, in the UI or the API.
  await other.goto(`/app/b/${bakery}/reports/${run.report_id}`);
  await expect(other.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(other.getByText("This page does not exist, or it belongs to a business you cannot access.")).toBeVisible();
  expect((await apiRaw(other, "GET", `/reports/${run.report_id}/`)).status()).toBe(404);
  expect((await apiRaw(other, "GET", `/businesses/${bakery}/`)).status()).toBe(404);
  expect((await apiRaw(other, "GET", `/reports/${run.report_id}/pdf/`)).status()).toBe(404);

  // Export the other owner's data.
  await other.goto("/app/account");
  const downloadPromise = other.waitForEvent("download");
  await other.getByRole("button", { name: "Export my data (JSON)" }).click();
  const exported = fs.readFileSync(await (await downloadPromise).path(), "utf8");
  expect(exported).toContain(otherEmail);
  expect(exported).not.toContain("Sweet Crust Bakery");
  JSON.parse(exported);

  // A second session for the same owner.
  const secondContext = await browser.newContext();
  const second = await secondContext.newPage();
  await login(second, otherEmail);
  expect((await apiRaw(second, "GET", "/auth/me/")).status()).toBe(200);

  await other.getByRole("button", { name: "Delete account" }).click();
  const dialog = other.getByRole("dialog", { name: "Delete your account?" });
  await dialog.locator("#delete-password").fill("not-my-password");
  await dialog.locator("#delete-confirm").fill("DELETE");
  await dialog.getByRole("button", { name: "Permanently delete" }).click();
  await expect(dialog.getByRole("alert")).toHaveText("Password is incorrect.");
  await dialog.locator("#delete-password").fill(PASSWORD);
  await dialog.getByRole("button", { name: "Permanently delete" }).click();
  await expect(other).toHaveURL(/\/$/);
  await expect(other.getByText("Your account and all business data were deleted.")).toBeVisible();

  // Every session of the deleted account is signed out and it cannot sign in again.
  expect((await apiRaw(second, "GET", "/auth/me/")).status()).toBe(401);
  await second.goto("/login");
  await second.getByLabel("Email").fill(otherEmail);
  await second.getByLabel("Password").fill(PASSWORD);
  await second.getByRole("button", { name: "Sign in" }).click();
  await expect(second.getByRole("alert")).toBeVisible();
  await expect(second).toHaveURL(/\/login/);

  // The first owner is unaffected.
  await page.goto(`/app/b/${bakery}`);
  await expect(page.getByRole("button", { name: /Sweet Crust Bakery/ })).toBeVisible();
  await otherContext.close();
  await secondContext.close();
});
