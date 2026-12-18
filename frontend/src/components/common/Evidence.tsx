import { ExternalLink } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { date, hostname } from "@/lib/format";
import { SOURCE_TYPE_LABELS } from "@/lib/labels";
import type { Evidence } from "@/lib/types";

export function DemoBadge() {
  return (
    <Badge tone="accent" title="Simulated result from local demo mode — not real research">
      Demo data
    </Badge>
  );
}

/** A compact citation chip placed next to the claim it supports (PRD §7.1). */
export function SourceChip({ evidence, index }: { evidence: Evidence; index?: number }) {
  return (
    <a
      href={evidence.url}
      target="_blank"
      rel="noopener noreferrer"
      className="group inline-flex max-w-full items-center gap-1 rounded-md border border-border bg-card px-1.5 py-0.5 text-xs text-primary hover:border-primary/40 hover:bg-secondary"
      title={`${evidence.source_title} — accessed ${date(evidence.accessed_at)}`}
    >
      {index !== undefined ? <span className="font-semibold text-navy">[{index}]</span> : null}
      <span className="truncate">{evidence.publisher || hostname(evidence.url)}</span>
      <ExternalLink className="size-3 shrink-0 opacity-70" aria-hidden="true" />
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  );
}

export function EvidenceList({ items }: { items: Evidence[] }) {
  if (!items.length) return <p className="text-sm text-muted-foreground">No external sources were used.</p>;
  return (
    <ol className="space-y-3">
      {items.map((item, i) => (
        <li key={item.id} className="rounded-lg border border-border bg-card p-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-navy">[{i + 1}]</span>
            <a href={item.url} target="_blank" rel="noopener noreferrer" className="font-medium text-primary hover:underline">
              {item.source_title}
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
            {item.is_demo ? <DemoBadge /> : null}
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            {item.publisher || hostname(item.url)} · {SOURCE_TYPE_LABELS[item.source_type] ?? item.source_type} · accessed {date(item.accessed_at)}
            {item.published_at ? ` · published ${item.published_at}` : ""} · confidence {item.confidence} · {item.geographic_relevance}
          </p>
          {item.excerpt ? <p className="mt-2 text-sm text-foreground/85">“{item.excerpt}”</p> : null}
          {item.limitations ? <p className="mt-1 text-xs text-muted-foreground">{item.limitations}</p> : null}
        </li>
      ))}
    </ol>
  );
}
