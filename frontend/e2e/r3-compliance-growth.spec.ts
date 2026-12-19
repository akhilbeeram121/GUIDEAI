import { expect, test } from "@playwright/test";
import { createBusiness, register, uniqueEmail } from "./helpers";

test("R3 compliance checklist, support centres, and growth tracker 20% warning", async ({ page }) => {
  test.setTimeout(120_000);
  await register(page, uniqueEmail("r3-bakery"));
  const businessId = await createBusiness(page, "Kakinada Bakery R3");

  // Set food business profile in Kakinada, Andhra Pradesh via onboarding chat
  await page.locator("#answer").fill("I am opening a bakery in Kakinada, Andhra Pradesh selling bread and cakes.");
  await page.locator("#answer").press("Enter");
  await expect(page.getByText("Reading your answer…")).toBeHidden();

  // Open Requirements page
  await page.goto(`/app/b/${businessId}/requirements`);
  await expect(page.getByRole("heading", { name: "Compliance Checklist" })).toBeVisible();

  // Verify the five required registrations appear
  for (const id of [
    "fssai-registration",
    "gst-registration",
    "udyam-registration",
    "local-trade-licence",
    "shops-establishments",
  ]) {
    await expect(page.locator(`[data-compliance-id="${id}"]`)).toBeVisible();
  }

  // Verify official source link is present
  const fssaiCard = page.locator('[data-compliance-id="fssai-registration"]');
  await expect(fssaiCard.locator('a[href="https://foscos.fssai.gov.in/"]')).toBeVisible();

  // Mark FSSAI item in progress
  await fssaiCard.getByRole("button", { name: "Mark in progress" }).click();
  await expect(fssaiCard).toContainText("In progress");

  // View nearby support centres
  await expect(page.getByRole("heading", { name: /Nearby incubators, DICs & MSME support centres/i })).toBeVisible();
  await expect(page.locator('[data-centre-id="ap-dic-kakinada"]')).toBeVisible();

  // Open Growth Tracker (Performance page)
  await page.goto(`/app/b/${businessId}/performance`);
  await expect(page.getByRole("heading", { name: /Monthly Plan vs Actual/i })).toBeVisible();

  // Enter ₹1,00,000 planned revenue and ₹80,000 actual revenue
  await page.locator("#plan-month").fill("2026-12");
  await page.locator("#plan-metric").selectOption("revenue");
  await page.locator("#plan-value").fill("100000");
  await page.locator("#actual-value").fill("80000");
  await page.getByRole("button", { name: "Save plan" }).click();

  // Verify the 20% warning appears
  await expect(page.locator('[data-flag-metric="revenue"]')).toBeVisible();
  await expect(page.locator('[data-flag-metric="revenue"]')).toContainText("20.00%");
});
