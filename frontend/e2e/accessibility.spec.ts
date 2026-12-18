import { expect, test } from "@playwright/test";
import { apiAddBakeryAssumptions, apiOnboardBakery, apiRunAnalysis, axeViolations, capture, hasHorizontalOverflow, register, uniqueEmail, waitForPage } from "./helpers";

/** PRD §20 and §27.6: automated WCAG checks, keyboard access and mobile layouts. */

test("public pages pass automated WCAG 2.1 A/AA checks", async ({ page }) => {
  const failures: string[] = [];
  for (const path of ["/", "/login", "/register"]) {
    await page.goto(path);
    await waitForPage(page);
    for (const violation of await axeViolations(page)) failures.push(`${path}: ${violation}`);
  }
  expect(failures).toEqual([]);
});

test("workspace pages pass automated WCAG 2.1 A/AA checks", async ({ page }) => {
  test.setTimeout(240_000);
  await register(page, uniqueEmail("a11y"));
  const id = await apiOnboardBakery(page);
  await apiAddBakeryAssumptions(page, id);
  const run = await apiRunAnalysis(page, id);
  const base = `/app/b/${id}`;
  const paths = [
    "", "/onboarding", "/profile", "/analysis", `/analysis/${run.id}`, "/market", "/competitors", "/financials", "/requirements", "/roadmap",
    "/tasks", "/performance", "/reports", `/reports/${run.report_id}`, "/chat", "/integrations", "/settings",
  ].map((p) => base + p).concat(["/app/notifications", "/app/account", "/app/new"]);
  const failures: string[] = [];
  for (const path of paths) {
    await page.goto(path);
    await waitForPage(page);
    for (const violation of await axeViolations(page)) failures.push(`${path}: ${violation}`);
  }
  // Tabs and dialogs are checked in their open states too.
  await page.goto(`${base}/financials`);
  await waitForPage(page);
  for (const tab of ["Assumptions", "Actuals & cash flow"]) {
    await page.getByRole("tab", { name: tab }).click();
    for (const violation of await axeViolations(page)) failures.push(`financials/${tab}: ${violation}`);
  }
  await page.goto(`${base}/reports/${run.report_id}`);
  await waitForPage(page);
  for (const tab of ["Competitors", "Financials", "Requirements", "Roadmap", "Evidence"]) {
    await page.getByRole("tab", { name: new RegExp(`^${tab}`) }).click();
    for (const violation of await axeViolations(page)) failures.push(`report/${tab}: ${violation}`);
  }
  await page.goto(`${base}/tasks`);
  await waitForPage(page);
  await page.getByRole("button", { name: /^Edit task / }).first().click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  // Measure contrast after the fade-in, not halfway through it.
  await dialog.evaluate((element) => Promise.all(element.getAnimations({ subtree: true }).map((animation) => animation.finished)));
  for (const violation of await axeViolations(page)) failures.push(`tasks/dialog: ${violation}`);
  expect(failures).toEqual([]);
});

test("keyboard: skip link, dialogs trap and return focus", async ({ page }) => {
  await register(page, uniqueEmail("keys"));
  const id = await apiOnboardBakery(page);
  await page.goto(`/app/b/${id}/tasks`);
  await waitForPage(page);
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main")).toBeFocused();

  const newTask = page.getByRole("button", { name: "New task" });
  await newTask.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "New task" });
  await expect(dialog).toBeVisible();
  expect(await dialog.evaluate((element) => element.contains(document.activeElement))).toBe(true);
  for (let i = 0; i < 25; i++) await page.keyboard.press("Tab");
  expect(await dialog.evaluate((element) => element.contains(document.activeElement))).toBe(true);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(newTask).toBeFocused();
});

test.describe("mobile", () => {
  test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });

  test("pages fit a phone screen and the navigation drawer works", async ({ page }) => {
    test.setTimeout(150_000);
    for (const path of ["/", "/login", "/register"]) {
      await page.goto(path);
      await waitForPage(page);
      expect(await hasHorizontalOverflow(page), `horizontal overflow on ${path}`).toBe(false);
    }
    await register(page, uniqueEmail("mobile"));
    const id = await apiOnboardBakery(page);
    await apiAddBakeryAssumptions(page, id);
    const run = await apiRunAnalysis(page, id, ["financials", "requirements", "roadmap"]);
    for (const path of ["", "/onboarding", "/profile", "/analysis", "/financials", "/requirements", "/roadmap", "/tasks", "/performance", "/reports", `/reports/${run.report_id}`, "/chat", "/integrations", "/settings"]) {
      await page.goto(`/app/b/${id}${path}`);
      await waitForPage(page);
      expect(await hasHorizontalOverflow(page), `horizontal overflow on ${path || "/"}`).toBe(false);
    }
    await page.goto(`/app/b/${id}`);
    await waitForPage(page);
    await capture(page, "20-mobile-overview");
    await page.getByRole("button", { name: "Open navigation" }).click();
    const drawer = page.getByRole("dialog", { name: "Navigation" });
    await expect(drawer).toBeVisible();
    await capture(page, "21-mobile-navigation");
    await drawer.getByRole("link", { name: "Tasks" }).click();
    await expect(page).toHaveURL(`/app/b/${id}/tasks`);
    await expect(drawer).toBeHidden();
    await expect(page.getByRole("heading", { level: 1, name: "Tasks" })).toBeVisible();
  });
});
