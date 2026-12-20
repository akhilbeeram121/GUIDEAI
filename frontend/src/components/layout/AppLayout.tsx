import { useEffect, type ReactNode } from "react";
import { useLocation, useMatch } from "react-router";

import { FloatingAIAssistant } from "@/components/layout/FloatingAIAssistant";
import { MobileSidebar } from "@/components/layout/MobileSidebar";
import { Sidebar } from "@/components/layout/Sidebar";
import { TopNavbar } from "@/components/layout/TopNavbar";
import { useBusinesses, useSystemStatus } from "@/hooks/queries";
import { useSidebar } from "@/hooks/useSidebar";
import { cn } from "@/lib/format";

export function AppLayout({ children }: { children: ReactNode }) {
  const match = useMatch("/app/b/:businessId/*");
  const routeBusinessId = match?.params.businessId;
  const location = useLocation();
  const status = useSystemStatus();
  const { data: businesses } = useBusinesses();
  const rememberedId =
    typeof window !== "undefined" ? window.localStorage.getItem("guidai.activeBusiness") ?? undefined : undefined;
  const validRememberedId = businesses?.some((b) => b.id === rememberedId) ? rememberedId : businesses?.[0]?.id;
  const businessId = routeBusinessId ?? (location.pathname === "/app" ? undefined : validRememberedId);
  const { collapsed, toggleCollapsed, mobileOpen, setMobileOpen, openSections, toggleSection } = useSidebar(
    location.pathname,
  );

  useEffect(() => {
    if (routeBusinessId) {
      try {
        window.localStorage.setItem("guidai.activeBusiness", routeBusinessId);
      } catch {
        /* ignore storage errors */
      }
    }
  }, [routeBusinessId]);

  return (
    <div className="min-h-dvh bg-white">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[60] focus:rounded-md focus:bg-white focus:px-3 focus:py-2 focus:text-[#101828] focus:shadow"
      >
        Skip to content
      </a>

      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-30 hidden transition-[width] duration-250 ease-out md:block",
          collapsed ? "w-[72px]" : "w-[248px]",
        )}
      >
        <Sidebar
          businessId={businessId}
          collapsed={collapsed}
          openSections={openSections}
          onToggleSection={toggleSection}
          onToggleCollapse={toggleCollapsed}
        />
      </aside>

      <MobileSidebar
        open={mobileOpen}
        onOpenChange={setMobileOpen}
        businessId={businessId}
        openSections={openSections}
        onToggleSection={toggleSection}
      />

      <div
        className={cn(
          "min-w-0 transition-[padding] duration-250 ease-out",
          collapsed ? "md:pl-[72px]" : "md:pl-[248px]",
        )}
      >
        {status.data?.demo_mode ? (
          <div
            className="border-b border-[#ffd29e] bg-[#fff3e2] px-4 py-2 text-center text-xs font-medium text-[#6b3500]"
            role="note"
          >
            Demo mode: research results come from labelled fixtures (“Demo data”), not real sources.
          </div>
        ) : null}

        <TopNavbar businessId={businessId} onOpenMobileMenu={() => setMobileOpen(true)} />

        <main
          id="main"
          tabIndex={-1}
          className="mx-auto w-full max-w-[1440px] p-4 focus:outline-none md:p-6 lg:p-8"
        >
          {children}
        </main>
      </div>

      <FloatingAIAssistant businessId={businessId} />
    </div>
  );
}
