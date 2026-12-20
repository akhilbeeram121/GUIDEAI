import {
  BarChart3,
  Bell,
  Briefcase,
  Building2,
  ChevronDown,
  FileText,
  Home,
  LayoutDashboard,
  LogOut,
  Menu,
  Milestone,
  Plus,
  Settings,
  ShieldAlert,
  ShieldCheck,
  UserRound,
  Users,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useMatch, useNavigate } from "react-router";

import { VoiceModeToggle } from "@/components/accessibility/VoiceModeToggle";
import { VoiceStatusIndicator } from "@/components/accessibility/VoiceStatusIndicator";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown";
import { useBusinesses, useNotifications, useSystemStatus } from "@/hooks/queries";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/lib/api";
import { cn, relative } from "@/lib/format";
import { LOCALE_OPTIONS, useLocale, type MessageKey } from "@/lib/i18n";

const PRIMARY_NAV: { to: string; labelKey: MessageKey; icon: typeof Home; end?: boolean }[] = [
  { to: "", labelKey: "nav.home", icon: Home, end: true },
  { to: "profile", labelKey: "nav.myBusiness", icon: Briefcase },
  { to: "analysis", labelKey: "nav.analysis", icon: BarChart3 },
  { to: "roadmap", labelKey: "nav.roadmap", icon: Milestone },
  { to: "reports", labelKey: "nav.reports", icon: FileText },
  { to: "settings", labelKey: "nav.settings", icon: Settings },
];

function SidebarLogo({ to, onClick }: { to: string; onClick?: () => void }) {
  return (
    <Link to={to} onClick={onClick} className="inline-flex items-center px-3 py-1 focus-visible:outline-2 focus-visible:outline-white">
      <span className="text-[22px] font-bold tracking-tight text-white">
        Guid<span className="text-[#FF6500]">AI</span>
      </span>
    </Link>
  );
}

