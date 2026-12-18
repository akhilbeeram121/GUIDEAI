import { CircleAlert, Inbox, RefreshCw, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/misc";
import { errorMessage } from "@/lib/api";
import { cn } from "@/lib/format";

export function EmptyState({ icon: Icon = Inbox, title, description, action, className }: { icon?: LucideIcon; title: string; description?: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-col items-center justify-center rounded-xl border border-dashed border-input bg-card/60 px-6 py-10 text-center", className)}>
      <div className="mb-3 grid size-11 place-items-center rounded-full bg-secondary text-navy">
        <Icon className="size-5" aria-hidden="true" />
      </div>
      <h3 className="text-base font-semibold">{title}</h3>
      {description ? <div className="mt-1 max-w-md text-sm text-muted-foreground">{description}</div> : null}
      {action ? <div className="mt-4 flex flex-wrap justify-center gap-2">{action}</div> : null}
    </div>
  );
}

export function ErrorState({ error, onRetry, title = "Something went wrong" }: { error: unknown; onRetry?: () => void; title?: string }) {
  return (
    <div role="alert" className="flex flex-col items-start gap-3 rounded-xl border border-[#f4c7c7] bg-[#fdf6f6] p-5">
      <div className="flex items-center gap-2 text-[#9b1c1c]">
        <CircleAlert className="size-5" aria-hidden="true" />
        <h3 className="text-base font-semibold text-[#9b1c1c]">{title}</h3>
      </div>
      <p className="text-sm text-foreground/80">{errorMessage(error)}</p>
      {onRetry ? (
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RefreshCw /> Try again
        </Button>
      ) : null}
    </div>
  );
}

export function LoadingBlock({ rows = 3, label = "Loading" }: { rows?: number; label?: string }) {
  return (
    <div role="status" aria-live="polite" className="space-y-3">
      <span className="sr-only">{label}…</span>
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className={cn("h-20 w-full", i === 0 && "h-28")} />
      ))}
    </div>
  );
}

export function PageHeader({ title, description, actions, eyebrow }: { title: string; description?: ReactNode; actions?: ReactNode; eyebrow?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow ? <div className="mb-1 text-xs font-semibold uppercase tracking-[0.14em] text-orange-text">{eyebrow}</div> : null}
        <h1 className="text-2xl font-semibold sm:text-[1.7rem]">{title}</h1>
        {description ? <div className="mt-1 max-w-3xl text-sm text-muted-foreground">{description}</div> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function Callout({ tone = "info", title, children, icon: Icon = CircleAlert }: { tone?: "info" | "warning" | "danger" | "demo"; title?: string; children: ReactNode; icon?: LucideIcon }) {
  const styles = {
    info: "border-[#cfe1fb] bg-[#f3f8ff] text-navy",
    warning: "border-[#f5d9b3] bg-[#fff8ee] text-[#7a4300]",
    danger: "border-[#f4c7c7] bg-[#fdf6f6] text-[#8b1a1a]",
    demo: "border-[#ffd29e] bg-[#fff3e2] text-[#6b3500]",
  }[tone];
  return (
    <div className={cn("flex gap-3 rounded-xl border p-4 text-sm", styles)} role={tone === "danger" ? "alert" : "note"}>
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0 space-y-1">
        {title ? <p className="font-semibold">{title}</p> : null}
        <div className="text-foreground/85">{children}</div>
      </div>
    </div>
  );
}
