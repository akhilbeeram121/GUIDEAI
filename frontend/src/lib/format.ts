import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const LOCALE_FOR_CURRENCY: Record<string, string> = { INR: "en-IN", USD: "en-US", EUR: "en-IE", GBP: "en-GB", AED: "en-AE", SGD: "en-SG", AUD: "en-AU", CAD: "en-CA", JPY: "ja-JP" };

export function money(value: string | number | null | undefined, currency = "INR", options: { decimals?: number } = {}): string {
  if (value === null || value === undefined || value === "") return "Unavailable";
  const amount = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(amount)) return String(value);
  const decimals = options.decimals ?? (Number.isInteger(amount) ? 0 : 2);
  return new Intl.NumberFormat(LOCALE_FOR_CURRENCY[currency] ?? "en-IN", {
    style: "currency",
    currency,
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(amount);
}

export function number(value: string | number | null | undefined, decimals = 0): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(amount)) return String(value);
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: decimals, minimumFractionDigits: 0 }).format(amount);
}

export function percent(ratio: string | number | null | undefined, decimals = 1): string {
  if (ratio === null || ratio === undefined || ratio === "") return "Unavailable";
  const value = typeof ratio === "number" ? ratio : Number(ratio);
  return `${(value * 100).toFixed(decimals)}%`;
}

export function metricValue(metric: { value: string | null; exact_value: string | null; unit: string; status: string }, currency: string): string {
  if (metric.status !== "ok" || metric.value === null) return "Unavailable";
  switch (metric.unit) {
    case "currency":
      return money(metric.exact_value ?? metric.value, currency, { decimals: 2 });
    case "ratio":
      return percent(metric.exact_value ?? metric.value);
    case "percent":
      return `${Number(metric.exact_value ?? metric.value).toFixed(1)}%`;
    case "months":
      return `${Number(metric.value).toFixed(1)} months`;
    default:
      return number(metric.value, 2);
  }
}

export function date(value: string | null | undefined, timeZone?: string): string {
  if (!value) return "—";
  const parsed = new Date(value.length === 10 ? `${value}T00:00:00` : value);
  if (Number.isNaN(parsed.getTime())) return value;
  return new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric", ...(timeZone && value.length > 10 ? { timeZone } : {}) }).format(parsed);
}

export function dateTime(value: string | null | undefined, timeZone?: string): string {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", ...(timeZone ? { timeZone } : {}) }).format(parsed);
}

export function relative(value: string | null | undefined): string {
  if (!value) return "";
  const diff = Date.now() - new Date(value).getTime();
  const minutes = Math.round(diff / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return `${days} day${days === 1 ? "" : "s"} ago`;
}

export function titleCase(value: string): string {
  return value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function hostname(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}
