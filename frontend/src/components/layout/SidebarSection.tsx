import { ChevronDown } from "lucide-react";

import { SidebarItem } from "@/components/layout/SidebarItem";
import { resolveBusinessTarget, type NavigationSection } from "@/config/navigation";
import { cn } from "@/lib/format";

interface SidebarSectionProps {
  section: NavigationSection;
  businessId?: string;
  isOpen: boolean;
  collapsed?: boolean;
  mobile?: boolean;
  onToggle: () => void;
  onNavigate?: () => void;
}

export function SidebarSection({
  section,
  businessId,
  isOpen,
  collapsed = false,
  mobile = false,
  onToggle,
  onNavigate,
}: SidebarSectionProps) {
  return (
    <div className="mt-3 pt-1">
      {!collapsed ? (
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={isOpen}
          className="mb-1 flex w-full cursor-pointer items-center justify-between px-3 py-1 text-[11px] font-semibold tracking-[1px] text-[#B7CBF2] uppercase transition-colors duration-150 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#B7CBF2]"
        >
          <span>{section.title}</span>
          <ChevronDown
            className={cn("size-3.5 transition-transform duration-200", !isOpen && "-rotate-90")}
            aria-hidden="true"
          />
        </button>
      ) : (
        <div className="mx-auto my-2 h-px w-8 bg-[rgba(255,255,255,0.15)]" aria-hidden="true" />
      )}

      <div
        className={cn(
          "grid transition-[grid-template-rows,opacity] duration-200 ease-out",
          collapsed || isOpen ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0",
        )}
      >
        <div className="overflow-hidden">
          <div>
            {section.items.map((item) => (
              <SidebarItem
                key={item.id}
                item={item}
                target={resolveBusinessTarget(businessId, item.to)}
                collapsed={collapsed}
                mobile={mobile}
                onNavigate={onNavigate}
              />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
