import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { Link } from "react-router";

import { Logo, LogoMark } from "@/components/common/Logo";
import { Tooltip } from "@/components/ui/misc";
import { cn } from "@/lib/format";

interface SidebarHeaderProps {
  to: string;
  collapsed?: boolean;
  onNavigate?: () => void;
  onToggleCollapse?: () => void;
}

export function SidebarHeader({ to, collapsed = false, onNavigate, onToggleCollapse }: SidebarHeaderProps) {
  const toggleBtn = onToggleCollapse ? (
    <button
      type="button"
      onClick={onToggleCollapse}
      aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
      className="hidden size-8 shrink-0 cursor-pointer place-items-center rounded-lg bg-transparent text-[#B7CBF2] transition-colors duration-150 hover:bg-white/8 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#B7CBF2] md:grid"
    >
      {collapsed ? <PanelLeftOpen className="size-[18px] stroke-[1.7]" /> : <PanelLeftClose className="size-[18px] stroke-[1.7]" />}
    </button>
  ) : null;

  return (
    <div className={cn("flex shrink-0 items-center", collapsed ? "flex-col gap-2" : "justify-between gap-2")}>
      <Link
        to={to}
        onClick={onNavigate}
        aria-label="GuidAI Home"
        className="inline-flex items-center rounded-lg py-0.5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#B7CBF2]"
      >
        {collapsed ? <LogoMark className="size-8" /> : <Logo light />}
      </Link>
      {toggleBtn ? (
        collapsed ? (
          <Tooltip content="Expand sidebar">{toggleBtn}</Tooltip>
        ) : (
          toggleBtn
        )
      ) : null}
    </div>
  );
}
