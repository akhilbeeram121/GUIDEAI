import { describe, expect, it } from "vitest";
import { businessSchema } from "@/pages/app/NewBusiness";
import { loginSchema, registerSchema } from "@/pages/auth/AuthPages";
import { competitorSchema } from "@/pages/business/Competitors";
import { assumptionSchema, recordSchema } from "@/pages/business/Financials";
import { factDisplay } from "@/pages/business/Onboarding";
import { validateFieldValue } from "@/pages/business/Profile";
import { taskSchema } from "@/pages/business/Tasks";

/** All messages per field path, so a test also catches duplicate or contradictory messages. */
function allIssues(result: { success: boolean; error?: { issues: { path: PropertyKey[]; message: string }[] } }) {
  const out: Record<string, string[]> = {};
  for (const issue of result.error?.issues ?? []) (out[issue.path.join(".")] ??= []).push(issue.message);
  return out;
}

/** The first message per field path, which is what the form shows (react-hook-form "firstError"). */
function issues(result: { success: boolean; error?: { issues: { path: PropertyKey[]; message: string }[] } }) {
  return Object.fromEntries(Object.entries(allIssues(result)).map(([path, messages]) => [path, messages[0]]));
}

describe("auth schemas", () => {
  it("login requires a valid email and a password", () => {
    expect(issues(loginSchema.safeParse({ email: "nope", password: "" }))).toEqual({ email: "Enter a valid email address.", password: "Enter your password." });
    expect(loginSchema.safeParse({ email: "owner@example.com", password: "x" }).success).toBe(true);
  });

  it("registration enforces length, non-numeric passwords and matching confirmation", () => {
    expect(issues(registerSchema.safeParse({ email: "a@b.co", password: "short", confirm: "short" })).password).toBe("Use at least 8 characters.");
    expect(issues(registerSchema.safeParse({ email: "a@b.co", password: "12345678", confirm: "12345678" })).password).toBe("The password cannot be only numbers.");
    expect(issues(registerSchema.safeParse({ email: "a@b.co", password: "Bakery#2026", confirm: "Bakery#2027" })).confirm).toBe("Passwords do not match.");
    expect(registerSchema.safeParse({ full_name: "Asha", email: "a@b.co", password: "Bakery#2026", confirm: "Bakery#2026" }).success).toBe(true);
  });
});

describe("business schema", () => {
  it("requires a name of 2–120 characters and an ISO currency code", () => {
    expect(issues(businessSchema.safeParse({ name: " a ", currency: "INR", timezone: "Asia/Kolkata" })).name).toBe("Enter a business name of at least 2 characters.");
    expect(businessSchema.safeParse({ name: "Sunrise Bakery", currency: "RUPEE", timezone: "Asia/Kolkata" }).success).toBe(false);
    expect(businessSchema.safeParse({ name: "Sunrise Bakery", currency: "INR", timezone: "Asia/Kolkata" }).success).toBe(true);
  });
});

describe("financial schemas", () => {
  const assumption = { category: "price", label: "Loaf price", amount: "40", source_type: "user_provided" as const };

  it("accepts amounts with thousands separators and rejects negatives or text", () => {
    expect(assumptionSchema.safeParse({ ...assumption, amount: "2,00,000" }).success).toBe(true);
    expect(issues(assumptionSchema.safeParse({ ...assumption, amount: "-5" })).amount).toBe("Must not be negative.");
    expect(issues(assumptionSchema.safeParse({ ...assumption, amount: "forty" })).amount).toBe("Enter a number.");
    expect(issues(assumptionSchema.safeParse({ ...assumption, amount: "" })).amount).toBe("Enter an amount.");
  });

  it("reports exactly one message for each invalid amount", () => {
    for (const value of ["", "forty", "-5"]) {
      expect(allIssues(assumptionSchema.safeParse({ ...assumption, amount: value })).amount).toHaveLength(1);
    }
    const record = { kind: "expense" as const, occurred_on: "2026-12-18", settled: true, nature: "actual" as const };
    for (const value of ["", "forty", "-5", "0"]) {
      expect(allIssues(recordSchema.safeParse({ ...record, amount: value })).amount).toHaveLength(1);
    }
  });

  it("requires sales and expenses to be positive with a date", () => {
    const record = { kind: "sale" as const, amount: "500", occurred_on: "2026-12-18", settled: true, nature: "actual" as const };
    expect(recordSchema.safeParse(record).success).toBe(true);
    expect(issues(recordSchema.safeParse({ ...record, amount: "0" })).amount).toBe("Amount must be greater than zero.");
    expect(issues(recordSchema.safeParse({ ...record, occurred_on: "18/12/2026" })).occurred_on).toBe("Choose a date.");
  });
});

