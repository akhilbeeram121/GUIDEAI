import { describe, expect, it, vi } from "vitest";
import { date, hostname, metricValue, money, number, percent, relative, titleCase } from "./format";

describe("money", () => {
  it("formats rupees with Indian digit grouping", () => {
    expect(money(200000, "INR")).toBe("₹2,00,000");
    expect(money("180000")).toBe("₹1,80,000");
  });

  it("keeps two decimals for fractional amounts", () => {
    expect(money(20.5)).toBe("₹20.50");
    expect(money("1750.00", "INR", { decimals: 2 })).toBe("₹1,750.00");
  });

  it("formats other currencies with their own locale", () => {
    expect(money(1200, "USD")).toBe("$1,200");
  });

  it("says Unavailable for missing values and echoes non-numeric input", () => {
    expect(money(null)).toBe("Unavailable");
    expect(money(undefined)).toBe("Unavailable");
    expect(money("")).toBe("Unavailable");
    expect(money("n/a")).toBe("n/a");
  });
});

describe("number and percent", () => {
  it("formats numbers with Indian grouping and limited decimals", () => {
    expect(number(1234567.891, 2)).toBe("12,34,567.89");
    expect(number(41)).toBe("41");
    expect(number(null)).toBe("—");
  });

  it("converts ratios to percentages", () => {
    expect(percent("0.5")).toBe("50.0%");
    expect(percent(0.41666, 2)).toBe("41.67%");
    expect(percent(null)).toBe("Unavailable");
  });
});

describe("metricValue", () => {
  const base = { value: "20", exact_value: "20.00", unit: "currency", status: "ok" };

  it("formats currency metrics from the exact value", () => {
    expect(metricValue(base, "INR")).toBe("₹20.00");
  });

  it("formats ratio, percent, months and plain metrics", () => {
    expect(metricValue({ ...base, unit: "ratio", value: "0.5", exact_value: "0.5" }, "INR")).toBe("50.0%");
    expect(metricValue({ ...base, unit: "percent", value: "12.34", exact_value: "12.34" }, "INR")).toBe("12.3%");
    expect(metricValue({ ...base, unit: "months", value: "3.456", exact_value: null }, "INR")).toBe("3.5 months");
    expect(metricValue({ ...base, unit: "units", value: "40.25", exact_value: null }, "INR")).toBe("40.25");
  });

  it("never shows a number for a metric that could not be calculated", () => {
    expect(metricValue({ ...base, status: "missing_input" }, "INR")).toBe("Unavailable");
    expect(metricValue({ ...base, value: null }, "INR")).toBe("Unavailable");
  });
});

describe("dates", () => {
  it("formats ISO dates without shifting the day", () => {
    expect(date("2026-12-18")).toBe("18 Dec 2026");
    expect(date(null)).toBe("—");
    expect(date("not a date")).toBe("not a date");
  });

  it("describes relative times", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-18T12:00:00Z"));
    expect(relative("2026-12-18T11:59:50Z")).toBe("just now");
    expect(relative("2026-12-18T11:55:00Z")).toBe("5 min ago");
    expect(relative("2026-12-18T09:00:00Z")).toBe("3 h ago");
    expect(relative("2026-12-17T12:00:00Z")).toBe("1 day ago");
    expect(relative("2026-12-15T12:00:00Z")).toBe("3 days ago");
    expect(relative(null)).toBe("");
  });
});

describe("text helpers", () => {
  it("title-cases snake_case keys", () => {
    expect(titleCase("needs_input")).toBe("Needs Input");
  });

  it("extracts a readable host name", () => {
    expect(hostname("https://www.fssai.gov.in/upload/x.pdf")).toBe("fssai.gov.in");
    expect(hostname("not a url")).toBe("not a url");
  });
});
