/**
 * GuidAI API client.
 * - Session cookies (credentials: "include"); unsafe methods send the X-CSRFToken header.
 * - Every JSON response uses the envelope {request_id, status, data, warnings, errors}.
 */

export interface ApiFieldError {
  code: string;
  message: string;
  field?: string;
  retry_after_seconds?: number;
}

export class ApiError extends Error {
  status: number;
  errors: ApiFieldError[];
  requestId?: string;

  constructor(status: number, errors: ApiFieldError[], requestId?: string) {
    super(errors[0]?.message ?? `Request failed (${status})`);
    this.status = status;
    this.errors = errors;
    this.requestId = requestId;
  }

  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {};
    for (const error of this.errors) {
      if (error.field && !out[error.field]) out[error.field] = error.message;
    }
    return out;
  }
}

export interface ApiResult<T> {
  data: T;
  warnings: string[];
  requestId?: string;
}

const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export function readCookie(name: string): string | null {
  const match = document.cookie.split("; ").find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=")[1]) : null;
}

let csrfPromise: Promise<void> | null = null;

async function ensureCsrf(): Promise<string | null> {
  if (!readCookie("csrftoken")) {
    csrfPromise ??= fetch("/api/auth/csrf/", { credentials: "include" }).then(() => undefined);
    try {
      await csrfPromise;
    } finally {
      csrfPromise = null;
    }
  }
  return readCookie("csrftoken");
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  form?: FormData;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<ApiResult<T>> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json", ...(options.headers ?? {}) };
  if (UNSAFE.has(method)) {
    const token = await ensureCsrf();
    if (token) headers["X-CSRFToken"] = token;
  }
  let body: BodyInit | undefined;
  if (options.form) {
    body = options.form;
  } else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { method, headers, body, credentials: "include", signal: options.signal });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new ApiError(0, [{ code: "network", message: "Cannot reach the GuidAI server. Check your connection or that the backend is running." }]);
  }
  let payload: any;
  try {
    payload = await response.json();
  } catch {
    throw new ApiError(response.status, [{ code: "bad_response", message: `Unexpected response from the server (HTTP ${response.status}).` }]);
  }
  if (!response.ok || payload?.status === "error") {
    const errors: ApiFieldError[] = payload?.errors?.length ? payload.errors : [{ code: "error", message: `Request failed (HTTP ${response.status}).` }];
    throw new ApiError(response.status, errors, payload?.request_id);
  }
  return { data: payload.data as T, warnings: payload.warnings ?? [], requestId: payload.request_id };
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return (await apiRequest<T>(path, options)).data;
}

/** Download a binary/attachment endpoint (PDF, JSON export) and save it with the server's filename. */
export async function downloadFile(path: string, fallbackName: string): Promise<void> {
  const response = await fetch(`/api${path}`, { credentials: "include" });
  if (!response.ok) {
    let message = `Download failed (HTTP ${response.status}).`;
    try {
      const payload = await response.json();
      message = payload?.errors?.[0]?.message ?? message;
    } catch {
      /* binary error body */
    }
    throw new ApiError(response.status, [{ code: "download_failed", message }]);
  }
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = disposition.match(/filename="?([^";]+)"?/);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = match?.[1] ?? fallbackName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong. Please try again.";
}

export function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}
