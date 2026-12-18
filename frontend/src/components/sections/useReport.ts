import { useQuery } from "@tanstack/react-query";

import { keys } from "@/hooks/queries";
import { api, ApiError } from "@/lib/api";
import type { Evidence, Report } from "@/lib/types";

export function useLatestReport(businessId: string) {
  return useQuery({
    queryKey: keys.latestReport(businessId),
    queryFn: async () => {
      try {
        return await api<Report>(`/businesses/${businessId}/reports/latest/`);
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }
    },
  });
}

export function evidenceIndex(report: Report | null | undefined): Map<string, { item: Evidence; index: number }> {
  const map = new Map<string, { item: Evidence; index: number }>();
  (report?.sections?.evidence ?? []).forEach((item: Evidence, i: number) => map.set(item.id, { item, index: i + 1 }));
  return map;
}
