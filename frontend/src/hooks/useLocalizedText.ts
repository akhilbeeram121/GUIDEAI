import { useCallback, useEffect, useState } from "react";

import { useVoiceMode } from "@/hooks/useVoiceMode";
import { api, errorMessage } from "@/lib/api";

interface TranslateApiResponse {
  original_text: string;
  translated_text: string;
  source_language: string;
  target_language: string;
  provider: string;
  model: string;
  preserved_tokens_ok: boolean;
  missing_tokens: string[];
}

const translationCache = new Map<string, string>();
const inFlight = new Map<string, Promise<string>>();

function cacheKey(text: string, targetLocale: string): string {
  return `${targetLocale}::${text}`;
}

export function clearTranslationCache(): void {
  translationCache.clear();
  inFlight.clear();
}

const TELUGU_SCRIPT_RE = /[\u0C00-\u0C7F]/;
const DEVANAGARI_SCRIPT_RE = /[\u0900-\u097F]/;

/**
 * Return true when ``text`` is already written in the native script of ``targetLocale``.
 * Prevents redundant IndicTrans2 calls on native-language LLM responses.
 */
export function hasTargetScript(text: string, targetLocale: string): boolean {
  if (!text) return false;
  const low = targetLocale.toLowerCase();
  if (low.startsWith("te")) return TELUGU_SCRIPT_RE.test(text);
  if (low.startsWith("hi")) return DEVANAGARI_SCRIPT_RE.test(text);
  return !TELUGU_SCRIPT_RE.test(text) && !DEVANAGARI_SCRIPT_RE.test(text);
}

/**
 * Translate text into ``targetLocale`` using IndicTrans2 with shared caching and
 * in-flight request deduplication. Always bypasses translation for English or
 * text already written in the target script.
 */
export async function translateCached(text: string, targetLocale: string, sourceLocale = "en-IN"): Promise<string> {
  const cleaned = text.trim();
  if (!cleaned) return text;
  if (targetLocale.toLowerCase().startsWith("en") || targetLocale === sourceLocale || hasTargetScript(cleaned, targetLocale)) {
    return text;
  }
  const key = cacheKey(cleaned, targetLocale);
  const cached = translationCache.get(key);
  if (cached !== undefined) return cached;

  const pending = inFlight.get(key);
  if (pending) return pending;

  const request = (async () => {
    try {
      const data = await api<TranslateApiResponse>("/accessibility/translate/", {
        method: "POST",
        body: {
          text: cleaned,
          source_language: sourceLocale,
          target_language: targetLocale,
        },
      });
      if (!data.preserved_tokens_ok) {
        throw new Error("Translation could not preserve all numbers or links.");
      }
      const out = data.translated_text;
      translationCache.set(key, out);
      return out;
    } finally {
      inFlight.delete(key);
    }
  })();

  inFlight.set(key, request);
  return request;
}

export interface LocalizedTextState {
  text: string;
  originalText: string;
  loading: boolean;
  error: string | null;
  isTranslated: boolean;
  retry: () => void;
}

export function useLocalizedText(sourceText: string, sourceLocale = "en-IN"): LocalizedTextState {
  const { locale } = useVoiceMode();
  const alreadyTarget = hasTargetScript(sourceText, locale);
  const needsTranslation = !locale.toLowerCase().startsWith("en") && !alreadyTarget && Boolean(sourceText.trim());
  const key = cacheKey(sourceText.trim(), locale);

  const [translated, setTranslated] = useState<string | null>(() =>
    needsTranslation ? (translationCache.get(key) ?? null) : sourceText,
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    if (!needsTranslation) {
      setTranslated(sourceText);
      setLoading(false);
      setError(null);
      return;
    }
    const cached = translationCache.get(key);
    if (cached !== undefined) {
      setTranslated(cached);
      setLoading(false);
      setError(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    setTranslated(null);
    void translateCached(sourceText, locale, sourceLocale)
      .then((result) => {
        if (!cancelled) {
          setTranslated(result);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(errorMessage(err));
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [key, locale, needsTranslation, nonce, sourceLocale, sourceText]);

  const retry = useCallback(() => setNonce((n) => n + 1), []);

  return {
    text: needsTranslation ? (translated ?? "") : sourceText,
    originalText: sourceText,
    loading,
    error,
    isTranslated: needsTranslation && translated !== null && !error,
    retry,
  };
}
