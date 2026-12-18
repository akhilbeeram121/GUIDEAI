import { Compass } from "lucide-react";

import { DemoBadge, SourceChip } from "@/components/common/Evidence";
import { Callout, EmptyState } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { CATEGORY_LABELS, FINDING_LABELS } from "@/lib/labels";
import type { Evidence } from "@/lib/types";

const LABEL_TONE: Record<string, "success" | "warning" | "info" | "neutral"> = { fact: "success", estimate: "info", hypothesis: "warning", user_provided: "neutral" };

export function MarketSection({ market, evidence, module }: { market: any; evidence: Map<string, { item: Evidence; index: number }>; module?: { status: string; error?: any } }) {
  if (!market) return <EmptyState icon={Compass} title="No market research in this report" description="Run an analysis with the market research goal." />;
  const findings = market.findings ?? [];
  const groups: Record<string, any[]> = {};
  for (const f of findings) (groups[f.category] ??= []).push(f);
  const order = ["demand_signal", "trend", "customer_need", "opportunity", "barrier", "risk", "industry_context"];
  return (
    <div className="space-y-4">
      {module?.status === "failed" ? (
        <Callout tone="warning" title="Market research unavailable">
          {module.error?.message ?? "The module failed."} No findings were generated — GuidAI does not substitute invented research.
        </Callout>
      ) : null}
      {market.synthesis === "source_excerpts" ? (
        <Callout tone="info" title="Source excerpts">
          AI synthesis is not configured, so each finding below is a direct excerpt from a cited source rather than an interpreted summary.
        </Callout>
      ) : null}
      {findings.length ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {order
            .filter((cat) => groups[cat]?.length)
            .map((cat) => (
              <Card key={cat}>
                <CardHeader>
                  <CardTitle>{CATEGORY_LABELS[cat] ?? cat}</CardTitle>
                </CardHeader>
                <CardContent>
                  <ul className="space-y-3">
                    {groups[cat].map((finding: any) => (
                      <li key={finding.id} className="rounded-lg border border-border p-3 text-sm">
                        <div className="mb-1 flex flex-wrap items-center gap-2">
                          <Badge tone={LABEL_TONE[finding.label] ?? "neutral"}>{FINDING_LABELS[finding.label] ?? finding.label}</Badge>
                          {(finding.evidence_ids ?? []).some((id: string) => evidence.get(id)?.item.is_demo) ? <DemoBadge /> : null}
                          <span className="text-xs text-muted-foreground">confidence {finding.confidence}</span>
                        </div>
                        <p>{finding.statement}</p>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {(finding.evidence_ids ?? []).map((id: string) => {
                            const entry = evidence.get(id);
                            return entry ? <SourceChip key={id} evidence={entry.item} index={entry.index} /> : null;
                          })}
                          {!finding.evidence_ids?.length ? <span className="text-xs text-muted-foreground">No source — treat as a hypothesis to test.</span> : null}
                        </div>
                      </li>
                    ))}
                  </ul>
                </CardContent>
              </Card>
            ))}
        </div>
      ) : null}
      {market.segments?.length ? (
        <Card>
          <CardHeader>
            <CardTitle>Customer segments</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {market.segments.map((s: any) => (
              <Badge key={s.name} tone={s.label === "user_provided" ? "outline" : "info"}>
                {s.name} · {s.label === "user_provided" ? "from your profile" : FINDING_LABELS[s.label] ?? s.label}
              </Badge>
            ))}
          </CardContent>
        </Card>
      ) : null}
      {market.gaps?.length ? (
        <Card>
          <CardHeader>
            <CardTitle>Limitations and data gaps</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="list-inside list-disc space-y-1 text-sm text-muted-foreground">
              {market.gaps.map((gap: string, i: number) => (
                <li key={i}>{gap}</li>
              ))}
            </ul>
            {market.coverage ? (
              <p className="mt-3 text-xs text-muted-foreground">
                Coverage: {market.coverage.queries_run} search(es), {market.coverage.sources} source(s), {market.coverage.local_sources} local.
              </p>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
