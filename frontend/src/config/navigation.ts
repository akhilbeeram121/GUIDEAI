import {
  ChartNoAxesCombined,
  ClipboardCheck,
  FileChartColumn,
  Gauge,
  Handshake,
  LayoutDashboard,
  ListChecks,
  Map,
  Puzzle,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Store,
  TrendingUp,
  Users,
  Wallet,
  type LucideIcon,
} from "lucide-react";

export type NavSectionId = "top" | "workspace" | "intelligence" | "execution" | "bottom" | "admin";
export type NavRole = "owner" | "mentor" | "admin";

export interface NavigationItem {
  id: string;
  label: string;
  icon: LucideIcon;
  to: string;
  end?: boolean;
  section: NavSectionId;
  roles: NavRole[];
  translationKey?: string;
}

export interface NavigationSection {
  id: Exclude<NavSectionId, "top" | "bottom" | "admin">;
  title: string;
  items: NavigationItem[];
}

export const TOP_NAVIGATION_ITEMS: NavigationItem[] = [
  {
    id: "profile",
    label: "Business Profile",
    icon: Store,
    to: "profile",
    section: "top",
    roles: ["owner", "mentor"],
    translationKey: "nav.myBusiness",
  },
  {
    id: "mentor-connect",
    label: "Mentor Connect",
    icon: Handshake,
    to: "mentor-recommendations",
    section: "top",
    roles: ["owner", "mentor"],
  },
  {
    id: "mentor-access",
    label: "Mentor access",
    icon: ShieldCheck,
    to: "mentor-access",
    section: "top",
    roles: ["owner"],
  },
];

export const NAVIGATION_SECTIONS: NavigationSection[] = [
  {
    id: "workspace",
    title: "Workspace",
    items: [
      {
        id: "overview",
        label: "Overview",
        icon: LayoutDashboard,
        to: "",
        end: true,
        section: "workspace",
        roles: ["owner", "mentor"],
        translationKey: "nav.home",
      },
      {
        id: "ask-guidai",
        label: "Ask GuidAI",
        icon: Sparkles,
        to: "chat",
        section: "workspace",
        roles: ["owner", "mentor"],
      },
      {
        id: "integrations",
        label: "Integrations",
        icon: Puzzle,
        to: "integrations",
        section: "workspace",
        roles: ["owner", "mentor"],
      },
    ],
  },
  {
    id: "intelligence",
    title: "Intelligence",
    items: [
      {
        id: "run-analysis",
        label: "Run Analysis",
        icon: ChartNoAxesCombined,
        to: "analysis",
        section: "intelligence",
        roles: ["owner", "mentor"],
        translationKey: "nav.analysis",
      },
      {
        id: "market",
        label: "Market",
        icon: TrendingUp,
        to: "market",
        section: "intelligence",
        roles: ["owner", "mentor"],
      },
      {
        id: "competitors",
        label: "Competitors",
        icon: Users,
        to: "competitors",
        section: "intelligence",
        roles: ["owner", "mentor"],
      },
      {
        id: "financials",
        label: "Financials",
        icon: Wallet,
        to: "financials",
        section: "intelligence",
        roles: ["owner", "mentor"],
      },
      {
        id: "requirements",
        label: "Requirements",
        icon: ClipboardCheck,
        to: "requirements",
        section: "intelligence",
        roles: ["owner", "mentor"],
      },
    ],
  },
  {
    id: "execution",
    title: "Execution",
    items: [
      {
        id: "roadmap",
        label: "Roadmap",
        icon: Map,
        to: "roadmap",
        section: "execution",
        roles: ["owner", "mentor"],
        translationKey: "nav.roadmap",
      },
      {
        id: "tasks",
        label: "Tasks",
        icon: ListChecks,
        to: "tasks",
        section: "execution",
        roles: ["owner", "mentor"],
      },
      {
        id: "performance",
        label: "Performance",
        icon: Gauge,
        to: "performance",
        section: "execution",
        roles: ["owner", "mentor"],
      },
      {
        id: "reports",
        label: "Reports",
        icon: FileChartColumn,
        to: "reports",
        section: "execution",
        roles: ["owner", "mentor"],
        translationKey: "nav.reports",
      },
    ],
  },
];

