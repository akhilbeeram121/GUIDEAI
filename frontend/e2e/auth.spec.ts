import { expect, test } from "@playwright/test";
import { capture, login, logout, PASSWORD, register, uniqueEmail } from "./helpers";

test.describe("Authentication (FR-001)", () => {
  test("registration validates input, creates a session that survives reload, and logout ends it", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: /your ai partner for business growth/i })).toBeVisible();
    await capture(page, "01-landing");

    await page.getByRole("link", { name: "Get started" }).click();
    await expect(page).toHaveURL(/\/register$/);
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByText("Enter a valid email address.")).toBeVisible();
    await page.getByLabel("Email").fill("owner@example.com");
    await page.getByLabel("Password", { exact: true }).fill("12345678");
    await page.getByLabel("Confirm password").fill("12345678");
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByText("The password cannot be only numbers.")).toBeVisible();
    await capture(page, "02-register-validation");

    const email = await register(page, uniqueEmail("auth"));
    await expect(page.getByRole("heading", { name: "Create a business workspace" })).toBeVisible();

    // Reload persistence: the session cookie keeps the owner signed in.
    await page.reload();
    await expect(page.getByRole("heading", { name: "Create a business workspace" })).toBeVisible();

    await logout(page);
    await page.goto("/app/notifications");
    await expect(page).toHaveURL(/\/login\?next=%2Fapp%2Fnotifications$/);

    // Wrong password shows the server's message; the right one follows the next link.
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password").fill("not-the-password");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("alert")).toContainText(/incorrect|invalid/i);
    await page.getByLabel("Password").fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/app\/notifications$/);
    await expect(page.getByRole("heading", { level: 1, name: "Notifications" })).toBeVisible();
  });

  test("duplicate registration is rejected with a field error", async ({ page, browser }) => {
    const email = await register(page, uniqueEmail("dup"));
    const other = await browser.newContext();
    const second = await other.newPage();
    await second.goto("/register");
    await second.getByLabel("Email").fill(email);
    await second.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await second.getByLabel("Confirm password").fill(PASSWORD);
    await second.getByRole("button", { name: "Create account" }).click();
    await expect(second.locator("#email-error")).toBeVisible();
    await expect(second).toHaveURL(/\/register$/);
    await other.close();
  });

  test("login page signs an existing owner in", async ({ page, browser }) => {
    const email = await register(page, uniqueEmail("login"));
    const fresh = await browser.newContext();
    const tab = await fresh.newPage();
    await login(tab, email);
    await expect(tab.getByRole("button", { name: /Account menu/ })).toBeVisible();
    await fresh.close();
  });
});
