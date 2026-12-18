import { Ban, CircleAlert, CircleCheck, CircleDashed, CircleX, Clock, LoaderCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { STATUS_LABELS } from "@/lib/labels";
import type { ExecStatus } from "@/lib/types";

const CONFIG: Record<ExecStatus, { tone: "neutral" | "info" | "success" | "warning" | "danger"; Icon: typeof Clock; spin?: boolean }> = {
  not_started: { tone: "neutral", Icon: CircleDashed },
  queued: { tone: "neutral", Icon: Clock },
  running: { tone: "info", Icon: LoaderCircle, spin: true },
  completed: { tone: "success", Icon: CircleCheck },
  partial: { tone: "warning", Icon: CircleAlert },
  failed: { tone: "danger", Icon: CircleX },
  needs_input: { tone: "warning", Icon: Ban },
};

/** Status is conveyed by icon + text, never by colour alone (PRD §20.1). */
export function StatusBadge({ status, className }: { status: ExecStatus | string; className?: string }) {
  const key = (status in CONFIG ? status : "not_started") as ExecStatus;
  const { tone, Icon, spin } = CONFIG[key];
  const label = STATUS_LABELS[key] ?? status;
  return (
    <Badge tone={tone} className={className} data-status={key}>
      <Icon aria-hidden="true" className={spin ? "animate-spin" : undefined} />
      {label}
    </Badge>
  );
}

const REPORT: Record<string, ExecStatus> = { complete: "completed", partial: "partial", needs_input: "needs_input", failed: "failed" };

export function ReportStatusBadge({ status }: { status: string }) {
  return <StatusBadge status={REPORT[status] ?? "not_started"} />;
}
