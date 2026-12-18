import { CalendarDays, ExternalLink, Landmark, TriangleAlert } from "lucide-react";

import { Callout, EmptyState } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { date } from "@/lib/format";
import { APPLICABILITY } from "@/lib/labels";

export function RequirementCard({ req }: { req: any }) {
  const meta = APPLICABILITY[req.status] ?? { label: req.status_label, tone: "neutral" as const };
  return (
    <Card className="p-4" data-requirement={req.key}>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="font-semibold text-navy">
            {req.name}
            {req.tier ? <span className="font-normal text-muted-foreground"> · likely {req.tier}</span> : null}
          </p>
          <p className="text-xs text-muted-foreground">{req.jurisdiction}</p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <Badge tone={meta.tone}>{meta.label}</Badge>
          {req.is_stale ? (
            <Badge tone="warning">
              <TriangleAlert aria-hidden="true" /> Review due
            </Badge>
          ) : null}
        </div>
      </div>
      <p className="mt-2 text-sm">{req.reason}</p>
      {req.explanation ? <p className="mt-2 rounded-lg bg-[#f6f4ef] p-2 text-sm">{req.explanation}</p> : null}
      {req.conditions?.length ? (
        <details className="mt-2 text-sm">
          <summary className="cursor-pointer font-medium text-navy">Conditions{req.documents?.length ? " and documents" : ""}</summary>
          <ul className="mt-1 list-inside list-disc space-y-1 text-muted-foreground">
            {req.conditions.map((c: string, i: number) => (
              <li key={i}>{c}</li>
            ))}
            {req.documents?.map((d: string, i: number) => (
              <li key={`d${i}`}>Documents: {d}</li>
            ))}
          </ul>
          {req.process ? <p className="mt-1 text-muted-foreground">How to apply: {req.process}</p> : null}
          {req.fees_time ? <p className="mt-1 text-muted-foreground">Fees/time (as stated in the source): {req.fees_time}</p> : null}
        </details>
      ) : null}
      {req.missing_facts?.length ? <p className="mt-2 text-xs text-[#8a4b00]">Would be clearer with: {req.missing_facts.join(", ")}</p> : null}
      <div className="mt-3 flex flex-col gap-1 border-t border-border pt-3 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
        <a href={req.official_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
          Official portal <ExternalLink className="size-3" aria-hidden="true" />
          <span className="sr-only">(opens in a new tab)</span>
        </a>
        <span className="inline-flex items-center gap-1">
          <CalendarDays className="size-3" aria-hidden="true" /> Source: {req.source_title} · verified {date(req.verified_at)}
        </span>
      </div>
      {req.next_action ? <p className="mt-2 text-sm font-medium">Next step: {req.next_action}</p> : null}
      {req.warnings?.length ? (
        <ul className="mt-2 list-inside list-disc text-xs text-muted-foreground">
          {req.warnings.map((w: string, i: number) => (
            <li key={i}>{w}</li>
          ))}
        </ul>
      ) : null}
    </Card>
  );
}

export function RequirementsSection({ data, module }: { data: any; module?: { status: string; missing_inputs?: any[] } }) {
  if (!data) return <EmptyState icon={Landmark} title="No requirements checklist yet" description="Run an analysis with the licences & requirements goal." />;
  return (
    <div className="space-y-4">
      <Callout tone="info" title="General guidance, not a legal determination">
        {data.disclaimer}
      </Callout>
      {module?.status === "needs_input" ? (
        <Callout tone="warning" title="Jurisdiction needed">
          {(module.missing_inputs ?? []).map((m: any) => m.question).join(" ")}
        </Callout>
      ) : null}
      {data.coverage?.notes?.length ? (
        <ul className="list-inside list-disc text-sm text-muted-foreground">
          {data.coverage.notes.map((n: string, i: number) => (
            <li key={i}>{n}</li>
          ))}
        </ul>
      ) : null}
      <div className="grid gap-3">
        {(data.requirements ?? []).map((req: any) => (
          <RequirementCard key={req.key} req={req} />
        ))}
      </div>
      {data.schemes?.length ? (
        <div>
          <h3 className="mb-2 text-base font-semibold">Government schemes (eligibility is never guaranteed)</h3>
          <div className="grid gap-3">
            {data.schemes.map((req: any) => (
              <RequirementCard key={req.key} req={req} />
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
