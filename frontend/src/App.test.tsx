import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { mockApi, unauthenticated } from "@/test/utils";

describe("App routing", () => {
  it("sends an unauthenticated visitor from a protected page to sign-in, keeping the destination", async () => {
    window.history.pushState({}, "", "/app/notifications");
    mockApi([unauthenticated]);
    // The browser router reads the URL when the module loads, so import after setting it.
    const { App } = await import("./App");
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    await waitFor(() => expect(window.location.pathname).toBe("/login"));
    expect(new URLSearchParams(window.location.search).get("next")).toBe("/app/notifications");
  });
});
