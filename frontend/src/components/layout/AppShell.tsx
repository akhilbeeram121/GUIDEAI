import { Bell, Building2, Calculator, ChartLine, ChevronDown, Compass, FileText, Landmark, LayoutDashboard, ListChecks, LogOut, Menu, MessageSquare, Milestone, Plug, Plus, Settings, ShieldAlert, ShieldCheck, Sparkles, UserRound, Users } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useMatch, useNavigate } from "react-router";

import { LanguageSelector } from "@/components/accessibility/LanguageSelector";
import { VoiceModeToggle } from "@/components/accessibility/VoiceModeToggle";
import { VoiceStatusIndicator } from "@/components/accessibility/VoiceStatusIndicator";
import { Logo } from "@/components/common/Logo";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown";
import { useBusinesses, useNotifications, useSystemStatus } from "@/hooks/queries";
import { useAuth } from "@/hooks/useAuth";
import { cn } from "@/lib/format";

const NAV = [
  {
    heading: "Workspace",
    items: [
      { to: "", label: "Overview", icon: LayoutDashboard, end: true },
      { to: "chat", label: "Ask GuidAI", icon: MessageSquare },
      { to: "profile", label: "Business profile", icon: Building2 },
    ],
  },
  {
    heading: "Intelligence",
    items: [
      { to: "analysis", label: "Run analysis", icon: Sparkles },
      { to: "market", label: "Market", icon: Compass },
      { to: "competitors", label: "Competitors", icon: Users },
      { to: "financials", label: "Financials", icon: Calculator },
      { to: "requirements", label: "Requirements", icon: Landmark },
    ],
  },
  {
    heading: "Execution",
    items: [
      { to: "roadmap", label: "Roadmap", icon: Milestone },
      { to: "tasks", label: "Tasks", icon: ListChecks },
      { to: "performance", label: "Performance", icon: ChartLine },
      { to: "reports", label: "Reports", icon: FileText },
    ],
  },
  {
    heading: "Data",
    items: [
      { to: "integrations", label: "Integrations", icon: Plug },
      { to: "mentor-recommendations", label: "Mentor feedback", icon: MessageSquare },
      { to: "settings", label: "Business settings", icon: Settings },
    ],
  },
];

