import { useQueryClient } from "@tanstack/react-query";
import { Building2, Check, ChevronDown, Plus } from "lucide-react";
import { useNavigate } from "react-router";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown";
import { Tooltip } from "@/components/ui/misc";
import { useBusinesses } from "@/hooks/queries";
import { cn } from "@/lib/format";
import { useLocale } from "@/lib/i18n";

interface BusinessSwitcherProps {
  businessId?: string;
  collapsed?: boolean;
  onNavigate?: () => void;
}

export function BusinessSwitcher({ businessId, collapsed = false, onNavigate }: BusinessSwitcherProps) {
  const { data } = useBusinesses();
  const { t } = useLocale();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const current = businessId ? data?.find((b) => b.id === businessId) : undefined;
  const displayTitle = current ? current.name : "Select business";
  const initial = current?.name?.trim()?.[0]?.toUpperCase() || "B";

  const handleSelectBusiness = (id: string) => {
    if (businessId && businessId !== id) {
      queryClient.removeQueries({ queryKey: ["business", businessId] });
    }
    try {
      window.localStorage.setItem("guidai.activeBusiness", id);
    } catch {
      /* ignore storage errors */
    }
    navigate(`/app/b/${id}`);
    onNavigate?.();
  };

  const trigger = (
    <DropdownMenuTrigger asChild>
      <button
        type="button"
        aria-label={`${initial} ${displayTitle}, ${t("sidebar.myBusinessLabel")}`}
        className={cn(
          "flex w-full cursor-pointer items-center rounded-[10px] border border-[rgba(255,255,255,0.20)] bg-[rgba(255,255,255,0.08)] text-left text-white transition-colors duration-150 hover:bg-[rgba(255,255,255,0.12)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#B7CBF2]",
          collapsed ? "h-[42px] justify-center p-1.5" : "h-[46px] justify-between gap-2.5 px-3",
        )}
      >
        <span className="flex min-w-0 items-center gap-2.5">
          <span aria-hidden="true" className="grid size-7 shrink-0 place-items-center rounded-md bg-white/15 text-xs font-semibold text-white">
            {current ? `${initial} ` : <Building2 className="size-3.5" aria-hidden="true" />}
          </span>
          {!collapsed ? <span className="truncate text-[14px] font-medium text-white">{displayTitle}</span> : null}
        </span>
        {!collapsed ? <ChevronDown className="size-4 shrink-0 text-[#B7CBF2]" aria-hidden="true" /> : null}
      </button>
    </DropdownMenuTrigger>
  );

  return (
    <DropdownMenu>
      {collapsed ? <Tooltip content={displayTitle}>{trigger}</Tooltip> : trigger}
      <DropdownMenuContent align="start" side="bottom" className="w-64">
        <DropdownMenuLabel>{t("sidebar.yourBusinesses")}</DropdownMenuLabel>
        {data?.length ? (
          data.map((b) => {
            const selected = b.id === current?.id;
            return (
              <DropdownMenuItem
                key={b.id}
                onSelect={() => handleSelectBusiness(b.id)}
                className={cn("justify-between", selected && "bg-secondary font-medium")}
              >
                <span className="flex min-w-0 items-center gap-2">
                  <Building2 className="size-4 shrink-0" />
                  <span className="truncate">{b.location ? `${b.name} / ${b.location}` : b.name}</span>
                </span>
                {selected ? <Check className="size-4 shrink-0 text-[#155EEF]" /> : null}
              </DropdownMenuItem>
            );
          })
        ) : (
          <div className="px-3 py-2 text-xs text-[#667085]">No businesses yet</div>
        )}
        <DropdownMenuSeparator />
        <DropdownMenuItem
          onSelect={() => {
            navigate("/app/new");
            onNavigate?.();
          }}
        >
          <Plus className="size-4 shrink-0" /> {t("sidebar.newBusiness")}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
