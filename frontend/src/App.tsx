import { QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense, useState, type ReactNode } from "react";
import { createBrowserRouter, Navigate, Outlet, RouterProvider, useLocation } from "react-router";
import { Toaster } from "sonner";

import { LoadingBlock } from "@/components/common/States";
import { AppShell } from "@/components/layout/AppShell";
import { TooltipProvider } from "@/components/ui/misc";
import { AuthProvider, useAuth } from "@/hooks/useAuth";
import { VoiceModeProvider } from "@/hooks/useVoiceMode";
import { LocaleProvider } from "@/lib/i18n";
import { createQueryClient } from "@/lib/queryClient";
import { Landing } from "@/pages/Landing";
import { LoginPage, RegisterPage } from "@/pages/auth/AuthPages";

const AppHome = lazy(() => import("@/pages/app/AppHome"));
const NewBusiness = lazy(() => import("@/pages/app/NewBusiness"));
const NotificationsPage = lazy(() => import("@/pages/app/Notifications"));
const AccountPage = lazy(() => import("@/pages/app/Account"));
const BusinessLayout = lazy(() => import("@/pages/business/BusinessLayout"));
const Overview = lazy(() => import("@/pages/business/Overview"));
const Onboarding = lazy(() => import("@/pages/business/Onboarding"));
const Profile = lazy(() => import("@/pages/business/Profile"));
const Analysis = lazy(() => import("@/pages/business/Analysis"));
const RunDetail = lazy(() => import("@/pages/business/RunDetail"));
const Market = lazy(() => import("@/pages/business/Market"));
const Competitors = lazy(() => import("@/pages/business/Competitors"));
const Financials = lazy(() => import("@/pages/business/Financials"));
const Requirements = lazy(() => import("@/pages/business/Requirements"));
const Roadmap = lazy(() => import("@/pages/business/Roadmap"));
const Tasks = lazy(() => import("@/pages/business/Tasks"));
const Performance = lazy(() => import("@/pages/business/Performance"));
const Reports = lazy(() => import("@/pages/business/Reports"));
const ReportDetail = lazy(() => import("@/pages/business/ReportDetail"));
const Chat = lazy(() => import("@/pages/business/Chat"));
const Integrations = lazy(() => import("@/pages/business/Integrations"));
const BusinessSettings = lazy(() => import("@/pages/business/BusinessSettings"));
const AdminAudit = lazy(() => import("@/pages/AdminAudit"));
const AdminDashboard = lazy(() => import("@/pages/AdminDashboard"));
const AdminUsers = lazy(() => import("@/pages/AdminUsers"));
const AdminMentors = lazy(() => import("@/pages/AdminMentors"));
const AcceptMentorInvitation = lazy(() => import("@/pages/AcceptMentorInvitation"));
const MentorAccess = lazy(() => import("@/pages/MentorAccess"));
const MentorRecommendations = lazy(() => import("@/pages/MentorRecommendations"));
const NotFound = lazy(() => import("@/pages/NotFound"));

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) {
    return (
      <div className="mx-auto max-w-3xl p-10">
        <LoadingBlock label="Checking your session" />
      </div>
    );
  }
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`} replace />;
  return <>{children}</>;
}

function Page({ children }: { children: ReactNode }) {
  return <Suspense fallback={<LoadingBlock label="Loading page" />}>{children}</Suspense>;
}

function ProtectedShell() {
  return (
    <RequireAuth>
      <AppShell>
        <Page>
          <Outlet />
        </Page>
      </AppShell>
    </RequireAuth>
  );
}

function RequireAdmin() {
  const { user } = useAuth();
  if (!user?.roles?.includes("admin")) {
    return (
      <div className="mx-auto max-w-lg py-16 text-center">
        <h1 className="text-2xl font-bold text-navy">Access denied (403)</h1>
        <p className="mt-2 text-sm text-muted-foreground">Administrator privileges are required to view this page.</p>
      </div>
    );
  }
  return <Outlet />;
}

const router = createBrowserRouter([
  { path: "/", element: <Landing /> },
  { path: "/login", element: <LoginPage /> },
  { path: "/register", element: <RegisterPage /> },
  { path: "/mentor-invite/accept", element: <Page><AcceptMentorInvitation /></Page> },
  {
    path: "/admin",
    element: <ProtectedShell />,
    children: [
      {
        element: <RequireAdmin />,
        children: [
          { index: true, element: <AdminDashboard /> },
          { path: "users", element: <AdminUsers /> },
          { path: "mentors", element: <AdminMentors /> },
          { path: "audit-logs", element: <AdminAudit /> },
        ],
      },
    ],
  },
  {
    path: "/app",
    element: <ProtectedShell />,
    children: [
      { index: true, element: <AppHome /> },
      { path: "new", element: <NewBusiness /> },
      { path: "notifications", element: <NotificationsPage /> },
      { path: "account", element: <AccountPage /> },
      { path: "admin/audit", element: <AdminAudit /> },
      {
        path: "b/:businessId",
        element: <BusinessLayout />,
        children: [
          { index: true, element: <Overview /> },
          { path: "onboarding", element: <Onboarding /> },
          { path: "profile", element: <Profile /> },
          { path: "analysis", element: <Analysis /> },
          { path: "analysis/:runId", element: <RunDetail /> },
          { path: "market", element: <Market /> },
          { path: "competitors", element: <Competitors /> },
          { path: "financials", element: <Financials /> },
          { path: "requirements", element: <Requirements /> },
          { path: "roadmap", element: <Roadmap /> },
          { path: "tasks", element: <Tasks /> },
          { path: "performance", element: <Performance /> },
          { path: "reports", element: <Reports /> },
          { path: "reports/:reportId", element: <ReportDetail /> },
          { path: "chat", element: <Chat /> },
          { path: "chat/:conversationId", element: <Chat /> },
          { path: "integrations", element: <Integrations /> },
          { path: "settings", element: <BusinessSettings /> },
          { path: "mentor-access", element: <MentorAccess /> },
          { path: "mentor-recommendations", element: <MentorRecommendations /> },
        ],
      },
      { path: "*", element: <NotFound /> },
    ],
  },
  { path: "*", element: <Page><NotFound /></Page> },
]);

export function App() {
  const [queryClient] = useState(createQueryClient);
  return (
    <QueryClientProvider client={queryClient}>
      <LocaleProvider>
        <AuthProvider>
          <VoiceModeProvider>
            <TooltipProvider>
              <RouterProvider router={router} />
              <Toaster position="top-right" richColors closeButton toastOptions={{ className: "font-sans" }} />
            </TooltipProvider>
          </VoiceModeProvider>
        </AuthProvider>
      </LocaleProvider>
    </QueryClientProvider>
  );
}
