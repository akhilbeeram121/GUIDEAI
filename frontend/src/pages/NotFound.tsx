import { Link } from "react-router";

import { EmptyState } from "@/components/common/States";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-xl py-16">
      <EmptyState
        title="Page not found"
        description="This page does not exist, or it belongs to a business you cannot access."
        action={
          <Button asChild>
            <Link to="/app">Go to your workspace</Link>
          </Button>
        }
      />
    </div>
  );
}
