import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

export const PASSWORD = "Bakery#2026-e2e";

export const BAKERY_FIRST_ANSWER =
  "I want to start a bakery in Vijayawada, Andhra Pradesh selling bread, cakes and puffs. I have access to a shop and two chefs, and a budget of ₹2,00,000.";

const SCREENSHOT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "docs", "screenshots");

export function uniqueEmail(tag: string): string {
  return `${tag}-${Date.now()}-${Math.random().toString(16).slice(2, 8)}@example.com`;
}

/**
 * Save a screenshot of the whole page into docs/screenshots for the documentation.
 * The viewport is stretched to the page height (instead of fullPage stitching) so the fixed
 * sidebar and sticky header render where a person would see them; toasts are hidden.
 */
export async function capture(page: Page, name: string): Promise<void> {
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const original = page.viewportSize();
  await page.evaluate(() => document.fonts.ready);
  const style = await page.addStyleTag({ content: "[data-sonner-toaster]{display:none !important}" });
  const height = await page.evaluate(() => Math.min(document.documentElement.scrollHeight, 4000));
  if (original && height > original.height) await page.setViewportSize({ width: original.width, height });
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, `${name}.png`), animations: "disabled" });
  if (original) await page.setViewportSize(original);
  await style.evaluate((element) => (element as HTMLStyleElement).remove());
}

export async function register(page: Page, email = uniqueEmail("owner"), name = "Asha Owner"): Promise<string> {
  await page.goto("/register");
  await page.getByLabel("Your name (optional)").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app\/new$/);
  return email;
}

export async function login(page: Page, email: string, password = PASSWORD): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/(?:app|admin)(?:\/|$)/);
}

export async function logout(page: Page): Promise<void> {
  await page.getByRole("button", { name: /Account menu/ }).click();
  await page.getByRole("menuitem", { name: "Logout" }).click();
  await expect(page).toHaveURL(/\/login$/);
}

/** Create a workspace through the UI and land on the briefing. Returns the business id. */
export async function createBusiness(page: Page, name: string): Promise<string> {
  await page.goto("/app/new");
  await page.getByLabel("Business or idea name").fill(name);
  await page.getByRole("button", { name: /create and start briefing/i }).click();
  await expect(page).toHaveURL(/\/app\/b\/[0-9a-f-]+\/onboarding$/);
  await expect(page.getByRole("heading", { name: "Tell GuidAI about your business" })).toBeVisible();
  return businessIdFromUrl(page.url());
}

export function businessIdFromUrl(url: string): string {
  const match = url.match(/\/app\/b\/([0-9a-f-]+)/);
  if (!match) throw new Error(`No business id in ${url}`);
  return match[1];
}

// ---------------------------------------------------------------------------
// API helpers. page.request shares the browser context's session cookie.
// ---------------------------------------------------------------------------

async function csrfHeader(page: Page): Promise<Record<string, string>> {
  let cookie = (await page.context().cookies()).find((c) => c.name === "csrftoken");
  if (!cookie) {
    await page.request.get("/api/auth/csrf/");
    cookie = (await page.context().cookies()).find((c) => c.name === "csrftoken");
  }
  if (!cookie) throw new Error("The server did not set a CSRF cookie");
  return { "X-CSRFToken": cookie.value };
}

export async function apiGet<T = any>(page: Page, apiPath: string): Promise<T> {
  const response = await page.request.get(`/api${apiPath}`);
  const body = await response.json();
  expect(response.ok(), `GET ${apiPath} → ${response.status()} ${JSON.stringify(body.errors)}`).toBeTruthy();
  return body.data as T;
}

export async function apiSend<T = any>(page: Page, method: "POST" | "PUT" | "PATCH" | "DELETE", apiPath: string, data?: unknown, headers: Record<string, string> = {}): Promise<T> {
  const response = await page.request.fetch(`/api${apiPath}`, { method, data, headers: { ...(await csrfHeader(page)), ...headers } });
  const body = await response.json();
  expect(response.ok(), `${method} ${apiPath} → ${response.status()} ${JSON.stringify(body.errors)}`).toBeTruthy();
  return body.data as T;
}

export async function apiRaw(page: Page, method: "GET" | "POST", apiPath: string, data?: unknown) {
  return page.request.fetch(`/api${apiPath}`, { method, data, headers: method === "GET" ? {} : await csrfHeader(page) });
}

export const ALL_GOALS = ["market", "competitors", "financials", "requirements", "roadmap"];

/**
 * Complete a briefing through the API (the UI flow itself is covered by the journey spec):
 * free-text answers, optional quick replies, then "Not sure" for every remaining question.
 */
export async function apiOnboard(page: Page, name: string, messages: string[], { confirm = true, quickReplies = [] as object[] } = {}): Promise<string> {
  const business = await apiSend<{ id: string }>(page, "POST", "/businesses/", { name, currency: "INR", timezone: "Asia/Kolkata" });
  const conversation = (await apiGet(page, `/businesses/${business.id}/onboarding/`)).conversation.id;
  const say = (body: object) => apiSend(page, "POST", `/conversations/${conversation}/messages/`, { content: "", ...body });
  for (const content of messages) await say({ content });
  for (const answer of quickReplies) await say({ answer });
  for (let guard = 0; guard < 20; guard++) {
    const state = await apiGet(page, `/businesses/${business.id}/onboarding/`);
    if (!state.next_question) break;
    await say({ action: "unknown" });
  }
  if (confirm) await apiSend(page, "POST", `/businesses/${business.id}/profile/confirm/`);
  return business.id;
}

