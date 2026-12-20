import { screen } from "@testing-library/react";
import { StrictMode } from "react";
import { describe, expect, it } from "vitest";
import { authenticated, envelope, mockApi, renderWithProviders } from "@/test/utils";
import AppHome from "./AppHome";

const business = (id: string, name: string, onboarding_status: string) => ({
  id, name, short_id: `BUS-${id.toUpperCase()}`, currency: "INR", timezone: "Asia/Kolkata", onboarding_status, completeness: 0.5, updated_at: "2026-12-18T10:00:00Z",
});
const two = [business("bakery1", "Sweet Crust Bakery", "confirmed"), business("salon1", "Glow Salon", "in_progress")];
const stubs = ["/app/b/:businessId", "/app/b/:businessId/onboarding"];

describe("AppHome", () => {
  it("reopens the last active draft once per session, even under StrictMode double rendering", async () => {
    mockApi([authenticated, { path: "/api/businesses/", body: envelope(two) }]);
    localStorage.setItem("guidai.activeBusiness", "salon1");
    sessionStorage.removeItem("guidai.autoOpened");
    renderWithProviders(
      <StrictMode>
        <AppHome />
      </StrictMode>,
      { route: "/app", path: "/app", stubs },
    );
    expect(await screen.findByTestId("location")).toHaveTextContent("/app/b/salon1/onboarding");
    expect(sessionStorage.getItem("guidai.autoOpened")).toBe("1");
  });

  it("shows every business after the automatic reopen has happened", async () => {
    mockApi([authenticated, { path: "/api/businesses/", body: envelope(two) }]);
    localStorage.setItem("guidai.activeBusiness", "salon1");
    sessionStorage.setItem("guidai.autoOpened", "1");
    renderWithProviders(<AppHome />, { route: "/app", path: "/app", stubs });
    expect(await screen.findByRole("heading", { level: 1, name: "Your businesses" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Glow Salon/ })).toHaveAttribute("href", "/app/b/salon1/onboarding");
    expect(screen.getByRole("link", { name: /Sweet Crust Bakery/ })).toHaveAttribute("href", "/app/b/bakery1");
  });

  it("invites the owner to create the first workspace without duplicate CTA", async () => {
    mockApi([authenticated, { path: "/api/businesses/", body: envelope([]) }]);
    renderWithProviders(<AppHome />, { route: "/app", path: "/app", stubs });
    expect(await screen.findByRole("heading", { name: "Create your first business" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Start business briefing/i })).toHaveAttribute("href", "/app/new");
    expect(screen.queryByRole("link", { name: /New business/i })).not.toBeInTheDocument();
  });
});
