import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { vi } from "vitest";
import { AuthProvider } from "@/hooks/useAuth";

/** Build a GuidAI response envelope ({request_id, status, data, warnings, errors}). */
export function envelope(data: unknown, extra: { warnings?: string[]; errors?: unknown[]; status?: string } = {}) {
  return { request_id: "req-test", status: extra.status ?? "ok", data, warnings: extra.warnings ?? [], errors: extra.errors ?? [] };
}

export function errorEnvelope(errors: { code: string; message: string; field?: string }[]) {
  return { request_id: "req-error", status: "error", data: null, warnings: [], errors };
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

export interface MockRoute {
  method?: string;
  path: string | RegExp;
  status?: number;
  body?: unknown;
  handler?: (init: RequestInit | undefined, url: string) => Response | Promise<Response>;
}

export interface RecordedCall {
  url: string;
  method: string;
  headers: Record<string, string>;
  body?: unknown;
}

/**
 * Replace global fetch with a router over the given routes. Unmatched requests return a 404 envelope,
 * so a test never silently talks to a real server. The CSRF endpoint sets the csrftoken cookie, as Django does.
 */
export function mockApi(routes: MockRoute[]) {
  const calls: RecordedCall[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    const method = (init?.method ?? "GET").toUpperCase();
    const headers = { ...((init?.headers as Record<string, string> | undefined) ?? {}) };
    let body: unknown = init?.body;
    if (typeof body === "string") {
      try {
        body = JSON.parse(body);
      } catch {
        /* keep raw */
      }
    }
    calls.push({ url, method, headers, body });
    if (url === "/api/auth/csrf/" && !routes.some((r) => r.path === "/api/auth/csrf/")) {
      document.cookie = "csrftoken=test-csrf-token; path=/";
      return jsonResponse(envelope({ csrf: "set" }));
    }
    const route = routes.find((r) => (r.method ?? "GET").toUpperCase() === method && (typeof r.path === "string" ? r.path === url : r.path.test(url)));
    if (!route) return jsonResponse(errorEnvelope([{ code: "not_found", message: `Unmocked request ${method} ${url}` }]), 404);
    if (route.handler) return route.handler(init, url);
    return jsonResponse(route.body, route.status ?? 200);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, calls };
}

export const unauthenticated: MockRoute = {
  path: "/api/auth/me/",
  status: 401,
  body: errorEnvelope([{ code: "not_authenticated", message: "Authentication credentials were not provided." }]),
};

export const testUser = { id: "u-1", email: "owner@example.com", full_name: "Asha Owner", status: "active", created_at: "2026-12-18T10:00:00Z", is_staff: false };

export const authenticated: MockRoute = { path: "/api/auth/me/", body: envelope(testUser) };

function LocationProbe({ label }: { label: string }) {
  const location = useLocation();
  return (
    <div>
      <p>{label}</p>
      <p data-testid="location">{location.pathname + location.search}</p>
    </div>
  );
}

/** Render a page inside the same providers the app uses, with stub pages for navigation targets. */
export function renderWithProviders(ui: ReactElement, { route = "/", path = "/", stubs = ["/app", "/app/new", "/login", "/register"] }: { route?: string; path?: string; stubs?: string[] } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <MemoryRouter initialEntries={[route]}>
          <Routes>
            <Route path={path} element={ui} />
            {stubs
              .filter((stub) => stub !== path)
              .map((stub) => (
                <Route key={stub} path={stub} element={<LocationProbe label={`Stub page ${stub}`} />} />
              ))}
            <Route path="*" element={<LocationProbe label="Stub page unknown" />} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}
