import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router";

import { api } from "@/lib/api";
import type { NotificationItem, ProfileSchema, SystemStatus, Workspace, WorkspaceDetail } from "@/lib/types";

export const keys = {
  businesses: ["businesses"] as const,
  business: (id: string) => ["business", id] as const,
  overview: (id: string) => ["business", id, "overview"] as const,
  onboarding: (id: string) => ["business", id, "onboarding"] as const,
  runs: (id: string) => ["business", id, "runs"] as const,
  run: (id: string) => ["run", id] as const,
  reports: (id: string) => ["business", id, "reports"] as const,
  report: (id: string) => ["report", id] as const,
  latestReport: (id: string) => ["business", id, "reports", "latest"] as const,
  viabilityLatest: (id: string) => ["business", id, "viability", "latest"] as const,
  viabilityHistory: (id: string) => ["business", id, "viability", "history"] as const,
  analysisViability: (runId: string) => ["run", runId, "viability"] as const,
  tasks: (id: string) => ["business", id, "tasks"] as const,
  roadmap: (id: string) => ["business", id, "roadmap"] as const,
  assumptions: (id: string) => ["business", id, "assumptions"] as const,
  records: (id: string) => ["business", id, "records"] as const,
  cashFlow: (id: string) => ["business", id, "cash-flow"] as const,
  performance: (id: string) => ["business", id, "performance"] as const,
  growthTracker: (id: string) => ["business", id, "growth-tracker"] as const,
  competitors: (id: string) => ["business", id, "competitors"] as const,
  requirements: (id: string) => ["business", id, "requirements"] as const,
  compliance: (id: string, businessType?: string) => ["business", id, "compliance", businessType ?? "auto"] as const,
  conversations: (id: string) => ["business", id, "conversations"] as const,
  conversation: (id: string) => ["conversation", id] as const,
  versions: (id: string) => ["business", id, "versions"] as const,
  notifications: ["notifications"] as const,
  status: ["system-status"] as const,
  schema: ["profile-schema"] as const,
};

export function useBusinessId(): string {
  const { businessId } = useParams();
  if (!businessId) throw new Error("businessId route parameter missing");
  return businessId;
}

export function useBusinesses() {
  return useQuery({ queryKey: keys.businesses, queryFn: () => api<Workspace[]>("/businesses/") });
}

export function useBusiness(id: string) {
  return useQuery({
    queryKey: keys.business(id),
    queryFn: () => api<WorkspaceDetail>(`/businesses/${id}/`),
    staleTime: 5 * 60_000,
  });
}

export function useProfileSchema() {
  return useQuery({ queryKey: keys.schema, queryFn: () => api<ProfileSchema>("/profile-schema/"), staleTime: Infinity });
}

export function useSystemStatus() {
  return useQuery({ queryKey: keys.status, queryFn: () => api<SystemStatus>("/system/status/"), staleTime: 30_000 });
}

export function useNotifications() {
  return useQuery({
    queryKey: keys.notifications,
    queryFn: () => api<{ unread: number; results: NotificationItem[] }>("/notifications/"),
    refetchInterval: 60_000,
  });
}