/** The Appendix A bakery, mirroring the backend test helper. */
export async function apiOnboardBakery(page: Page, name = "Sweet Crust Bakery", { confirm = true } = {}): Promise<string> {
  return apiOnboard(
    page,
    name,
    [
      BAKERY_FIRST_ANSWER,
      "We are preparing to open next month. I want to check costs and licences before launch.",
      "Families, students and office workers nearby. Walk-in shop sales and WhatsApp orders.",
    ],
    { confirm, quickReplies: [{ field: "business_models", value: ["B2C"] }] },
  );
}

/** Start an analysis through the API and wait for the background worker to finish it. */
export async function apiRunAnalysis(page: Page, businessId: string, goals = ALL_GOALS, question = ""): Promise<any> {
  const run = await apiSend(page, "POST", `/businesses/${businessId}/analysis-runs/`, { goals, question }, { "Idempotency-Key": `e2e-${Date.now()}-${Math.random().toString(16).slice(2)}` });
  return apiWaitForRun(page, run.id);
}

export async function apiWaitForRun(page: Page, runId: string, timeoutMs = 75_000): Promise<any> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const run = await apiGet(page, `/analysis-runs/${runId}/`);
    if (!["queued", "running"].includes(run.status)) return run;
    await page.waitForTimeout(400);
  }
  throw new Error(`Analysis run ${runId} did not finish within ${timeoutMs} ms`);
}

export async function apiCreateTask(page: Page, businessId: string, title: string, dependencyIds: string[] = []) {
  return apiSend(page, "POST", `/businesses/${businessId}/tasks/`, {
    title, status: "not_started", priority: "medium", phase: "unscheduled", dependency_ids: dependencyIds, blocked_reason: "", success_criteria: "", notes: "",
  });
}

export async function setSearchOutage(page: Page, enabled: boolean) {
  await apiSend(page, "POST", "/dev/search-failure/", { enabled });
}

/** Same date convention as the app's date inputs (UTC calendar date). */
export function isoDate(offsetDays = 0): string {
  const value = new Date();
  value.setUTCDate(value.getUTCDate() + offsetDays);
  return value.toISOString().slice(0, 10);
}

/** First day of a month relative to the current UTC month, as YYYY-MM-DD. */
export function monthStart(offsetMonths: number, day = 1): string {
  const now = new Date();
  return new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + offsetMonths, day)).toISOString().slice(0, 10);
}

/** Wait until the page has its heading and no loading skeletons. */
export async function waitForPage(page: Page) {
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: /Loading|Checking your session/ })).toHaveCount(0);
}

/** WCAG 2.0/2.1 A and AA violations reported by axe-core, formatted for assertion messages. */
export async function axeViolations(page: Page): Promise<string[]> {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations.map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.slice(0, 4).map((n) => `${n.target.join(" ")} ${n.html}`).join(" | ")}`);
}

export async function hasHorizontalOverflow(page: Page): Promise<boolean> {
  return page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1);
}

export async function apiAddAssumption(page: Page, businessId: string, category: string, label: string, amount: string, product = "Bread", unit = "per loaf") {
  return apiSend(page, "POST", `/businesses/${businessId}/assumptions/`, { category, label, amount, product, unit, source_type: "user_provided" });
}

/** Bakery inputs used across specs: ₹40 price, ₹20 cost, 1,500 loaves and ₹25,000 fixed costs a month, ₹1,70,000 startup costs. */
export async function apiAddBakeryAssumptions(page: Page, businessId: string) {
  await apiAddAssumption(page, businessId, "price", "Loaf price", "40");
  await apiAddAssumption(page, businessId, "variable_cost", "Flour, butter and packaging", "20");
  await apiAddAssumption(page, businessId, "volume", "Loaves per month", "1500", "Bread", "units per month");
  await apiAddAssumption(page, businessId, "fixed_cost", "Rent, salaries and utilities", "25000", "", "per month");
  await apiAddAssumption(page, businessId, "startup_cost", "Oven, renovation and deposit", "170000", "", "one time");
}

/** Start an analysis from the UI and wait until the run has finished. Returns the run id. */
export async function runAnalysisFromUi(page: Page, businessId: string, goals?: string[]): Promise<string> {
  await page.goto(`/app/b/${businessId}/analysis`);
  await expect(page.getByRole("heading", { name: "Run analysis" })).toBeVisible();
  if (goals) {
    for (const label of ["Market research", "Competitors", "Financial feasibility", "Licences & requirements", "30/60/90-day roadmap"]) {
      const checkbox = page.getByRole("checkbox", { name: new RegExp(`^${escapeRegExp(label)}`) });
      if (goals.includes(label) !== (await checkbox.isChecked())) await checkbox.click();
    }
  }
  await page.getByRole("button", { name: "Run analysis" }).click();
  await expect(page).toHaveURL(/\/analysis\/[0-9a-f-]+$/);
  await waitForRunToFinish(page);
  return page.url().split("/").pop()!;
}

export async function waitForRunToFinish(page: Page): Promise<void> {
  await expect(page.getByRole("heading", { name: /analysis run|roadmap revision/i })).toBeVisible();
  await expect(page.getByText("Analysis in progress")).toBeHidden({ timeout: 75_000 });
  await expect(page.locator('[data-module][data-status="running"], [data-module][data-status="queued"]')).toHaveCount(0);
}

export function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
