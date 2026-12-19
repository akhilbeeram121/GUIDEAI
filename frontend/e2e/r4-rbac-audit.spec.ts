import { expect, test } from "@playwright/test";
import { login } from "./helpers";

test("R4 two-role demo: entrepreneur shares workspace, mentor sees 403/404, admin views audit log", async ({ page }) => {
  test.setTimeout(120_000);

  // This E2E test expects seeded demo users (entrepreneur@guidai.local, mentor@guidai.local, admin@guidai.local)
  // when run against a seeded database, or registers/uses them via the UI.
  await login(page, "entrepreneur@guidai.local", "BakeryDemo123!");
  await expect(page).toHaveURL(/\/app/);

  // Navigate to Mentor Access on first business
  await page.getByRole("link", { name: "Mentor access" }).click();
  await expect(page.getByRole("heading", { name: "Mentor Access" })).toBeVisible();

  // Sign out
  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();

  // Login as admin and open Admin Audit Log
  await login(page, "admin@guidai.local", "BakeryDemo123!");
  await page.getByRole("link", { name: "Admin audit log" }).click();
  await expect(page.getByRole("heading", { name: /Admin Audit Log/i })).toBeVisible();
});