export const BOTTOM_NAVIGATION_ITEMS: NavigationItem[] = [
  {
    id: "settings",
    label: "Settings",
    icon: Settings,
    to: "settings",
    section: "bottom",
    roles: ["owner", "mentor"],
    translationKey: "nav.settings",
  },
];

export const ADMIN_NAVIGATION_ITEMS: NavigationItem[] = [
  {
    id: "admin-dashboard",
    label: "Dashboard",
    icon: LayoutDashboard,
    to: "/admin",
    end: true,
    section: "admin",
    roles: ["admin"],
  },
  {
    id: "admin-users",
    label: "Users",
    icon: Users,
    to: "/admin/users",
    section: "admin",
    roles: ["admin"],
  },
  {
    id: "admin-mentors",
    label: "Mentors",
    icon: ShieldCheck,
    to: "/admin/mentors",
    section: "admin",
    roles: ["admin"],
  },
  {
    id: "admin-audit",
    label: "Audit Logs",
    icon: ShieldAlert,
    to: "/admin/audit-logs",
    section: "admin",
    roles: ["admin"],
  },
];

export function resolveBusinessTarget(businessId: string | undefined, to: string): string | null {
  if (businessId) {
    return `/app/b/${businessId}${to ? `/${to}` : ""}`;
  }
  return to === "settings" ? "/app/account" : null;
}

export function getActiveSectionFromPath(pathname: string): NavigationSection["id"] | null {
  const match = pathname.match(/^\/app\/b\/[^/]+(?:\/([^/]+))?/);
  if (!match) return null;
  const segment = match[1] ?? "";
  for (const section of NAVIGATION_SECTIONS) {
    if (section.items.some((item) => item.to === segment)) {
      return section.id;
    }
  }
  return null;
}

export interface BreadcrumbPair {
  group: string;
  page: string;
}

export function getBreadcrumbs(pathname: string): BreadcrumbPair {
  if (pathname.startsWith("/admin")) {
    const item = ADMIN_NAVIGATION_ITEMS.find((n) => (n.end ? pathname === n.to : pathname.startsWith(n.to)));
    return { group: "Admin", page: item?.label ?? "Dashboard" };
  }
  if (pathname === "/app" || pathname === "/app/") {
    return { group: "Workspace", page: "Businesses" };
  }
  if (pathname.startsWith("/app/new")) {
    return { group: "Workspace", page: "New Business" };
  }
  if (pathname.startsWith("/app/notifications")) {
    return { group: "Workspace", page: "Notifications" };
  }
  if (pathname.startsWith("/app/account")) {
    return { group: "Account", page: "Settings" };
  }

  const match = pathname.match(/^\/app\/b\/[^/]+(?:\/([^/]+))?/);
  if (match) {
    const segment = match[1] ?? "";
    if (segment === "onboarding") return { group: "Workspace", page: "Business Setup" };
    if (segment === "mentor-access") return { group: "Workspace", page: "Mentor Access" };

    const topItem = TOP_NAVIGATION_ITEMS.find((i) => i.to === segment);
    if (topItem) return { group: "Workspace", page: topItem.label };

    for (const section of NAVIGATION_SECTIONS) {
      const found = section.items.find((i) => i.to === segment);
      if (found) return { group: section.title, page: found.label };
    }

    const bottomItem = BOTTOM_NAVIGATION_ITEMS.find((i) => i.to === segment);
    if (bottomItem) return { group: "Workspace", page: bottomItem.label };
  }

  return { group: "Workspace", page: "Overview" };
}
