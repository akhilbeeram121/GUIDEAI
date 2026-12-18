import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Download, LoaderCircle } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { toast } from "sonner";

import { EvidenceList, DemoBadge } from "@/components/common/Evidence";
import { ReportStatusBadge, StatusBadge } from "@/components/common/StatusBadge";
import { Callout, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { CompetitorSection } from "@/components/sections/CompetitorSection";
import { FinanceSection } from "@/components/sections/FinanceSection";
import { MarketSection } from "@/components/sections/MarketSection";
import { RequirementsSection } from "@/components/sections/RequirementsSection";
import { RoadmapTimeline } from "@/components/sections/RoadmapSection";
import { evidenceIndex } from "@/components/sections/useReport";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/misc";
import { keys } from "@/hooks/queries";
import { api, downloadFile, errorMessage } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { Report } from "@/lib/types";
import NotFound from "@/pages/NotFound";
import { ApiError } from "@/lib/api";
import { useBusinessContext } from "./BusinessLayout";

export default function ReportDetail() {
  const { business } = useBusinessContext();
  const { reportId } = useParams();
  const [downloading, setDownloading] = useState(false);
  const report = useQuery({ queryKey: keys.report(reportId!), queryFn: () => api<Report>(`/reports/${reportId}/`) });
  if (report.isLoading) return <LoadingBlock label="Loading report" />;
  if (report.error instanceof ApiError && report.error.status === 404) return <NotFound />;
  if (report.error || !report.data) return <ErrorState error={report.error} onRetry={() => report.refetch()} />;
  const data = report.data;
  const s = data.sections ?? {};
  const evidence = evidenceIndex(data);
  return (
    <div className="space-y-6">
      <Button asChild variant="ghost" size="sm">
        <Link to={`/app/b/${business.id}/reports`}>
          <ArrowLeft /> All reports
        </Link>
      </Button>
      <PageHeader
        eyebrow={`Report · profile v${data.profile_revision}`}
        title={data.title}
        description={`Saved ${dateTime(data.created_at, business.timezone)}. This snapshot never changes; later analysis creates new versions.`}
        actions={
          <>
            <ReportStatusBadge status={data.status} />
            {data.is_demo ? <DemoBadge /> : null}
            <Button
              variant="outline"
              disabled={downloading}
              onClick={async () => {
                setDownloading(true);
                try {
                  await downloadFile(`/reports/${data.id}/pdf/`, `guidai-report-v${data.version}.pdf`);
                } catch (e) {
                  toast.error(errorMessage(e));
                } finally {
                  setDownloading(false);
                }
              }}
            >
              {downloading ? <LoaderCircle className="animate-spin" /> : <Download />} Export PDF
            </Button>
          </>
        }
      />
      {data.stale ? <Callout tone="warning" title="Profile changed after this report">The results may be out of date. Run a new analysis to create an updated version; this one is kept for reference.</Callout> : null}
      <Card className="p-4">
        <p className="mb-2 text-sm font-semibold text-navy">Module status</p>
        <ul className="flex flex-wrap gap-3 text-sm">
          {Object.entries(s.modules ?? {}).map(([key, m]: [string, any]) => (
            <li key={key} className="flex items-center gap-2">
              {m.label} <StatusBadge status={m.status} />
            </li>
          ))}
        </ul>
      </Card>
      {data.warnings.length ? (
        <Callout tone="warning" title="Warnings and limitations">
          <ul className="list-inside list-disc space-y-0.5">
            {data.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </Callout>
      ) : null}
      <Tabs defaultValue="market">
        <TabsList>
          <TabsTrigger value="market">Market</TabsTrigger>
          <TabsTrigger value="competitors">Competitors</TabsTrigger>
          <TabsTrigger value="financials">Financials</TabsTrigger>
          <TabsTrigger value="requirements">Requirements</TabsTrigger>
          <TabsTrigger value="roadmap">Roadmap</TabsTrigger>
          <TabsTrigger value="evidence">Evidence ({s.evidence?.length ?? 0})</TabsTrigger>
        </TabsList>
        <TabsContent value="market">
          <MarketSection market={s.market} evidence={evidence} module={s.modules?.market_research} />
        </TabsContent>
        <TabsContent value="competitors">
          <CompetitorSection data={s.competitors} evidence={evidence} module={s.modules?.competitor_intelligence} />
        </TabsContent>
        <TabsContent value="financials">
          <FinanceSection data={s.financials} module={s.modules?.financial_feasibility} />
        </TabsContent>
        <TabsContent value="requirements">
          <RequirementsSection data={s.requirements} module={s.modules?.business_requirements} />
        </TabsContent>
        <TabsContent value="roadmap">
          <RoadmapTimeline plan={s.roadmap} />
        </TabsContent>
        <TabsContent value="evidence">
          <EvidenceList items={s.evidence ?? []} />
        </TabsContent>
      </Tabs>
      {data.assumptions.length ? (
        <Card className="p-4 text-sm">
          <p className="mb-1 font-semibold text-navy">Assumptions</p>
          <ul className="list-inside list-disc text-muted-foreground">
            {data.assumptions.map((a, i) => (
              <li key={i}>{a}</li>
            ))}
          </ul>
        </Card>
      ) : null}
    </div>
  );
}
