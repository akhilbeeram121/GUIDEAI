import { expect, test } from "@playwright/test";
import {
  apiAddBakeryAssumptions,
  apiGet,
  apiOnboard,
  apiOnboardBakery,
  apiRunAnalysis,
  apiSend,
  capture,
  isoDate,
  monthStart,
  register,
  uniqueEmail,
} from "./helpers";

/** PRD §27.5: reminders (FR-020), imports and a read-only connector (FR-021), forecasting (FR-022). */

test("reminders fire once at 09:00 local time and stop after opting out (FR-020)", async ({ page }) => {
  test.setTimeout(150_000);
  await register(page, uniqueEmail("remind"));
  const businessId = await apiOnboardBakery(page);
  await apiAddBakeryAssumptions(page, businessId);
  await apiRunAnalysis(page, businessId, ["financials", "requirements", "roadmap"]);

  await page.goto(`/app/b/${businessId}/settings`);
  await page.locator("#pref-time").fill("09:00");
  await page.locator("#pref-time").blur();
  await expect(page.getByText("Notification preferences saved").first()).toBeVisible();
  const taskSwitch = page.getByRole("switch", { name: "Task reminders" });
  await taskSwitch.click();
  await expect(taskSwitch).toHaveAttribute("aria-checked", "true");
  const digestRow = page.getByRole("listitem").filter({ hasText: "Tasks due this week (daily)" });
  await expect(digestRow).toContainText("09:00 Asia/Kolkata");

  const digest = (await apiGet<any[]>(page, `/businesses/${businessId}/reminders/`)).find((r) => r.kind === "task_digest");
  const local = new Date(digest.next_fire_at).toLocaleTimeString("en-GB", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" });
  expect(local).toBe("09:00");
  const first = await apiSend(page, "POST", "/dev/run-scheduler/", { now: digest.next_fire_at });
  const second = await apiSend(page, "POST", "/dev/run-scheduler/", { now: digest.next_fire_at });
  expect(first.created).toBeGreaterThanOrEqual(1);
  expect(second.created).toBe(0);

  await page.reload();
  await page.getByRole("link", { name: "Notifications, 1 unread" }).click();
  const item = page.getByRole("listitem").filter({ hasText: "due this week" });
  await expect(item).toHaveCount(1);
  await expect(item.getByText("Unread", { exact: true })).toBeVisible();
  await capture(page, "17-notifications");
  await item.getByRole("button", { name: "Mark read" }).click();
  await expect(item.getByText("Read", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Notifications", exact: true })).toBeVisible();

  // Opting out: the next occurrence produces nothing.
  await page.goto(`/app/b/${businessId}/settings`);
  await digestRow.getByRole("switch").click();
  await expect(digestRow).toContainText("Off");
  const nextDay = new Date(new Date(digest.next_fire_at).getTime() + 24 * 3600_000 + 60_000).toISOString();
  await apiSend(page, "POST", "/dev/run-scheduler/", { now: nextDay });
  const notifications = await apiGet(page, "/notifications/");
  expect(notifications.results.filter((n: any) => n.kind === "task_digest")).toHaveLength(1);

  // A weekly review reminder can be added for chosen days.
  await page.getByRole("button", { name: "Add reminder" }).click();
  await expect(page.getByText("Reminder created")).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: "Weekly business review" }).first()).toContainText("Mon");
});

const csv = (rows: string[]) => ["source_id,date,type,amount,currency,description,status", ...rows].join("\n") + "\n";

