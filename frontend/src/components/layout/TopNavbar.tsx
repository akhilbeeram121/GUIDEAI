import { Bell, ChevronDown, Globe, Menu } from "lucide-react";
import { useNavigate } from "react-router";

import { VoiceModeToggle } from "@/components/accessibility/VoiceModeToggle";
import { VoiceStatusIndicator } from "@/components/accessibility/VoiceStatusIndicator";
import { Breadcrumbs } from "@/components/layout/Breadcrumbs";
import { UserMenu } from "@/components/layout/UserMenu";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown";
import { useNotifications } from "@/hooks/queries";
import { api } from "@/lib/api";
import { cn, relative } from "@/lib/format";
import { LOCALE_OPTIONS, useLocale } from "@/lib/i18n";

function LanguageDropdown({ businessId }: { businessId?: string }) {
  const { locale, setLocale } = useLocale();
  const current = LOCALE_OPTIONS.find((opt) => opt.code === locale) ?? LOCALE_OPTIONS[0];

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          aria-label={`Language: ${current.label}`}
          className="hidden h-9 gap-1.5 rounded-lg border-[#E4E9F2] bg-white px-2.5 text-xs font-medium text-[#101828] hover:bg-[#F6F9FF] sm:inline-flex"
        >
          <Globe className="size-3.5 text-[#667085]" aria-hidden="true" />
          <span>{current.label}</span>
          <ChevronDown className="size-3.5 text-[#667085]" aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-40">
        <DropdownMenuLabel>Language</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {LOCALE_OPTIONS.map((opt) => (
          <DropdownMenuItem
            key={opt.code}
            onSelect={() => {
              setLocale(opt.code);
              if (businessId) {
                const fullLocale = opt.code === "te" ? "te-IN" : opt.code === "hi" ? "hi-IN" : "en-IN";
                api(`/businesses/${businessId}/`, { method: "PATCH", body: { locale: fullLocale } }).catch(() => undefined);
              }
            }}
            className={cn(locale === opt.code && "bg-[#F6F9FF] font-semibold text-[#155EEF]")}
          >
            {opt.label}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function NotificationBell() {
  const { data } = useNotifications();
  const { t } = useLocale();
  const navigate = useNavigate();
  const unread = data?.unread ?? 0;
  const items = data?.results?.slice(0, 5) ?? [];

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="relative text-[#101828] hover:bg-[#F6F9FF]"
          aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        >
          <Bell className="size-5 stroke-[1.7]" />
          {unread > 0 ? (
            <span className="absolute top-1.5 right-1.5 grid min-w-4 place-items-center rounded-full bg-[#FF7900] px-1 text-[10px] leading-4 font-bold text-white">
              {unread > 9 ? "9+" : unread}
            </span>
          ) : null}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <DropdownMenuLabel className="flex items-center justify-between">
          <span>{t("notifications.title")}</span>
          {unread > 0 ? <span className="text-xs font-normal text-[#667085]">{unread} unread</span> : null}
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        {items.length ? (
          items.map((item) => (
            <DropdownMenuItem
              key={item.id}
              onSelect={() => navigate(item.link || "/app/notifications")}
              className="flex flex-col items-start gap-0.5 py-2.5"
            >
              <div className="flex w-full items-center justify-between gap-2">
                <span className={cn("truncate text-sm text-[#101828]", !item.read_at ? "font-semibold" : "font-medium")}>
                  {item.title}
                </span>
                <span className="shrink-0 text-[11px] text-[#667085]">{relative(item.created_at)}</span>
              </div>
              {item.body ? <p className="line-clamp-2 text-xs text-[#667085]">{item.body}</p> : null}
            </DropdownMenuItem>
          ))
        ) : (
          <div className="px-3 py-4 text-center text-xs text-[#667085]">{t("notifications.empty")}</div>
        )}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate("/app/notifications")} className="justify-center font-medium text-[#155EEF]">
          {t("notifications.viewAll")}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

interface TopNavbarProps {
  businessId?: string;
  onOpenMobileMenu: () => void;
}

export function TopNavbar({ businessId, onOpenMobileMenu }: TopNavbarProps) {
  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-[#E4E9F2] bg-white px-4 md:px-6 lg:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <Button
          variant="ghost"
          size="icon"
          className="md:hidden"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation"
        >
          <Menu className="size-5" />
        </Button>
        <Breadcrumbs />
      </div>
      <div className="flex shrink-0 items-center gap-2 sm:gap-2.5">
        <div className="hidden sm:flex">
          <VoiceStatusIndicator compact />
        </div>
        <VoiceModeToggle />
        <LanguageDropdown businessId={businessId} />
        <NotificationBell />
        <UserMenu businessId={businessId} />
      </div>
    </header>
  );
}
