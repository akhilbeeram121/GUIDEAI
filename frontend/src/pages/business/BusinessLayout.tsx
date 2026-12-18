import { Outlet, useOutletContext } from "react-router";

import { ErrorState, LoadingBlock } from "@/components/common/States";
import { useBusiness, useBusinessId } from "@/hooks/queries";
import { ApiError } from "@/lib/api";
import type { WorkspaceDetail } from "@/lib/types";
import NotFound from "@/pages/NotFound";

export interface BusinessContext {
  business: WorkspaceDetail;
  refetch: () => void;
}

export function useBusinessContext(): BusinessContext {
  return useOutletContext<BusinessContext>();
}

export default function BusinessLayout() {
  const id = useBusinessId();
  const { data, isLoading, error, refetch } = useBusiness(id);
  if (isLoading) return <LoadingBlock label="Loading business" />;
  if (error instanceof ApiError && error.status === 404) return <NotFound />;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;
  return <Outlet context={{ business: data, refetch } satisfies BusinessContext} />;
}