test("CSV import and a read-only sandbox connector: preview, no duplicates, changes flagged, disconnect (FR-021)", async ({ page }) => {
  test.setTimeout(150_000);
  await register(page, uniqueEmail("import"));
  const businessId = await apiOnboardBakery(page);
  const day = (n: number) => isoDate(-n);
  const ledger = csv([
    `INV-1,${day(10)},sale,2000,INR,Counter sales,received`,
    `INV-2,${day(9)},expense,750,INR,Flour,paid`,
    `INV-3,${day(8)},sale,abc,INR,Bad amount,received`,
    `INV-4,${day(7)},sale,500,USD,Wrong currency,received`,
    `,${day(6)},sale,100,INR,No id,received`,
    `INV-1,${day(5)},sale,10,INR,Duplicate in file,received`,
  ]);
  const upload = (name: string, content: string) => page.locator("#csv-file").setInputFiles({ name, mimeType: "text/csv", buffer: Buffer.from(content) });

  await page.goto(`/app/b/${businessId}/integrations`);
  await page.getByRole("button", { name: "Set up CSV import" }).click();
  await expect(page.getByText("Connected (read-only).")).toBeVisible();
  await upload("ledger.csv", ledger);
  await expect(page.getByText("Preview — ledger.csv")).toBeVisible();
  await expect(page.getByText("2 new", { exact: true })).toBeVisible();
  await expect(page.getByText("4 with errors", { exact: true })).toBeVisible();
  await expect(page.getByText("Amount is not a number.")).toBeVisible();
  await capture(page, "18-csv-preview");
  expect(await apiGet<any[]>(page, `/businesses/${businessId}/financial-records/`)).toHaveLength(0);
  await page.getByRole("button", { name: "Import 2 new row(s)" }).click();
  await expect(page.getByText("Imported 2 new record(s). 0 duplicate(s) skipped, 0 flagged for review.")).toBeVisible();

  // The same file again: every source ID is already imported.
  await upload("ledger.csv", ledger);
  await expect(page.getByText("0 new", { exact: true })).toBeVisible();
  await expect(page.getByText("2 already imported", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Import 0 new row(s)" })).toBeDisabled();
  await page.getByRole("button", { name: "Discard" }).click();

  // A changed value is flagged for review, never overwritten silently.
  await upload("ledger-update.csv", csv([`INV-2,${day(9)},expense,800,INR,Flour,paid`]));
  await expect(page.getByText("1 changed", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Import 0 new row(s)" }).click();
  await expect(page.getByText(/1 flagged for review/)).toBeVisible();
  const review = page.getByRole("listitem").filter({ hasText: "INV-2" });
  await expect(review).toContainText("₹750 → ₹800");
  await review.getByRole("button", { name: "Apply change" }).click();
  await expect(review).toHaveCount(0);
  const afterCsv = await apiGet<any[]>(page, `/businesses/${businessId}/financial-records/`);
  expect(afterCsv).toHaveLength(2);
  expect(afterCsv.map((r) => Number(r.amount)).sort((a, b) => a - b)).toEqual([800, 2000]);

  // Read-only sandbox connector (test adapter; live provider verification is blocked).
  await page.locator("#sandbox-token").fill("wrong-token");
  await page.getByRole("button", { name: "Connect (read-only)" }).click();
  await expect(page.locator('[data-sonner-toast][data-type="error"]')).toBeVisible();
  await page.locator("#sandbox-token").fill("sandbox-demo-token-1234");
  await page.getByRole("button", { name: "Connect (read-only)" }).click();
  const sandbox = page.locator('[data-connection="sandbox_accounting"]').filter({ hasText: "connected" });
  await expect(sandbox).toContainText("Test adapter");
  await expect(sandbox).toContainText("read:transactions");
  await expect(sandbox).toContainText("credentials stored (encrypted)");
  await sandbox.getByRole("button", { name: "Sync to preview" }).click();
  await expect(page.getByText("5 new", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Import 5 new row(s)" }).click();
  await expect(page.getByText(/Imported 5 new record\(s\)/)).toBeVisible();
  await sandbox.getByRole("button", { name: "Sync to preview" }).click();
  await expect(page.getByText("5 already imported", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Discard" }).click();

  await sandbox.getByRole("button", { name: "Disconnect" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Disconnect" }).click();
  await expect(page.getByText("Disconnected. Stored credentials were cleared; imported records are kept.")).toBeVisible();
  const disconnected = page.locator('[data-connection="sandbox_accounting"]').first();
  await expect(disconnected).toContainText("disconnected");
  await expect(disconnected).toContainText("credentials none");
  await expect(disconnected.getByRole("button", { name: "Sync to preview" })).toHaveCount(0);
  expect(await apiGet<any[]>(page, `/businesses/${businessId}/financial-records/`)).toHaveLength(7);
});

test("forecasting: ineligible without history, shown when it beats the baseline, suppressed on a tie (FR-022)", async ({ page }) => {
  test.setTimeout(150_000);
  await register(page, uniqueEmail("forecast"));
  const businessId = await apiOnboardBakery(page);
  await page.goto(`/app/b/${businessId}/performance`);
  await page.getByRole("button", { name: "Evaluate forecast" }).click();
  await expect(page.getByText("Not enough history", { exact: true })).toBeVisible();
  await expect(page.getByTestId("forecast-value")).toHaveCount(0);

  // Six repetitions of ₹100, ₹200 over the last 12 complete months (PRD §27.5 step 4).
  for (let i = 12; i >= 1; i--) {
    await apiSend(page, "POST", `/businesses/${businessId}/financial-records/`, { kind: "sale", amount: i % 2 === 0 ? "100" : "200", occurred_on: monthStart(-i, 5), settled: true, nature: "actual" });
  }
  await page.reload();
  await page.getByRole("button", { name: "Evaluate forecast" }).click();
  await expect(page.getByText("Forecast shown", { exact: true })).toBeVisible();
  await expect(page.getByTestId("forecast-value")).toHaveText("₹166.67");
  await expect(page.getByText(/Mean absolute error: method ₹66\.67 vs baseline ₹100\.00/)).toBeVisible();
  await capture(page, "19-forecast");

  // A flat series ties with the baseline, so the forecast is suppressed.
  const flat = await apiOnboard(page, "Steady Cafe", ["We run a small cafe in Vijayawada, Andhra Pradesh selling coffee and snacks."]);
  for (let i = 12; i >= 1; i--) {
    await apiSend(page, "POST", `/businesses/${flat}/financial-records/`, { kind: "sale", amount: "100", occurred_on: monthStart(-i, 5), settled: true, nature: "actual" });
  }
  await page.goto(`/app/b/${flat}/performance`);
  await page.getByRole("button", { name: "Evaluate forecast" }).click();
  await expect(page.getByText("Forecast suppressed", { exact: true })).toBeVisible();
  await expect(page.getByTestId("forecast-value")).toHaveCount(0);
});
