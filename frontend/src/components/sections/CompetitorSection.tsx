import { Users } from "lucide-react";

import { DemoBadge, SourceChip } from "@/components/common/Evidence";
import { Callout, EmptyState } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Table, TD, TH, THead, TR } from "@/components/ui/misc";
import type { Evidence } from "@/lib/types";

function Unknown() {
  return <span className="text-xs italic text-muted-foreground">Unknown</span>;
}

export function CompetitorSection({ data, evidence, module }: { data: any; evidence: Map<string, { item: Evidence; index: number }>; module?: { status: string; error?: any } }) {
  if (!data) return <EmptyState icon={Users} title="No competitor analysis in this report" description="Run an analysis with the competitors goal, or add competitors you know." />;
  const competitors = data.competitors ?? [];
  return (
    <div className="space-y-4">
      {module?.status === "failed" ? <Callout tone="warning" title="Competitor discovery unavailable">{module.error?.message}</Callout> : null}
      {competitors.length ? (
        <Table>
          <caption className="sr-only">Competitor comparison</caption>
          <THead>
            <tr>
              <TH>Competitor</TH>
              <TH>Products</TH>
              <TH>Pricing evidence</TH>
              <TH>Channels</TH>
              <TH>Positioning</TH>
              <TH>Sources</TH>
            </tr>
          </THead>
          <tbody>
            {competitors.map((c: any) => (
              <TR key={c.id ?? c.name}>
                <TD>
                  <p className="font-semibold text-navy">{c.name}</p>
                  <div className="mt-1 flex flex-wrap gap-1">
                    <Badge tone={c.origin === "user_added" ? "outline" : "info"}>{c.origin === "user_added" ? "Added by you" : "From sources"}</Badge>
                    {(c.evidence_ids ?? []).some((id: string) => evidence.get(id)?.item.is_demo) ? <DemoBadge /> : null}
                    {c.is_active === false ? <Badge tone="neutral">Removed from list</Badge> : null}
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">{c.location ?? "Location unknown"}</p>
                </TD>
                <TD>{c.products?.length ? c.products.map((p: any) => p.text).join(", ") : <Unknown />}</TD>
                <TD>{c.prices?.length ? c.prices.map((p: any, i: number) => <div key={i}>{p.item}: <span className="font-medium">{p.price_text}</span></div>) : <Unknown />}</TD>
                <TD>{c.channels?.length ? c.channels.map((ch: any) => ch.text.replace(/_/g, " ")).join(", ") : <Unknown />}</TD>
                <TD>{c.positioning?.text ?? <Unknown />}</TD>
                <TD>
                  <div className="flex flex-wrap gap-1">
                    {(c.evidence_ids ?? []).map((id: string) => {
                      const entry = evidence.get(id);
                      return entry ? <SourceChip key={id} evidence={entry.item} index={entry.index} /> : null;
                    })}
                    {!c.evidence_ids?.length ? <span className="text-xs text-muted-foreground">Your input</span> : null}
                  </div>
                </TD>
              </TR>
            ))}
          </tbody>
        </Table>
      ) : (
        <EmptyState icon={Users} title="No evidenced competitors" description="No sources named specific competitors. Add competitors you know below." />
      )}
      {data.potential_gaps?.length ? (
        <div className="rounded-xl border border-border bg-card p-4">
          <p className="text-sm font-semibold text-navy">Possible gaps (hypotheses to test)</p>
          <ul className="mt-2 list-inside list-disc text-sm">
            {data.potential_gaps.map((g: any, i: number) => (
              <li key={i}>
                {g.statement} {g.how_to_verify ? <span className="text-muted-foreground">— verify by: {g.how_to_verify}</span> : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {data.directory_leads?.length ? (
        <div className="rounded-xl border border-border bg-card p-4 text-sm">
          <p className="font-semibold text-navy">Directory pages found (leads, not competitor facts)</p>
          <ul className="mt-2 space-y-1">
            {data.directory_leads.map((lead: any) => (
              <li key={lead.url}>
                <a href={lead.url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">
                  {lead.title}
                </a>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {data.limitations?.length ? (
        <ul className="list-inside list-disc text-xs text-muted-foreground">
          {data.limitations.map((l: string, i: number) => (
            <li key={i}>{l}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
