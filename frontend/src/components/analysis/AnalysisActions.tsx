import { ArrowRight, CircleCheck, LoaderCircle, Lock } from "lucide-react";

import { Button } from "@/components/ui/button";

interface AnalysisActionsProps {
  isConfirmed: boolean;
  selectedCount: number;
  isPending: boolean;
  onRun: () => void;
}

export function AnalysisActions({
  isConfirmed,
  selectedCount,
  isPending,
  onRun,
}: AnalysisActionsProps) {
  const disabled = !isConfirmed || selectedCount === 0 || isPending;

  const statusMessage = !isConfirmed
    ? "Profile confirmation required"
    : selectedCount === 0
      ? "Select at least one analysis area"
      : "Ready to run analysis";

  return (
    <div className="flex flex-col gap-3 pt-1 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-center gap-2 text-[14px] text-[#667085]">
        {!isConfirmed ? (
          <Lock className="size-4 shrink-0 text-[#667085]" aria-hidden="true" />
        ) : selectedCount > 0 ? (
          <CircleCheck className="size-4 shrink-0 text-[#16A34A]" aria-hidden="true" />
        ) : null}
        <span>{statusMessage}</span>
      </div>

      <Button
        type="button"
        onClick={onRun}
        disabled={disabled}
        className="h-[46px] rounded-[10px] bg-[#155EEF] px-7 text-[14px] font-semibold text-white hover:bg-[#124BCC] disabled:bg-[#CBD5E1] disabled:text-white disabled:opacity-100"
      >
        {isPending ? (
          <>
            <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
            <span>Running analysis...</span>
          </>
        ) : (
          <>
            <span>Run analysis</span>
            <ArrowRight className="size-4" aria-hidden="true" />
          </>
        )}
      </Button>
    </div>
  );
}
