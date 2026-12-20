import { Building2, ChevronDown, Globe, LogOut, Settings, UserRound } from "lucide-react";
import { useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/lib/api";
import { cn } from "@/lib/format";
import { LOCALE_OPTIONS, useLocale } from "@/lib/i18n";

export function UserMenu({ businessId }: { businessId?: string }) {
  const { user, logout } = useAuth();
  const { locale, setLocale, t } = useLocale();
  const navigate = useNavigate();
  const initials = (user?.full_name || user?.email || "?")
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0])
    .join("")
    .toUpperCase();

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" className="gap-1.5 px-1.5 hover:bg-[#F5F7FA]" aria-label={`Account menu, ${initials}`}>
          <span aria-hidden="true" className="grid size-8 place-items-center rounded-full bg-[#0B3085] text-xs font-semibold text-white">
            {initials}
          </span>
          <ChevronDown className="size-4 text-[#667085]" aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-60">
        <DropdownMenuLabel className="normal-case tracking-normal">
          <span className="block truncate text-sm font-semibold text-[#101828]">{user?.full_name || "Account"}</span>
          <span className="block truncate text-xs font-normal text-[#667085]">{user?.email}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate("/app/account")}>
          <UserRound className="size-4" /> {t("account.myProfile")}
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => navigate("/app/account")}>
          <Settings className="size-4" /> {t("account.accountSettings")}
        </DropdownMenuItem>
        {businessId ? (
          <DropdownMenuItem onSelect={() => navigate(`/app/b/${businessId}/settings`)}>
            <Building2 className="size-4" /> {t("account.businessSettings")}
          </DropdownMenuItem>
        ) : null}
        <DropdownMenuSeparator />
        <DropdownMenuLabel className="flex items-center gap-1.5 text-[11px] font-semibold text-[#667085] uppercase">
          <Globe className="size-3.5" /> Language Preferences
        </DropdownMenuLabel>
        <div className="flex gap-1 px-2 py-1">
          {LOCALE_OPTIONS.map((opt) => (
            <button
              key={opt.code}
              type="button"
              onClick={() => {
                setLocale(opt.code);
                if (businessId) {
                  const fullLocale = opt.code === "te" ? "te-IN" : opt.code === "hi" ? "hi-IN" : "en-IN";
                  api(`/businesses/${businessId}/`, { method: "PATCH", body: { locale: fullLocale } }).catch(() => undefined);
                }
              }}
              className={cn(
                "flex-1 cursor-pointer rounded-md px-2 py-1 text-xs font-medium transition-colors",
                locale === opt.code
                  ? "bg-[#155EEF] text-white"
                  : "bg-[#F2F4F7] text-[#344054] hover:bg-[#E4E7EC]",
              )}
            >
              {opt.label}
            </button>
          ))}
        </div>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          onSelect={() => {
            navigate("/login", { replace: true, state: { signedOut: true } });
            logout().catch(() => undefined);
          }}
        >
          <LogOut className="size-4" /> {t("account.logout")}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