function BusinessSelector({ businessId, onNavigate }: { businessId?: string; onNavigate?: () => void }) {
  const { data } = useBusinesses();
  const { t } = useLocale();
  const navigate = useNavigate();
  const current = data?.find((b) => b.id === businessId) ?? data?.[0];
  const displayTitle = current
    ? current.location
      ? `${current.name} / ${current.location}`
      : current.name
    : t("sidebar.chooseBusiness");

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          aria-label={`${t("sidebar.myBusinessLabel")}: ${displayTitle}`}
          className="flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-left text-white transition-colors duration-150 hover:bg-[#172F57]/70 focus-visible:outline-2 focus-visible:outline-white"
        >
          <span className="min-w-0 flex-1">
            <span className="block text-xs font-medium text-slate-400">{t("sidebar.myBusinessLabel")}</span>
            <span className="mt-0.5 block truncate text-sm font-medium text-white">{displayTitle}</span>
          </span>
          <ChevronDown className="size-4 shrink-0 text-slate-300" aria-hidden="true" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" side="top" className="w-64">
        <DropdownMenuLabel>{t("sidebar.yourBusinesses")}</DropdownMenuLabel>
        {data?.map((b) => (
          <DropdownMenuItem
            key={b.id}
            onSelect={() => {
              navigate(`/app/b/${b.id}`);
              onNavigate?.();
            }}
            className={b.id === businessId ? "bg-secondary font-medium" : undefined}
          >
            <Building2 className="size-4 shrink-0" />
            <span className="truncate">{b.location ? `${b.name} / ${b.location}` : b.name}</span>
          </DropdownMenuItem>
        ))}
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

function SidebarContent({ businessId, onNavigate }: { businessId?: string; onNavigate?: () => void }) {
  const { user } = useAuth();
  const { t } = useLocale();
  const { data: businesses } = useBusinesses();
  const isAdmin = Boolean(user?.roles?.includes("admin"));
  const activeBusinessId = businessId ?? businesses?.[0]?.id;

  return (
    <div className="flex h-full flex-col bg-[#091A36] px-3 py-5 text-white">
      <div className="mb-6">
        <SidebarLogo to={isAdmin ? "/admin" : activeBusinessId ? `/app/b/${activeBusinessId}` : "/app"} onClick={onNavigate} />
      </div>

      {!isAdmin ? (
        <nav aria-label="Primary navigation" className="scrollbar-thin flex-1 space-y-1 overflow-y-auto">
          {PRIMARY_NAV.map((item) => {
            const target = activeBusinessId
              ? `/app/b/${activeBusinessId}${item.to ? `/${item.to}` : ""}`
              : item.to === "settings"
                ? "/app/account"
                : "/app";
            return (
              <NavLink
                key={item.labelKey}
                to={target}
                end={item.end}
                onClick={onNavigate}
                className={({ isActive }) =>
                  cn(
                    "relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-white",
                    isActive
                      ? "bg-[#172F57] text-white before:absolute before:bottom-1.5 before:left-0 before:top-1.5 before:w-[3px] before:rounded-r before:bg-[#FF6500]"
                      : "text-slate-300 hover:bg-[#172F57]/60 hover:text-white",
                  )
                }
              >
                <item.icon className="size-[18px] shrink-0" aria-hidden="true" />
                <span>{t(item.labelKey)}</span>
              </NavLink>
            );
          })}
        </nav>
      ) : (
        <nav aria-label="Admin navigation" className="flex-1 space-y-1">
          <p className="mb-2 px-3 text-[0.68rem] font-semibold uppercase tracking-[0.16em] text-slate-400">Admin</p>
          <NavLink
            to="/admin"
            end
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors duration-150",
                isActive ? "bg-[#172F57] text-white before:absolute before:bottom-1.5 before:left-0 before:top-1.5 before:w-[3px] before:rounded-r before:bg-[#FF6500]" : "text-slate-300 hover:bg-[#172F57]/60 hover:text-white",
              )
            }
          >
            <LayoutDashboard className="size-[18px]" aria-hidden="true" /> Dashboard
          </NavLink>
          <NavLink
            to="/admin/users"
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors duration-150",
                isActive ? "bg-[#172F57] text-white before:absolute before:bottom-1.5 before:left-0 before:top-1.5 before:w-[3px] before:rounded-r before:bg-[#FF6500]" : "text-slate-300 hover:bg-[#172F57]/60 hover:text-white",
              )
            }
          >
            <Users className="size-[18px]" aria-hidden="true" /> Users
          </NavLink>
          <NavLink
            to="/admin/mentors"
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors duration-150",
                isActive ? "bg-[#172F57] text-white before:absolute before:bottom-1.5 before:left-0 before:top-1.5 before:w-[3px] before:rounded-r before:bg-[#FF6500]" : "text-slate-300 hover:bg-[#172F57]/60 hover:text-white",
              )
            }
          >
            <ShieldCheck className="size-[18px]" aria-hidden="true" /> Mentors
          </NavLink>
          <NavLink
            to="/admin/audit-logs"
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors duration-150",
                isActive ? "bg-[#172F57] text-white before:absolute before:bottom-1.5 before:left-0 before:top-1.5 before:w-[3px] before:rounded-r before:bg-[#FF6500]" : "text-slate-300 hover:bg-[#172F57]/60 hover:text-white",
              )
            }
          >
            <ShieldAlert className="size-[18px]" aria-hidden="true" /> Audit Logs
          </NavLink>
        </nav>
      )}

      {!isAdmin ? (
        <div className="mt-auto border-t border-white/10 pt-3">
          <BusinessSelector businessId={activeBusinessId} onNavigate={onNavigate} />
        </div>
      ) : null}
    </div>
  );
}