function BusinessSwitcher({ businessId }: { businessId?: string }) {
  const { data } = useBusinesses();
  const navigate = useNavigate();
  const current = data?.find((b) => b.id === businessId);
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          className="flex w-full items-center gap-3 rounded-xl border border-white/10 bg-white/5 px-3 py-2.5 text-left text-white transition hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-blue"
        >
          <span className="sr-only">Switch business: </span>
          <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-orange text-sm font-bold text-[#1b1300]">{(current?.name ?? "G").slice(0, 1).toUpperCase()}</span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-semibold">{current?.name ?? "Choose a business"}</span>
            <span className="block truncate text-xs text-white/65">{current ? current.short_id : `${data?.length ?? 0} business${data?.length === 1 ? "" : "es"}`}</span>
          </span>
          <ChevronDown className="size-4 text-white/70" aria-hidden="true" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-64">
        <DropdownMenuLabel>Your businesses</DropdownMenuLabel>
        {data?.map((b) => (
          <DropdownMenuItem key={b.id} onSelect={() => navigate(`/app/b/${b.id}`)} className={b.id === businessId ? "bg-secondary" : undefined}>
            <Building2 /> <span className="truncate">{b.name}</span>
          </DropdownMenuItem>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate("/app/new")}>
          <Plus /> New business
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function SidebarContent({ businessId, onNavigate }: { businessId?: string; onNavigate?: () => void }) {
  const { user } = useAuth();
  const isAdmin = Boolean(user?.roles?.includes("admin"));
  return (
    <div className="flex h-full flex-col gap-5 bg-navy px-3 py-4 text-white">
      <Link to={isAdmin ? "/admin" : "/app"} className="px-2" onClick={onNavigate}>
        <Logo light />
      </Link>
      {!isAdmin ? <BusinessSwitcher businessId={businessId} /> : null}
      {businessId && !isAdmin ? (
        <nav aria-label="Business navigation" className="scrollbar-thin -mx-1 flex-1 space-y-5 overflow-y-auto px-1">
          {NAV.map((group) => (
            <div key={group.heading}>
              <p className="mb-1.5 px-3 text-[0.68rem] font-semibold uppercase tracking-[0.16em] text-white/70">{group.heading}</p>
              <ul className="space-y-0.5">
                {group.items.map((item) => (
                  <li key={item.label}>
                    <NavLink
                      to={`/app/b/${businessId}${item.to ? `/${item.to}` : ""}`}
                      end={item.end}
                      onClick={onNavigate}
                      className={({ isActive }) =>
                        cn(
                          "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-blue",
                          isActive ? "bg-white text-navy shadow-sm" : "text-white/80 hover:bg-white/10 hover:text-white",
                        )
                      }
                    >
                      <item.icon className="size-4 shrink-0" aria-hidden="true" />
                      {item.label}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
      ) : isAdmin ? (
        <div className="flex-1" />
      ) : (
        <div className="flex-1 px-2 text-sm text-white/70">Select or create a business to see its workspace.</div>
      )}
      <div className="border-t border-white/10 pt-3">
        {isAdmin ? (
          <div className="mb-2 space-y-0.5">
            <p className="mb-1 px-3 text-[0.68rem] font-semibold uppercase tracking-[0.16em] text-white/70">Admin</p>
            <NavLink to="/admin" end onClick={onNavigate} className="flex items-center gap-3 rounded-lg px-3 py-1.5 text-sm text-white/80 hover:bg-white/10 hover:text-white">
              <LayoutDashboard className="size-4" aria-hidden="true" /> Dashboard
            </NavLink>
            <NavLink to="/admin/users" onClick={onNavigate} className="flex items-center gap-3 rounded-lg px-3 py-1.5 text-sm text-white/80 hover:bg-white/10 hover:text-white">
              <Users className="size-4" aria-hidden="true" /> Users
            </NavLink>
            <NavLink to="/admin/mentors" onClick={onNavigate} className="flex items-center gap-3 rounded-lg px-3 py-1.5 text-sm text-white/80 hover:bg-white/10 hover:text-white">
              <ShieldCheck className="size-4" aria-hidden="true" /> Mentors
            </NavLink>
            <NavLink to="/admin/audit-logs" onClick={onNavigate} className="flex items-center gap-3 rounded-lg px-3 py-1.5 text-sm text-white/80 hover:bg-white/10 hover:text-white">
              <ShieldAlert className="size-4" aria-hidden="true" /> Audit Logs
            </NavLink>
          </div>
        ) : null}
        <NavLink to="/app/account" onClick={onNavigate} className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-white/80 hover:bg-white/10 hover:text-white">
          <UserRound className="size-4" aria-hidden="true" /> Account & privacy
        </NavLink>
      </div>
    </div>
  );
}

function NotificationBell() {
  const { data } = useNotifications();
  const unread = data?.unread ?? 0;
  return (
    <Button asChild variant="ghost" size="icon" className="relative" aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}>
      <Link to="/app/notifications">
        <Bell />
        {unread ? (
          <span className="absolute right-1.5 top-1.5 grid min-w-4 place-items-center rounded-full bg-accent px-1 text-[0.65rem] font-bold leading-4 text-accent-foreground">{unread > 9 ? "9+" : unread}</span>
        ) : null}
      </Link>
    </Button>
  );
}

function UserMenu() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" className="gap-2 px-2">
          <span className="sr-only">Account menu: </span>
          <span className="grid size-8 place-items-center rounded-full bg-secondary text-sm font-semibold text-navy">{(user?.full_name || user?.email || "?").slice(0, 1).toUpperCase()}</span>
          <span className="hidden max-w-36 truncate text-sm font-medium md:inline">{user?.full_name || user?.email}</span>
          <ChevronDown className="hidden md:inline" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent>
        <DropdownMenuLabel className="normal-case tracking-normal">{user?.email}</DropdownMenuLabel>
        <DropdownMenuItem onSelect={() => navigate("/app/account")}>
          <UserRound /> Account & privacy
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          onSelect={() => {
            // Leave the protected page before the session ends, so the sign-in page is not given it as "next".
            navigate("/login", { replace: true, state: { signedOut: true } });
            logout().catch(() => undefined);
          }}
        >
          <LogOut /> Sign out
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
  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);
  useEffect(() => {
    if (businessId) localStorage.setItem("guidai.activeBusiness", businessId);
  }, [businessId]);

  return (
    <div className="min-h-dvh bg-background">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[60] focus:rounded-md focus:bg-card focus:px-3 focus:py-2 focus:shadow">
        Skip to content
      </a>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 lg:block">
        <SidebarContent businessId={businessId} />
      </aside>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent side="left" className="p-0" aria-describedby={undefined}>
          <DialogTitle className="sr-only">Navigation</DialogTitle>
          <SidebarContent businessId={businessId} onNavigate={() => setOpen(false)} />
        </DialogContent>
      </Dialog>
      <div className="lg:pl-64">
        {status.data?.demo_mode ? (
          <div className="border-b border-[#ffd29e] bg-[#fff3e2] px-4 py-2 text-center text-xs font-medium text-[#6b3500]" role="note">
            Demo mode: research results come from labelled fixtures (“Demo data”), not real sources.
          </div>
        ) : null}
        <header className="sticky top-0 z-20 flex h-16 items-center gap-1.5 border-b border-border bg-background/85 px-3 backdrop-blur sm:gap-2 sm:px-6">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open navigation">
            <Menu />
          </Button>
          <div className="flex-1" />
          <div className="hidden sm:inline-flex">
            <VoiceStatusIndicator compact />
          </div>
          <VoiceModeToggle />
          <LanguageSelector businessId={businessId} />
          <NotificationBell />
          <UserMenu />
        </header>
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-7xl px-4 py-6 focus:outline-none sm:px-6 lg:px-8 lg:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}