describe("task schema", () => {
  const task = { title: "Apply for FSSAI registration", status: "not_started" as const, priority: "high" as const, phase: "days_1_30" as const, dependency_ids: [] };

  it("requires a reason when a task is blocked", () => {
    expect(issues(taskSchema.safeParse({ ...task, status: "blocked", blocked_reason: "  " })).blocked_reason).toBe("Explain what is blocking this task.");
    expect(taskSchema.safeParse({ ...task, status: "blocked", blocked_reason: "Waiting for landlord NOC" }).success).toBe(true);
  });

  it("rejects an end day before the start day", () => {
    expect(issues(taskSchema.safeParse({ ...task, due_start_day: "10", due_end_day: "5" })).due_end_day).toBe("End day must be on or after the start day.");
    expect(taskSchema.safeParse({ ...task, due_start_day: "5", due_end_day: "10" }).success).toBe(true);
  });

  it("requires a meaningful title", () => {
    expect(issues(taskSchema.safeParse({ ...task, title: "ab" })).title).toBe("Give the task a title of at least 3 characters.");
  });
});

describe("competitor schema", () => {
  it("accepts an empty website or a full URL only", () => {
    expect(competitorSchema.safeParse({ name: "Baker Street", website: "" }).success).toBe(true);
    expect(competitorSchema.safeParse({ name: "Baker Street", website: "https://bakerstreet.example" }).success).toBe(true);
    expect(issues(competitorSchema.safeParse({ name: "Baker Street", website: "bakerstreet" })).website).toBe("Enter a full URL starting with https://");
    expect(issues(competitorSchema.safeParse({ name: "B" })).name).toBe("Enter the competitor's name.");
  });
});

describe("profile field validation", () => {
  it("normalises money and rejects negative values", () => {
    expect(validateFieldValue({ kind: "money", label: "Budget" }, "1,80,000")).toEqual({ ok: true, value: "180000" });
    expect(validateFieldValue({ kind: "money", label: "Budget" }, "-1")).toEqual({ ok: false, error: "Enter a number that is zero or more." });
  });

  it("accepts whole numbers only for integer fields", () => {
    expect(validateFieldValue({ kind: "int", label: "Team size" }, "4")).toEqual({ ok: true, value: 4 });
    expect(validateFieldValue({ kind: "int", label: "Team size" }, "4.5")).toEqual({ ok: false, error: "Enter a whole number." });
  });

  it("splits list fields and requires a value or an explicit unknown", () => {
    expect(validateFieldValue({ kind: "list", label: "Products" }, "bread, cakes ,")).toEqual({ ok: true, value: ["bread", "cakes"] });
    expect(validateFieldValue({ kind: "text", label: "City" }, "  ")).toEqual({ ok: false, error: "Enter a value for city or mark it unknown." });
    expect(validateFieldValue({ kind: "multi_enum", label: "Channels" }, [])).toEqual({ ok: false, error: "Choose at least one option or mark it unknown." });
    expect(validateFieldValue({ kind: "text", label: "Notes" }, "x".repeat(601))).toEqual({ ok: false, error: "Keep this under 600 characters." });
  });
});

describe("factDisplay", () => {
  const fields = [
    { key: "budget.amount", kind: "money", options: [] },
    { key: "business.stage", kind: "enum", options: [{ value: "pre_launch", label: "Pre-launch" }] },
    { key: "sales.channels", kind: "multi_enum", options: [{ value: "walk_in", label: "Walk-in" }, { value: "online", label: "Online" }] },
  ];
  const facts = { "budget.currency": { value: "INR", status: "known" as const, source: "user", method: "rule", updated_at: "" } };

  it("shows Unknown for missing values instead of guessing", () => {
    expect(factDisplay("budget.amount", null, facts, fields)).toBe("Unknown");
  });

  it("formats money, enum labels and lists", () => {
    expect(factDisplay("budget.amount", "200000", facts, fields)).toBe("₹2,00,000");
    expect(factDisplay("business.stage", "pre_launch", facts, fields)).toBe("Pre-launch");
    expect(factDisplay("sales.channels", ["walk_in", "online"], facts, fields)).toBe("Walk-in, Online");
    expect(factDisplay("sales.channels", [], facts, fields)).toBe("None");
    expect(factDisplay("location.city", "Vijayawada", facts, fields)).toBe("Vijayawada");
  });
});
