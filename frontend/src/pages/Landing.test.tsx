import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { authenticated, mockApi, renderWithProviders, unauthenticated } from "@/test/utils";
import { Landing } from "./Landing";

describe("Landing", () => {
  it("introduces GuidAI and sends visitors to registration", async () => {
    mockApi([unauthenticated]);
    renderWithProviders(<Landing />);
    expect(screen.getByRole("heading", { level: 1, name: /your ai partner for business growth/i })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Get started" })).toHaveAttribute("href", "/register");
    expect(screen.getByRole("link", { name: /start your business briefing/i })).toHaveAttribute("href", "/register");
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
  });

  it("labels the example card as illustrative rather than a real result", () => {
    mockApi([unauthenticated]);
    renderWithProviders(<Landing />);
    expect(screen.getByText(/illustrative figures from the prd example/i)).toBeInTheDocument();
  });

  it("offers the workspace to a signed-in owner", async () => {
    mockApi([authenticated]);
    renderWithProviders(<Landing />);
    expect(await screen.findByRole("link", { name: "Open workspace" })).toHaveAttribute("href", "/app");
  });
});
