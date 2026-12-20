import { useCallback, useState } from "react";

import { apiRequest, errorMessage } from "@/lib/api";

export interface TranscriptionResponse {
  id: string;
  transcript: string;
  original_transcript: string;
  english_translation: string;
  language: string;
  language_locale: string;
  provider: string;
  model: string;
  duration_seconds: number | null;
  warnings: string[];
}

export function useSpeechRecognition() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const transcribeBlob = useCallback(
    async (
      blob: Blob,
      options: { language?: string; businessId?: string; translateToEnglish?: boolean; prompt?: string } = {},
    ): Promise<TranscriptionResponse | null> => {
      setLoading(true);
      setError(null);
      try {
        const ext = blob.type.includes("wav") ? "wav" : blob.type.includes("ogg") ? "ogg" : blob.type.includes("mp4") ? "m4a" : "webm";
        const form = new FormData();
        form.append("audio", blob, `recording.${ext}`);
        form.append("language", options.language ?? "auto");
        if (options.businessId) form.append("business_id", options.businessId);
        if (options.prompt) form.append("prompt", options.prompt);
        if (options.translateToEnglish) form.append("translate_to_english", "true");

        const result = await apiRequest<Omit<TranscriptionResponse, "warnings">>("/accessibility/transcribe/", {
          method: "POST",
          form,
        });
        return { ...result.data, warnings: result.warnings };
      } catch (err) {
        setError(errorMessage(err));
        return null;
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  const browserSpeechAvailable =
    typeof window !== "undefined" &&
    ("SpeechRecognition" in window || "webkitSpeechRecognition" in window);

  const clearError = useCallback(() => setError(null), []);

  return { loading, error, transcribeBlob, browserSpeechAvailable, clearError };
}
