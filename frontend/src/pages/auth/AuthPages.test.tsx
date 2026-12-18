import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { authenticated, envelope, errorEnvelope, mockApi, renderWithProviders, testUser, unauthenticated } from "@/test/utils";
import { LoginPage, RegisterPage } from "./AuthPages";

describe("LoginPage", () => {
  it("labels its fields and validates before calling the server", async () => {
    const { calls } = mockApi([unauthenticated]);
    renderWithProviders(<LoginPage />, { route: "/login", path: "/login" });
    await userEvent.click(await screen.findByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
    expect(calls.some((c) => c.url === "/api/auth/login/")).toBe(false);
  });

  it("signs in with CSRF protection and follows a safe next link", async () => {
    const { calls } = mockApi([unauthenticated, { method: "POST", path: "/api/auth/login/", body: envelope(testUser) }]);
    renderWithProviders(<LoginPage />, { route: "/login?next=%2Fapp%2Fnew", path: "/login" });
    await userEvent.type(await screen.findByLabelText("Email"), "owner@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Bakery#2026");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByTestId("location")).toHaveTextContent("/app/new");
    const login = calls.find((c) => c.url === "/api/auth/login/");
    expect(login?.headers["X-CSRFToken"]).toBe("test-csrf-token");
    expect(login?.body).toEqual({ email: "owner@example.com", password: "Bakery#2026" });
  });

  it("ignores next links that leave the app", async () => {
    mockApi([unauthenticated, { method: "POST", path: "/api/auth/login/", body: envelope(testUser) }]);
    renderWithProviders(<LoginPage />, { route: "/login?next=https%3A%2F%2Fevil.example", path: "/login" });
    await userEvent.type(await screen.findByLabelText("Email"), "owner@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Bakery#2026");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByTestId("location")).toHaveTextContent(/^\/app$/);
  });

  it("shows the server's error message when sign-in fails", async () => {
    mockApi([
      unauthenticated,
      { method: "POST", path: "/api/auth/login/", status: 400, body: errorEnvelope([{ code: "invalid_credentials", message: "Email or password is incorrect." }]) },
    ]);
    renderWithProviders(<LoginPage />, { route: "/login", path: "/login" });
    await userEvent.type(await screen.findByLabelText("Email"), "owner@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Email or password is incorrect.");
  });

  it("redirects a signed-in user straight to the workspace", async () => {
    mockApi([authenticated]);
    renderWithProviders(<LoginPage />, { route: "/login", path: "/login" });
    expect(await screen.findByTestId("location")).toHaveTextContent("/app");
  });
});

describe("RegisterPage", () => {
  it("checks the password rules and confirmation on the client", async () => {
    mockApi([unauthenticated]);
    renderWithProviders(<RegisterPage />, { route: "/register", path: "/register" });
    await userEvent.type(await screen.findByLabelText("Email"), "new@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "12345678");
    await userEvent.type(screen.getByLabelText("Confirm password"), "87654321");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("The password cannot be only numbers.")).toBeInTheDocument();
    expect(screen.getByText("Passwords do not match.")).toBeInTheDocument();
  });

  it("maps server field errors onto the matching inputs", async () => {
    mockApi([
      unauthenticated,
      { method: "POST", path: "/api/auth/register/", status: 400, body: errorEnvelope([{ code: "invalid", field: "email", message: "An account with this email already exists." }]) },
    ]);
    renderWithProviders(<RegisterPage />, { route: "/register", path: "/register" });
    await userEvent.type(await screen.findByLabelText("Email"), "taken@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Bakery#2026");
    await userEvent.type(screen.getByLabelText("Confirm password"), "Bakery#2026");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    const error = await screen.findByText("An account with this email already exists.");
    expect(error).toHaveAttribute("id", "email-error");
  });

  it("creates the account and continues to workspace creation", async () => {
    const { calls } = mockApi([unauthenticated, { method: "POST", path: "/api/auth/register/", status: 201, body: envelope(testUser) }]);
    renderWithProviders(<RegisterPage />, { route: "/register", path: "/register" });
    await userEvent.type(await screen.findByLabelText("Your name (optional)"), "Asha Owner");
    await userEvent.type(screen.getByLabelText("Email"), "owner@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Bakery#2026");
    await userEvent.type(screen.getByLabelText("Confirm password"), "Bakery#2026");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/app/new"));
    expect(calls.find((c) => c.url === "/api/auth/register/")?.body).toEqual({ email: "owner@example.com", password: "Bakery#2026", full_name: "Asha Owner" });
  });
});
