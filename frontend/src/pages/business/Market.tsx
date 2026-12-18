import { Link } from "react-router";

import { EvidenceList } from "@/components/common/Evidence";
import { ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { MarketSection } from "@/components/sections/MarketSection";
import { evidenceIndex, useLatestReport } from "@/components/sections/useReport";
import { Button } from "@/components/ui/button";
import { dateTime } from "@/lib/format";
import { useBusinessContext } from "./BusinessLayout";

export default function Market() {
  const { business } = useBusinessContext();
  const report = useLatestReport(business.id);
  if (report.isLoading) return <LoadingBlock label="Loading market research" />;
  if (report.error) return <ErrorState error={report.error} onRetry={() => report.refetch()} />;
  const data = report.data;
  const evidence = evidenceIndex(data);
  const marketEvidence = (data?.sections?.evidence ?? []).filter((e: any) => JSON.stringify(data?.sections?.market ?? {}).includes(e.id));
  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Market Research Agent"
        title="Market & demand"
        description={data ? `From report v${data.version} (${dateTime(data.created_at, business.timezone)}). Facts carry sources; hypotheses are labelled.` : "No report yet."}
        actions={
          <Button asChild variant="outline">
            <Link to={`/app/b/${business.id}/analysis`}>Refresh research</Link>
          </Button>
        }
      />
      <MarketSection market={data?.sections?.market} evidence={evidence} module={data?.sections?.modules?.market_research} />
      {marketEvidence.length ? (
        <section aria-labelledby="sources">
          <h2 id="sources" className="mb-3 text-lg font-semibold">
            Sources
          </h2>
          <EvidenceList items={marketEvidence} />
        </section>
      ) : null}
    </div>
  );
}
