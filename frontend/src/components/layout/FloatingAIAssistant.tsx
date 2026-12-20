import { Sparkles } from "lucide-react";
import { useLocation, useNavigate } from "react-router";

import { Tooltip } from "@/components/ui/misc";
import { useBusinesses } from "@/hooks/queries";
import { useAuth } from "@/hooks/useAuth";

export function FloatingAIAssistant({ businessId }: { businessId?: string }) {
  const { user } = useAuth();
  const { data: businesses } = useBusinesses();
  const location = useLocation();
  const navigate = useNavigate();

  const isAdmin = Boolean(user?.roles?.includes("admin"));
  const activeBusinessId = businessId ?? businesses?.[0]?.id;
  const isChatPage = /\/chat(\/|$)/.test(location.pathname);

  if (isAdmin || isChatPage) {
    return null;
  }

  const target = activeBusinessId ? `/app/b/${activeBusinessId}/chat` : "/app/new";

  return (
    <div className="fixed right-6 bottom-6 z-40">
      <Tooltip content="Ask GuidAI">
        <button
          type="button"
          onClick={() => navigate(target)}
          aria-label="Ask GuidAI"
          className="grid size-[46px] cursor-pointer place-items-center rounded-full bg-[#155EEF] text-white shadow-md transition-all duration-150 hover:scale-105 hover:bg-[#124BCC] active:scale-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#155EEF] md:size-[52px]"
        >
          <Sparkles className="size-[23px] stroke-[1.8]" aria-hidden="true" />
        </button>
      </Tooltip>
    </div>
  );
}
