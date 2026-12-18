import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Download, FileText, GitCompareArrows, LoaderCircle } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import { ReportStatusBadge } from "@/components/common/StatusBadge";
import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { DemoBadge } from "@/components/common/Evidence";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { NativeSelect } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { keys } from "@/hooks/queries";
import { api, downloadFile, errorMessage } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { ReportSummary } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";

function ChangeList({ title, diff }: { title: string; diff: { added: any[]; removed: any[]; changed: any[] } }) {
  const total = diff.added.length + diff.removed.length + diff.changed.length;
  return (
    <div className="rounded-lg border border-border p-3 text-sm">
      <p className="mb-1 font-semibold text-navy">
        {title} <Badge tone="outline">{total}</Badge>
      </p>
      {total === 0 ? <p className="text-xs text-muted-foreground">No differences</p> : null}
      <ul className="space-y-1">
        {diff.changed.map((c, i) => (
          <li key={`c${i}`}>
            {c.key}: <span className="text-muted-foreground">{JSON.stringify(c.from?.value ?? c.from)}</span> → <span className="font-medium">{JSON.stringify(c.to?.value ?? c.to)}</span>
          </li>
        ))}
        {diff.added.map((c, i) => (
          <li key={`a${i}`} className="text-success">
            + {c.key}
          </li>
        ))}
        {diff.removed.map((c, i) => (
          <li key={`r${i}`} className="text-destructive">
            − {c.key}
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function Reports() {
  const { business } = useBusinessContext();
  const reports = useQuery({ queryKey: keys.reports(business.id), queryFn: () => api<ReportSummary[]>(`/businesses/${business.id}/reports/`) });
  const [base, setBase] = useState("");
  const [target, setTarget] = useState("");
  const [downloading, setDownloading] = useState<string | null>(null);
  const comparison = useQuery({ queryKey: ["compare", base, target], queryFn: () => api<any>(`/reports/compare/?base=${base}&target=${target}`), enabled: !!base && !!target && base !== target });
  const download = async (report: ReportSummary) => {
    setDownloading(report.id);
    try {
      await downloadFile(`/reports/${report.id}/pdf/`, `guidai-report-v${report.version}.pdf`);
      toast.success(`Report v${report.version} downloaded`);
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setDownloading(null);
    }
  };
  if (reports.isLoading) return <LoadingBlock label="Loading reports" />;
  if (reports.error) return <ErrorState error={reports.error} onRetry={() => reports.refetch()} />;
  const list = reports.data ?? [];
  return (
    <div className="space-y-6">
      <PageHeader eyebrow="History is never overwritten" title="Reports" description="Every analysis pass saves a new version. Open, compare or export any version as PDF." />
      {!list.length ? (
        <EmptyState icon={FileText} title="No reports yet" description="Run an analysis to save your first report." action={<Button asChild><Link to={`/app/b/${business.id}/analysis`}>Run analysis</Link></Button>} />
      ) : (
        <ul className="grid gap-3">
          {list.map((report) => (
            <li key={report.id}>
              <Card className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between" data-report-version={report.version}>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-semibold text-navy">Version {report.version}</p>
                    <ReportStatusBadge status={report.status} />
                    {report.is_demo ? <DemoBadge /> : null}
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {dateTime(report.created_at, business.timezone)} · profile v{report.profile_revision}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" onClick={() => download(report)} disabled={downloading === report.id} aria-label={`Download PDF of version ${report.version}`}>
                    {downloading === report.id ? <LoaderCircle className="animate-spin" /> : <Download />} PDF
                  </Button>
                  <Button asChild size="sm">
                    <Link to={`/app/b/${business.id}/reports/${report.id}`}>
                      Open <ArrowRight />
                    </Link>
                  </Button>
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
      {list.length > 1 ? (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <GitCompareArrows className="size-5" aria-hidden="true" /> Compare versions
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="grid gap-1.5">
                <Label htmlFor="compare-base">From</Label>
                <NativeSelect id="compare-base" value={base} onChange={(e) => setBase(e.target.value)}>
                  <option value="">Choose a version</option>
                  {list.map((r) => (
                    <option key={r.id} value={r.id}>
                      Version {r.version}
                    </option>
                  ))}
                </NativeSelect>
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor="compare-target">To</Label>
                <NativeSelect id="compare-target" value={target} onChange={(e) => setTarget(e.target.value)}>
                  <option value="">Choose a version</option>
                  {list.map((r) => (
                    <option key={r.id} value={r.id}>
                      Version {r.version}
                    </option>
                  ))}
                </NativeSelect>
              </div>
            </div>
            {comparison.isFetching ? <LoadingBlock rows={1} /> : comparison.error ? <ErrorState error={comparison.error} /> : comparison.data ? (
              <div className="grid gap-3 md:grid-cols-2" aria-live="polite">
                <div className="rounded-lg border border-border p-3 text-sm md:col-span-2">
                  <p className="font-semibold text-navy">Profile changes</p>
                  {comparison.data.profile_changes.length ? (
                    <ul className="mt-1 space-y-1">
                      {comparison.data.profile_changes.map((c: any) => (
                        <li key={c.field}>
                          <span className="font-medium">{c.field}</span>: <span className="text-muted-foreground">{JSON.stringify(c.from)}</span> → {JSON.stringify(c.to)}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-xs text-muted-foreground">Same profile</p>
                  )}
                </div>
                <ChangeList title="Module statuses" diff={comparison.data.module_status} />
                <ChangeList title="Financial metrics" diff={comparison.data.financial_metrics} />
                <ChangeList title="Requirements" diff={comparison.data.requirements} />
                <ChangeList title="Roadmap tasks" diff={comparison.data.roadmap_tasks} />
                <p className="text-xs text-muted-foreground md:col-span-2">
                  Evidence sources: {comparison.data.evidence_count.from} → {comparison.data.evidence_count.to} · new warnings: {comparison.data.warnings.added.length}
                </p>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">Choose two different versions.</p>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
