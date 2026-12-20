import { BusinessSwitcher } from "@/components/layout/BusinessSwitcher";
import { SidebarHeader } from "@/components/layout/SidebarHeader";
import { SidebarItem } from "@/components/layout/SidebarItem";
import { SidebarSection } from "@/components/layout/SidebarSection";
import {
  ADMIN_NAVIGATION_ITEMS,
  BOTTOM_NAVIGATION_ITEMS,
  NAVIGATION_SECTIONS,
  TOP_NAVIGATION_ITEMS,
  resolveBusinessTarget,
  type NavigationSection,
} from "@/config/navigation";
import { useAuth } from "@/hooks/useAuth";
import { cn } from "@/lib/format";

interface SidebarProps {
  businessId?: string;
  collapsed?: boolean;
  mobile?: boolean;
  openSections: Record<NavigationSection["id"], boolean>;
  onToggleSection: (id: NavigationSection["id"]) => void;
  onToggleCollapse?: () => void;
  onNavigate?: () => void;
}

export function Sidebar({
  businessId,
  collapsed = false,
  mobile = false,
  openSections,
  onToggleSection,
  onToggleCollapse,
  onNavigate,
}: SidebarProps) {
  const { user } = useAuth();
  const isAdmin = Boolean(user?.roles?.includes("admin"));
  const homeTarget = isAdmin ? "/admin" : businessId ? `/app/b/${businessId}` : "/app";

  return (
    <div
      className={cn(
        "flex h-dvh flex-col bg-gradient-to-b from-[#102F73] to-[#0C2864] py-4 text-white",
        collapsed && !mobile ? "px-2.5" : "px-[14px]",
      )}
    >
      <div className="mb-3.5 shrink-0">
        <SidebarHeader
          to={homeTarget}
          collapsed={collapsed && !mobile}
          onNavigate={onNavigate}
          onToggleCollapse={mobile ? undefined : onToggleCollapse}
        />
      </div>

      {!isAdmin ? (
        <>
          <div className="mb-3 shrink-0">
            <BusinessSwitcher businessId={businessId} collapsed={collapsed && !mobile} onNavigate={onNavigate} />
          </div>

          <nav
            aria-label="Primary navigation"
            className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto [scrollbar-width:thin]"
          >
            <div>
              {TOP_NAVIGATION_ITEMS.map((item) => (
                <SidebarItem
                  key={item.id}
                  item={item}
                  target={resolveBusinessTarget(businessId, item.to)}
                  collapsed={collapsed && !mobile}
                  mobile={mobile}
                  onNavigate={onNavigate}
                />
              ))}
            </div>

            {NAVIGATION_SECTIONS.map((section) => (
              <SidebarSection
                key={section.id}
                section={section}
                businessId={businessId}
                isOpen={openSections[section.id] ?? true}
                collapsed={collapsed && !mobile}
                mobile={mobile}
                onToggle={() => onToggleSection(section.id)}
                onNavigate={onNavigate}
              />
            ))}
          </nav>

          <div className="mt-2 shrink-0 border-t border-[rgba(255,255,255,0.15)] pt-2">
            {BOTTOM_NAVIGATION_ITEMS.map((item) => (
              <SidebarItem
                key={item.id}
                item={item}
                target={resolveBusinessTarget(businessId, item.to)}
                collapsed={collapsed && !mobile}
                mobile={mobile}
                onNavigate={onNavigate}
              />
            ))}
          </div>
        </>
      ) : (
        <nav
          aria-label="Admin navigation"
          className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto [scrollbar-width:thin]"
        >
          {!(collapsed && !mobile) ? (
            <p className="mb-2 px-3 text-[11px] font-semibold tracking-[1px] text-[#B7CBF2] uppercase">Admin</p>
          ) : null}
          {ADMIN_NAVIGATION_ITEMS.map((item) => (
            <SidebarItem
              key={item.id}
              item={item}
              target={item.to}
              collapsed={collapsed && !mobile}
              mobile={mobile}
              onNavigate={onNavigate}
            />
          ))}
        </nav>
      )}
    </div>
  );
}
