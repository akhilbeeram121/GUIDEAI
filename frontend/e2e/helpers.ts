import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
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
  await style.evaluate((element) => element.remove());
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
  await expect(page).toHaveURL(/\/app/);
}

export async function logout(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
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

/**
 * Complete the bakery briefing through the API (the UI flow itself is covered by the journey spec).
 * Mirrors the backend test helper: three free-text answers, a quick-reply, then "Not sure" for the rest.
 */
export async function apiOnboardBakery(page: Page, name = "Sweet Crust Bakery", { confirm = true } = {}): Promise<string> {
  const business = await apiSend<{ id: string }>(page, "POST", "/businesses/", { name, currency: "INR", timezone: "Asia/Kolkata" });
  const conversation = (await apiGet(page, `/businesses/${business.id}/onboarding/`)).conversation.id;
  const say = (body: object) => apiSend(page, "POST", `/conversations/${conversation}/messages/`, { content: "", ...body });
  await say({ content: BAKERY_FIRST_ANSWER });
  await say({ content: "We are preparing to open next month. I want to check costs and licences before launch." });
  await say({ content: "Families, students and office workers nearby. Walk-in shop sales and WhatsApp orders." });
  await say({ answer: { field: "business_models", value: ["B2C"] } });
  for (let guard = 0; guard < 16; guard++) {
    const state = await apiGet(page, `/businesses/${business.id}/onboarding/`);
    if (!state.next_question) break;
    await say({ action: "unknown" });
  }
  if (confirm) await apiSend(page, "POST", `/businesses/${business.id}/profile/confirm/`);
  return business.id;
}

export async function apiAddAssumption(page: Page, businessId: string, category: string, label: string, amount: string, product = "Bread", unit = "per loaf") {
  return apiSend(page, "POST", `/businesses/${businessId}/assumptions/`, { category, label, amount, product, unit, source_type: "user_provided" });
}

/** Bakery unit economics used across specs: ₹40 price, ₹20 cost, 1,500 loaves and ₹25,000 fixed costs a month. */
export async function apiAddBakeryAssumptions(page: Page, businessId: string) {
  await apiAddAssumption(page, businessId, "price", "Loaf price", "40");
  await apiAddAssumption(page, businessId, "variable_cost", "Flour, butter and packaging", "20");
  await apiAddAssumption(page, businessId, "volume", "Loaves per month", "1500", "Bread", "units per month");
  await apiAddAssumption(page, businessId, "fixed_cost", "Rent, salaries and utilities", "25000", "", "per month");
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
  await page.getByRole("button", { name: "Start analysis" }).click();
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
