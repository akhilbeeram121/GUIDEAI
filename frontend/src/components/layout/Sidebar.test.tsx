import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { AppLayout } from "@/components/layout/AppLayout";
import { TooltipProvider } from "@/components/ui/misc";
import { VoiceModeProvider } from "@/hooks/useVoiceMode";
import { authenticated, envelope, mockApi, renderWithProviders } from "@/test/utils";

const businesses = [
  {
    id: "biz1",
    name: "Sunrise Bakery",
    short_id: "BUS-BIZ1",
    currency: "INR",
    timezone: "Asia/Kolkata",
    onboarding_status: "confirmed",
    completeness: 0.8,
    updated_at: "2026-12-18T10:00:00Z",
  },
];

const stubs = [
  "/app",
  "/app/new",
  "/app/account",
  "/app/b/:businessId",
  "/app/b/:businessId/market",
  "/app/b/:businessId/competitors",
  "/app/b/:businessId/roadmap",
  "/app/b/:businessId/settings",
];

describe("Sidebar navigation & active state", () => {
  beforeEach(() => {
    localStorage.setItem("guidai.sidebar.collapsed", "false");
  });

  it("shows 'Select business' and highlights zero workspace items when no business is selected", async () => {
    mockApi([
      authenticated,
      { path: "/api/businesses/", body: envelope([]) },
      { path: "/api/notifications/", body: envelope([]) },
      { path: "/api/system/status/", body: { demo_mode: false } },
    ]);

    renderWithProviders(
      <VoiceModeProvider>
        <TooltipProvider>
          <AppLayout>
            <div>Businesses Page</div>
          </AppLayout>
        </TooltipProvider>
      </VoiceModeProvider>,
      { route: "/app", path: "/app", stubs },
    );

    expect(await screen.findByText("Select business")).toBeInTheDocument();
    const activeLinks = document.querySelectorAll('nav[aria-label="Primary navigation"] a[aria-current="page"]');
    expect(activeLinks.length).toBe(0);
  });

  it("highlights only Market when visiting the Market route", async () => {
    mockApi([
      authenticated,
      { path: "/api/businesses/", body: envelope(businesses) },
      { path: "/api/notifications/", body: envelope([]) },
      { path: "/api/system/status/", body: { demo_mode: false } },
    ]);

    renderWithProviders(
      <VoiceModeProvider>
        <TooltipProvider>
          <AppLayout>
            <div>Market Page</div>
          </AppLayout>
        </TooltipProvider>
      </VoiceModeProvider>,
      { route: "/app/b/biz1/market", path: "/app/b/:businessId/market", stubs },
    );

    expect(await screen.findByText("Sunrise Bakery")).toBeInTheDocument();
    const activeLinks = document.querySelectorAll('aside a[aria-current="page"]');
    expect(activeLinks.length).toBe(1);
    expect(activeLinks[0]).toHaveTextContent("Market");
  });

  it("highlights only Overview when visiting the business root route", async () => {
    mockApi([
      authenticated,
      { path: "/api/businesses/", body: envelope(businesses) },
      { path: "/api/notifications/", body: envelope([]) },
      { path: "/api/system/status/", body: { demo_mode: false } },
    ]);

    renderWithProviders(
      <VoiceModeProvider>
        <TooltipProvider>
          <AppLayout>
            <div>Overview Page</div>
          </AppLayout>
        </TooltipProvider>
      </VoiceModeProvider>,
      { route: "/app/b/biz1", path: "/app/b/:businessId", stubs },
    );

    expect(await screen.findByText("Sunrise Bakery")).toBeInTheDocument();
    const activeLinks = document.querySelectorAll('aside a[aria-current="page"]');
    expect(activeLinks.length).toBe(1);
    expect(activeLinks[0]).toHaveTextContent("Overview");
  });
});
