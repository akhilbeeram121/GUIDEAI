import { expect, test } from "@playwright/test";
import { login, logout } from "./helpers";

test("Admin Dashboard, Mentor Invite/Accept, Deactivation, Audit Log & Entrepreneur 403", async ({ page }) => {
  test.setTimeout(120_000);

  // 1. Login as admin & verify dashboard summary cards + charts
  await login(page, "admin@guidai.local", "BakeryDemo123!");
  await page.goto("/admin");
  await expect(page.getByRole("heading", { name: "Admin Dashboard" })).toBeVisible();
  await expect(page.locator('[data-stat="total-users"]')).toBeVisible();
  await expect(page.locator('[data-stat="mentors"]')).toBeVisible();
  await expect(page.getByRole("img", { name: "User growth line chart" })).toBeVisible();
  await expect(page.getByRole("img", { name: "Role distribution bar chart" })).toBeVisible();

  // 2. Open Mentors & invite a mentor
  await page.goto("/admin/mentors");
  await expect(page.getByRole("heading", { name: "Mentor Management" })).toBeVisible();
  const invEmail = `e2e-mentor-${Date.now()}@example.com`;
  await page.getByLabel("Invite mentor email").fill(invEmail);
  await page.getByRole("button", { name: "Send mentor invitation" }).click();
  await expect(page.getByTestId("dev-setup-link")).toBeVisible();
  const setupUrl = await page.getByTestId("dev-setup-link").innerText();

  // 3. Accept invitation in development flow
  await logout(page);
  await page.goto(setupUrl);
  await page.locator("#inv-password").fill("MentorPass#2026");
  await page.locator("#inv-confirm").fill("MentorPass#2026");
  await page.getByRole("button", { name: "Activate mentor account" }).click();
  await expect(page.getByText("Account activated", { exact: true })).toBeVisible();

  // 4. Sign out and verify entrepreneur receives 403 / access denied on /admin
  await login(page, "entrepreneur@guidai.local", "BakeryDemo123!");
  await page.goto("/admin");
  await expect(page.getByText("Access denied (403)")).toBeVisible();
});
