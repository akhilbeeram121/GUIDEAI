import { useCallback, useState } from "react";

import { api, errorMessage } from "@/lib/api";

export interface TranslateTextResult {
  original_text: string;
  translated_text: string;
  source_language: string;
  target_language: string;
  provider: string;
  model: string;
  preserved_tokens_ok: boolean;
  missing_tokens: string[];
}

export interface TranslatedReportResult {
  report_id: string;
  source_version: number;
  language: string;
  title: string;
  sections: Record<string, unknown>;
  warnings: string[];
  assumptions: string[];
  provider: string;
  model: string;
  validation_status: "verified" | "partial" | "failed";
  untranslated_fields: string[];
  cached: boolean;
}

export function useTranslation() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const translateText = useCallback(
    async (text: string, sourceLanguage: string, targetLanguage: string): Promise<TranslateTextResult | null> => {
      setLoading(true);
      setError(null);
      try {
        return await api<TranslateTextResult>("/accessibility/translate/", {
          method: "POST",
          body: { text, source_language: sourceLanguage, target_language: targetLanguage },
        });
      } catch (err) {
        setError(errorMessage(err));
        return null;
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  const translateReport = useCallback(
    async (reportId: string, targetLanguage: string, force = false): Promise<TranslatedReportResult | null> => {
      setLoading(true);
      setError(null);
      try {
        return await api<TranslatedReportResult>(`/reports/${reportId}/translate/`, {
          method: "POST",
          body: { target_language: targetLanguage, source_language: "en-IN", force },
        });
      } catch (err) {
        setError(errorMessage(err));
        return null;
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  return { loading, error, translateText, translateReport, clearError: () => setError(null) };
}
