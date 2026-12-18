import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { authenticated, envelope, mockApi, testUser, unauthenticated } from "@/test/utils";
import { AuthProvider, useAuth } from "./useAuth";

function Probe() {
  const { user, loading, register, login, logout } = useAuth();
  if (loading) return <p>loading</p>;
  return (
    <div>
      <p data-testid="user">{user ? user.email : "signed out"}</p>
      <button onClick={() => register("owner@example.com", "Bakery#2026", "Asha Owner")}>register</button>
      <button onClick={() => login("owner@example.com", "Bakery#2026")}>login</button>
      <button onClick={() => logout().catch(() => undefined)}>logout</button>
    </div>
  );
}

function renderProbe(client = new QueryClient({ defaultOptions: { queries: { retry: false } } })) {
  render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <Probe />
      </AuthProvider>
    </QueryClientProvider>,
  );
  return client;
}

describe("AuthProvider", () => {
  it("treats a 401 from /auth/me/ as signed out", async () => {
    mockApi([unauthenticated]);
    renderProbe();
    expect(await screen.findByText("signed out")).toBeInTheDocument();
  });

  it("exposes the new user immediately after registration", async () => {
    mockApi([unauthenticated, { method: "POST", path: "/api/auth/register/", status: 201, body: envelope(testUser) }]);
    renderProbe();
    await userEvent.click(await screen.findByRole("button", { name: "register" }));
    expect(await screen.findByText("owner@example.com")).toBeInTheDocument();
  });

  it("exposes the user after login and drops data cached by the previous session", async () => {
    mockApi([unauthenticated, { method: "POST", path: "/api/auth/login/", body: envelope(testUser) }]);
    const client = renderProbe();
    client.setQueryData(["businesses"], [{ id: "someone-elses" }]);
    await userEvent.click(await screen.findByRole("button", { name: "login" }));
    expect(await screen.findByText("owner@example.com")).toBeInTheDocument();
    expect(client.getQueryData(["businesses"])).toBeUndefined();
  });

  it("signs out locally even if the server call fails", async () => {
    mockApi([authenticated, { method: "POST", path: "/api/auth/logout/", status: 500, body: { status: "error", errors: [] } }]);
    const client = renderProbe();
    localStorage.setItem("guidai.activeBusiness", "b1");
    expect(await screen.findByText("owner@example.com")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "logout" }));
    expect(await screen.findByText("signed out")).toBeInTheDocument();
    expect(localStorage.getItem("guidai.activeBusiness")).toBeNull();
    expect(client.getQueryData(["me"])).toBeNull();
  });
});
