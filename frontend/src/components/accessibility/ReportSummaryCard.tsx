import { Headphones, Loader2, RefreshCw, Sparkles, Volume2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { AudioPlayer } from "@/components/accessibility/AudioPlayer";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useSpeechGeneration } from "@/hooks/useSpeechGeneration";
import { useVoiceMode } from "@/hooks/useVoiceMode";
import { api, errorMessage } from "@/lib/api";

export interface ReportSummaryPayload {
  id: string;
  report_id: string;
  source_version: number;
  language: string;
  summary_text: string;
  original_summary: string;
  word_count: number;
  report_char_count: number;
  summary_char_count: number;
  reduction_percent: number;
  validation_status: "verified" | "rejected";
  llm_provider: string;
  llm_model: string;
  translation_provider: string;
  translation_model: string;
  translation_error: string | null;
  preserved_tokens_ok: boolean;
  missing_tokens: string[];
  summary_cached: boolean;
  translation_cached: boolean;
  generation_ms: number;
  translation_ms: number;
}

export function ReportSummaryCard({ reportId, businessId }: { reportId: string; businessId: string }) {
  const { t } = useTranslation();
  const { locale, selectedVoice, voiceMode } = useVoiceMode();
  const speech = useSpeechGeneration();

  const [summary, setSummary] = useState<ReportSummaryPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showOriginal, setShowOriginal] = useState(false);
  const requestIdRef = useRef(0);

  // Stop playback and reset error when report or language changes.
  useEffect(() => {
    requestIdRef.current += 1;
    speech.stop();
    setShowOriginal(false);
    setError(null);
    // If a summary is already open and the user switches language, refresh only its translation.
    if (summary && summary.report_id === reportId && summary.language !== locale) {
      const myReq = requestIdRef.current;
      setLoading(true);
      void api<ReportSummaryPayload>(`/reports/${reportId}/summary/`, {
        method: "POST",
        body: { language: locale, force: false },
      })
        .then((data) => {
          if (requestIdRef.current === myReq) setSummary(data);
        })
        .catch((err) => {
          if (requestIdRef.current === myReq) setError(errorMessage(err));
        })
        .finally(() => {
          if (requestIdRef.current === myReq) setLoading(false);
        });
    }
  }, [locale, reportId]); // eslint-disable-line react-hooks/exhaustive-deps

  const speakSummary = useCallback(
    async (data: ReportSummaryPayload) => {
      if (data.translation_error || !data.preserved_tokens_ok) {
        // Never silently speak English when regional translation failed.
        return;
      }
      await speech.speakText(data.summary_text, {
        language: data.language,
        voice: selectedVoice,
        businessId,
        sectionKey: `ai_summary_v${data.source_version}`,
        label: t("summary.title"),
      });
    },
    [businessId, selectedVoice, speech, t],
  );

  const handleGenerate = useCallback(
    async (force = false) => {
      speech.stop();
      const myReq = ++requestIdRef.current;
      setLoading(true);
      setError(null);
      setShowOriginal(false);
      try {
        const data = await api<ReportSummaryPayload>(`/reports/${reportId}/summary/`, {
          method: "POST",
          body: { language: locale, force },
        });
        if (requestIdRef.current !== myReq) return;
        // Render text immediately before TTS starts!
        setSummary(data);
        setLoading(false);
        void speakSummary(data);
      } catch (err) {
        if (requestIdRef.current !== myReq) return;
        setError(errorMessage(err));
        setLoading(false);
      }
    },
    [locale, reportId, speakSummary, speech],
  );

  return (
    <Card className="space-y-4 border-primary/25 bg-[#f7faff] p-4 sm:p-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <p className="flex items-center gap-2 text-base font-semibold text-navy">
            <Sparkles className="size-4 text-primary" aria-hidden="true" />
            {t("summary.title")}
          </p>
          <p className="text-xs text-muted-foreground">{t("summary.subtitle")}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size={voiceMode ? "lg" : "default"}
            onClick={() => void handleGenerate(false)}
            disabled={loading}
            className="gap-2"
          >
            {loading ? (
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            ) : (
              <>
                <Sparkles className="size-4" aria-hidden="true" />
                <Headphones className="size-4" aria-hidden="true" />
              </>
            )}
            <span>{loading ? t("summary.analyzing") : t("summary.generateAndListen")}</span>
          </Button>
          {summary ? (
            <Button
              type="button"
              variant="outline"
              size={voiceMode ? "default" : "sm"}
              onClick={() => void handleGenerate(true)}
              disabled={loading}
              className="gap-1.5"
            >
              <RefreshCw className="size-3.5" aria-hidden="true" />
              {t("summary.regenerate")}
            </Button>
          ) : null}
        </div>
      </div>

      {loading ? (
        <div className="flex items-center gap-2 text-sm text-primary" role="status">
          <Loader2 className="size-4 animate-spin" aria-hidden="true" />
          <span>{t("summary.analyzing")}</span>
        </div>
      ) : null}

      {error ? (
        <div className="rounded-lg border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive" role="alert">
          {error}
        </div>
      ) : null}

      {summary ? (
        <div className="space-y-3 rounded-xl border border-border bg-card p-4">
          <div className="flex flex-wrap items-center gap-2 text-[0.72rem] text-muted-foreground">
            <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-800">
              {t("summary.verifiedBadge")}
            </span>
            <span>{summary.word_count} words</span>
            {summary.reduction_percent > 0 ? (
              <span>· {summary.reduction_percent}% shorter than full report</span>
            ) : null}
            {summary.summary_cached ? <span>· cached</span> : null}
          </div>

          {summary.translation_error ? (
            <div className="space-y-1.5 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900" role="alert">
              <p>{summary.translation_error}</p>
              <button
                type="button"
                className="font-medium underline"
                onClick={() => setShowOriginal((prev) => !prev)}
              >
                {showOriginal ? t("common.close") : t("report.showOriginal")}
              </button>
            </div>
          ) : null}

          <p className="whitespace-pre-wrap text-sm leading-relaxed text-foreground">
            {showOriginal ? summary.original_summary : summary.summary_text}
          </p>

          <div className="flex flex-wrap items-center gap-2 pt-1">
            <Button
              type="button"
              variant="outline"
              size={voiceMode ? "default" : "sm"}
              onClick={() => void speakSummary(summary)}
              disabled={speech.state === "loading" || Boolean(summary.translation_error)}
              className="gap-1.5"
            >
              <Volume2 className="size-4" aria-hidden="true" />
              {speech.error ? t("summary.retryAudio") : t("voice.listen")}
            </Button>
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
            large={voiceMode}
          />
        </div>
      ) : null}
    </Card>
  );
}
