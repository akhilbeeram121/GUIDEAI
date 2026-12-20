import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Download, Languages, LoaderCircle, Volume2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation as useI18n } from "react-i18next";
import { Link, useParams } from "react-router";
import { toast } from "sonner";

import { AudioPlayer } from "@/components/accessibility/AudioPlayer";
import { ReportSummaryCard } from "@/components/accessibility/ReportSummaryCard";
import { EvidenceList, DemoBadge } from "@/components/common/Evidence";
import { useSpeechGeneration } from "@/hooks/useSpeechGeneration";
import { useTranslation, type TranslatedReportResult } from "@/hooks/useTranslation";
import { useVoiceMode } from "@/hooks/useVoiceMode";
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

const NARRATION_SECTIONS = ["summary", "market", "competitors", "financials", "requirements", "risks", "roadmap"] as const;

export default function ReportDetail() {
  const { business } = useBusinessContext();
  const { reportId } = useParams();
  const { t } = useI18n();
  const { locale, selectedVoice, voiceMode } = useVoiceMode();
  const speech = useSpeechGeneration();
  const translator = useTranslation();
  const [downloading, setDownloading] = useState(false);
  const [translated, setTranslated] = useState<TranslatedReportResult | null>(null);
  const [showOriginal, setShowOriginal] = useState(false);
  const [activeSectionIndex, setActiveSectionIndex] = useState(0);
  const report = useQuery({ queryKey: keys.report(reportId!), queryFn: () => api<Report>(`/reports/${reportId}/`) });

  // Cancel playback & auto-translate whenever the selected language changes.
  useEffect(() => {
    speech.stop();
    setShowOriginal(false);
    if (locale.toLowerCase().startsWith("en")) {
      setTranslated(null);
      translator.clearError();
      return;
    }
    if (!reportId || !report.data) return;
    let cancelled = false;
    void translator.translateReport(reportId, locale).then((res) => {
      if (!cancelled && res) setTranslated(res);
    });
    return () => {
      cancelled = true;
    };
  }, [locale, reportId, report.data?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (report.isLoading) return <LoadingBlock label="Loading report" />;
  if (report.error instanceof ApiError && report.error.status === 404) return <NotFound />;
  if (report.error || !report.data) return <ErrorState error={report.error} onRetry={() => report.refetch()} />;
  const data = report.data;
  const activeTranslated = !showOriginal && translated && translated.language === locale ? translated : null;
  const displayTitle = activeTranslated?.title ?? data.title;
  const s: any = activeTranslated?.sections ?? data.sections ?? {};
  const evidence = evidenceIndex(data);
  const listenSection = (index: number) => {
    const bounded = Math.max(0, Math.min(NARRATION_SECTIONS.length - 1, index));
    setActiveSectionIndex(bounded);
    const key = NARRATION_SECTIONS[bounded];
    void speech.narrateReport(data.id, {
      section: key,
      language: locale,
      voice: selectedVoice,
      label: t(`report.sections.${key}`),
    });
  };
  return (
    <div className="space-y-6">
      <Button asChild variant="ghost" size="sm">
        <Link to={`/app/b/${business.id}/reports`}>
          <ArrowLeft /> All reports
        </Link>
      </Button>
      <PageHeader
        eyebrow={`Report · profile v${data.profile_revision}`}
        title={displayTitle}
        description={`Saved ${dateTime(data.created_at, business.timezone)}. This snapshot never changes; later analysis creates new versions.`}
        actions={
          <>
            <ReportStatusBadge status={data.status} />
            {data.is_demo ? <DemoBadge /> : null}
            <Button
              variant="outline"
              onClick={() => listenSection(0)}
              className="gap-1.5"
            >
              <Volume2 className="size-4" /> {t("report.listenToSummary")}
            </Button>
            {!locale.startsWith("en") ? (
              activeTranslated ? (
                <Button variant="outline" onClick={() => setShowOriginal(true)} className="gap-1.5">
                  <Languages className="size-4" /> {t("report.showOriginal")}
                </Button>
              ) : (
                <Button
                  variant="outline"
                  disabled={translator.loading}
                  onClick={async () => {
                    setShowOriginal(false);
                    const res = await translator.translateReport(data.id, locale);
                    if (res) setTranslated(res);
                    else if (translator.error) toast.error(translator.error);
                  }}
                  className="gap-1.5"
                >
                  {translator.loading ? <LoaderCircle className="size-4 animate-spin" /> : <Languages className="size-4" />}
                  {translator.loading ? t("report.translatingReport") : t("report.translateReport")}
                </Button>
              )
            ) : null}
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
      {translated ? (
        <Callout tone="info" title={t("report.translateReport")}>
          {t("report.translationNote")}
        </Callout>
      ) : null}
      {translator.error ? <Callout tone="warning" title="Translation unavailable">{translator.error}</Callout> : null}
      <Card className="space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="mr-1 text-sm font-semibold text-navy">{t("report.listenToReport")}:</span>
          {NARRATION_SECTIONS.map((key, idx) => (
            <Button
              key={key}
              type="button"
              size={voiceMode ? "default" : "sm"}
              variant={activeSectionIndex === idx && speech.state === "playing" ? "default" : "outline"}
              onClick={() => listenSection(idx)}
              className="gap-1"
            >
              <Volume2 className="size-3.5" aria-hidden="true" />
              {t(`report.sections.${key}`)}
            </Button>
          ))}
        </div>
        <AudioPlayer
          state={speech.state}
          label={speech.currentLabel}
          error={speech.error}
          speed={speech.speed}
          onPause={speech.pause}
          onResume={speech.resume}
          onStop={speech.stop}
          onReplay={speech.replay}
          onSpeedChange={speech.setSpeed}
          onPrevSection={() => listenSection(activeSectionIndex - 1)}
          onNextSection={() => listenSection(activeSectionIndex + 1)}
          large={voiceMode}
        />
      </Card>
      {data.stale ? <Callout tone="warning" title="Profile changed after this report">The results may be out of date. Run a new analysis to create an updated version; this one is kept for reference.</Callout> : null}
      <ReportSummaryCard reportId={data.id} businessId={business.id} />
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
