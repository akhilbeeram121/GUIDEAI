import { describe, expect, it, vi } from "vitest";
import { envelope, errorEnvelope, jsonResponse, mockApi } from "@/test/utils";
import { api, ApiError, apiRequest, errorMessage, newIdempotencyKey, readCookie } from "./api";

describe("apiRequest", () => {
  it("unwraps the response envelope into data, warnings and request id", async () => {
    mockApi([{ path: "/api/businesses/", body: envelope([{ id: "b1" }], { warnings: ["Demo data"] }) }]);
    const result = await apiRequest<{ id: string }[]>("/businesses/");
    expect(result.data).toEqual([{ id: "b1" }]);
    expect(result.warnings).toEqual(["Demo data"]);
    expect(result.requestId).toBe("req-test");
  });

  it("sends the CSRF cookie value as X-CSRFToken on unsafe methods with a JSON body", async () => {
    document.cookie = "csrftoken=abc123; path=/";
    const { calls } = mockApi([{ method: "POST", path: "/api/businesses/", body: envelope({ id: "b2" }) }]);
    await api("/businesses/", { method: "POST", body: { name: "Sunrise Bakery" } });
    expect(calls).toHaveLength(1);
    expect(calls[0].headers["X-CSRFToken"]).toBe("abc123");
    expect(calls[0].headers["Content-Type"]).toBe("application/json");
    expect(calls[0].body).toEqual({ name: "Sunrise Bakery" });
  });

  it("fetches a CSRF cookie first when none is present", async () => {
    const { calls } = mockApi([{ method: "POST", path: "/api/auth/logout/", body: envelope(null) }]);
    await api("/auth/logout/", { method: "POST" });
    expect(calls.map((c) => c.url)).toEqual(["/api/auth/csrf/", "/api/auth/logout/"]);
    expect(calls[1].headers["X-CSRFToken"]).toBe("test-csrf-token");
    expect(readCookie("csrftoken")).toBe("test-csrf-token");
  });

  it("does not send a CSRF header on GET requests", async () => {
    document.cookie = "csrftoken=abc123; path=/";
    const { calls } = mockApi([{ path: "/api/auth/me/", body: envelope({ id: "u1" }) }]);
    await api("/auth/me/");
    expect(calls[0].headers["X-CSRFToken"]).toBeUndefined();
  });

  it("does not set a JSON content type for multipart uploads", async () => {
    document.cookie = "csrftoken=abc123; path=/";
    const { calls } = mockApi([{ method: "POST", path: "/api/businesses/b1/imports/", body: envelope({ created: 3 }) }]);
    const form = new FormData();
    form.append("file", new Blob(["date,amount\n"], { type: "text/csv" }), "sales.csv");
    await api("/businesses/b1/imports/", { method: "POST", form });
    expect(calls[0].headers["Content-Type"]).toBeUndefined();
  });

  it("raises ApiError with status, field errors and request id for an error envelope", async () => {
    mockApi([
      {
        method: "POST",
        path: "/api/auth/register/",
        status: 400,
        body: errorEnvelope([
          { code: "invalid", field: "email", message: "An account with this email already exists." },
          { code: "invalid", field: "email", message: "Second message is ignored." },
          { code: "invalid", field: "password", message: "This password is too common." },
        ]),
      },
    ]);
    document.cookie = "csrftoken=abc123; path=/";
    const error = (await api("/auth/register/", { method: "POST", body: {} }).catch((e: unknown) => e)) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(400);
    expect(error.message).toBe("An account with this email already exists.");
    expect(error.requestId).toBe("req-error");
    expect(error.fieldErrors()).toEqual({ email: "An account with this email already exists.", password: "This password is too common." });
  });

  it("treats a 200 response whose envelope status is error as a failure", async () => {
    mockApi([{ path: "/api/x/", body: errorEnvelope([{ code: "conflict", message: "Payload changed." }]) }]);
    await expect(api("/x/")).rejects.toMatchObject({ status: 200, message: "Payload changed." });
  });

  it("uses a generic message when the error envelope has no errors", async () => {
    mockApi([{ path: "/api/x/", status: 500, body: { status: "error", errors: [] } }]);
    await expect(api("/x/")).rejects.toMatchObject({ status: 500, message: "Request failed (HTTP 500)." });
  });

  it("reports an unreachable server as a network ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const error = (await api("/auth/me/").catch((e: unknown) => e)) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(0);
    expect(error.errors[0].code).toBe("network");
  });

  it("re-throws aborts unchanged so cancelled queries stay silent", async () => {
    const abort = new DOMException("The operation was aborted.", "AbortError");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(abort));
    await expect(api("/auth/me/")).rejects.toBe(abort);
  });

  it("reports a non-JSON body as a bad response", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>Bad gateway</html>", { status: 502 })));
    await expect(api("/auth/me/")).rejects.toMatchObject({ status: 502, errors: [{ code: "bad_response" }] });
  });

  it("returns an empty warnings list when the server omits it", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ status: "ok", data: 1 })));
    const result = await apiRequest<number>("/x/");
    expect(result).toEqual({ data: 1, warnings: [], requestId: undefined });
  });
});

describe("helpers", () => {
  it("errorMessage reads ApiError, Error and unknown values", () => {
    expect(errorMessage(new ApiError(400, [{ code: "x", message: "Bad input." }]))).toBe("Bad input.");
    expect(errorMessage(new Error("Boom"))).toBe("Boom");
    expect(errorMessage("weird")).toBe("Something went wrong. Please try again.");
  });

  it("ApiError falls back to the HTTP status when there is no message", () => {
    expect(new ApiError(503, []).message).toBe("Request failed (503)");
  });

  it("newIdempotencyKey returns a different key each time", () => {
    const keys = new Set(Array.from({ length: 20 }, () => newIdempotencyKey()));
    expect(keys.size).toBe(20);
  });

  it("readCookie decodes values and returns null for missing cookies", () => {
    document.cookie = "csrftoken=a%20b; path=/";
    expect(readCookie("csrftoken")).toBe("a b");
    expect(readCookie("missing")).toBeNull();
  });
});