function LanguageSelector({ businessId }: { businessId?: string }) {
  const { locale, setLocale } = useLocale();
  return (
    <div
      role="group"
      aria-label="Language selector"
      className="inline-flex items-center divide-x divide-[#E2E8F0] rounded-lg border border-[#E2E8F0] bg-white p-0.5 shadow-2xs"
    >
      {LOCALE_OPTIONS.map((opt) => {
        const active = locale === opt.code;
        return (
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
            aria-pressed={active}
            className={cn(
              "px-2.5 py-1 text-xs font-medium transition-colors duration-150 first:rounded-l-md last:rounded-r-md sm:px-3 sm:text-[13px]",
              active ? "bg-[#F1F5F9] font-semibold text-[#0F172A]" : "text-[#64748B] hover:text-[#0F172A]",
            )}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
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
          className="relative text-[#0F172A] hover:bg-[#F5F7FA]"
          aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        >
          <Bell className="size-5" />
          {unread > 0 ? (
            <span className="absolute right-1.5 top-1.5 grid min-w-4 place-items-center rounded-full bg-[#FF6500] px-1 text-[10px] font-bold leading-4 text-white">
              {unread > 9 ? "9+" : unread}
            </span>
          ) : null}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <DropdownMenuLabel className="flex items-center justify-between">
          <span>{t("notifications.title")}</span>
          {unread > 0 ? <span className="text-xs font-normal text-[#64748B]">{unread} unread</span> : null}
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
                <span className={cn("truncate text-sm", !item.read_at ? "font-semibold text-[#0F172A]" : "font-medium text-[#0F172A]")}>
                  {item.title}
                </span>
                <span className="shrink-0 text-[11px] text-[#64748B]">{relative(item.created_at)}</span>
              </div>
              {item.body ? <p className="line-clamp-2 text-xs text-[#64748B]">{item.body}</p> : null}
            </DropdownMenuItem>
          ))
        ) : (
          <div className="px-3 py-4 text-center text-xs text-[#64748B]">{t("notifications.empty")}</div>
        )}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate("/app/notifications")} className="justify-center font-medium text-[#091A36]">
          {t("notifications.viewAll")}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function UserMenu({ businessId }: { businessId?: string }) {
  const { user, logout } = useAuth();
  const { t } = useLocale();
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
        <Button variant="ghost" className="gap-1.5 px-1.5 hover:bg-[#F5F7FA]" aria-label="Account menu">
          <span className="grid size-8 place-items-center rounded-full bg-[#091A36] text-xs font-semibold text-white">
            {initials}
          </span>
          <ChevronDown className="size-4 text-[#64748B]" aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuLabel className="normal-case tracking-normal">
          <span className="block truncate text-sm font-semibold text-[#0F172A]">{user?.full_name || "Account"}</span>
          <span className="block truncate text-xs font-normal text-[#64748B]">{user?.email}</span>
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

export function AppShell({ children }: { children: ReactNode }) {
  const match = useMatch("/app/b/:businessId/*");
  const businessId = match?.params.businessId;
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const status = useSystemStatus();
  const { t } = useLocale();

  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (businessId) localStorage.setItem("guidai.activeBusiness", businessId);
  }, [businessId]);

  return (
    <div className="min-h-dvh bg-[#F5F7FA]">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[60] focus:rounded-md focus:bg-card focus:px-3 focus:py-2 focus:shadow"
      >
        Skip to content
      </a>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[248px] lg:block">
        <SidebarContent businessId={businessId} />
      </aside>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent side="left" className="w-[260px] border-0 bg-[#091A36] p-0" aria-describedby={undefined}>
          <DialogTitle className="sr-only">Navigation</DialogTitle>
          <SidebarContent businessId={businessId} onNavigate={() => setOpen(false)} />
        </DialogContent>
      </Dialog>
      <div className="lg:pl-[248px]">
        {status.data?.demo_mode ? (
          <div className="border-b border-[#ffd29e] bg-[#fff3e2] px-4 py-2 text-center text-xs font-medium text-[#6b3500]" role="note">
            Demo mode: research results come from labelled fixtures (“Demo data”), not real sources.
          </div>
        ) : null}
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-[#E2E8F0] bg-white px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden"
              onClick={() => setOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="size-5" />
            </Button>
            <span className="text-[15px] font-semibold text-[#0F172A] sm:text-base">{t("header.businessOverview")}</span>
          </div>
          <div className="flex items-center gap-2 sm:gap-3">
            <VoiceStatusIndicator compact />
            <VoiceModeToggle />
            <LanguageSelector businessId={businessId} />
            <NotificationBell />
            <UserMenu businessId={businessId} />
          </div>
        </header>
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1360px] px-4 py-6 focus:outline-none sm:px-6 lg:px-8 lg:py-7">
          {children}
        </main>
      </div>
    </div>
  );
}
