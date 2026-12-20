import { NavLink, useNavigate } from "react-router";

import { Tooltip } from "@/components/ui/misc";
import type { NavigationItem } from "@/config/navigation";
import { cn } from "@/lib/format";

interface SidebarItemProps {
  item: NavigationItem;
  target: string | null;
  collapsed?: boolean;
  mobile?: boolean;
  onNavigate?: () => void;
}

export function SidebarItem({ item, target, collapsed = false, mobile = false, onNavigate }: SidebarItemProps) {
  const navigate = useNavigate();

  const sharedClass = cn(
    "my-[2px] flex w-full items-center rounded-[8px] border-0 shadow-none text-[14px] transition-[background-color,color] duration-160 ease-out focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#B7CBF2]",
    mobile ? "min-h-[44px] gap-3 px-3 py-2" : collapsed ? "mx-auto size-[38px] justify-center" : "min-h-[38px] gap-3 px-3 py-2",
  );

  if (!target) {
    const disabledBtn = (
      <button
        type="button"
        aria-disabled="true"
        onClick={() => {
          navigate("/app");
          onNavigate?.();
        }}
        className={cn(
          sharedClass,
          "cursor-pointer bg-transparent font-medium text-white/60 hover:bg-[rgba(255,255,255,0.08)] hover:text-white/90",
        )}
      >
        <item.icon className="size-[18px] shrink-0 stroke-[1.7]" aria-hidden="true" />
        {!collapsed ? <span className="truncate">{item.label}</span> : null}
      </button>
    );

    return collapsed && !mobile ? <Tooltip content={`${item.label} (Select a business)`}>{disabledBtn}</Tooltip> : disabledBtn;
  }

  const link = (
    <NavLink
      to={target}
      end={item.end}
      onClick={onNavigate}
      aria-label={collapsed ? item.label : undefined}
      className={({ isActive }) =>
        cn(
          sharedClass,
          "cursor-pointer no-underline",
          isActive
            ? "bg-[rgba(255,255,255,0.15)] font-semibold text-white"
            : "bg-transparent font-medium text-white hover:bg-[rgba(255,255,255,0.08)]",
        )
      }
    >
      <item.icon className="size-[18px] shrink-0 stroke-[1.7]" aria-hidden="true" />
      {!collapsed ? <span className="truncate">{item.label}</span> : null}
    </NavLink>
  );

  if (collapsed && !mobile) {
    return (
      <Tooltip content={item.label}>
        <span className="block">{link}</span>
      </Tooltip>
    );
  }

  return link;
}
