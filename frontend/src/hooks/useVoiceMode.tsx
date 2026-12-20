import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "@/hooks/useAuth";
import { api } from "@/lib/api";
import { persistLocale, type SupportedLocale } from "@/lib/i18n";

export interface AccessibilityHealth {
  voice_enabled: boolean;
  default_language: string;
  supported_languages: Array<{ code: string; iso639: string; flores: string; name: string; native_name: string }>;
  audio_max_size_mb: number;
  audio_max_duration_seconds: number;
  stt: { provider: string; available: boolean; detail: string; device?: string; engine?: string; version?: string };
  tts: { provider: string; available: boolean; detail: string; device?: string; engine?: string; version?: string };
  translation: { provider: string; available: boolean; detail: string };
}

interface VoiceModeContextValue {
  voiceMode: boolean;
  setVoiceMode: (on: boolean) => void;
  toggleVoiceMode: () => void;
  locale: SupportedLocale;
  setLocale: (next: SupportedLocale, businessId?: string) => Promise<void>;
  selectedVoice: string;
  setSelectedVoice: (voiceId: string) => void;
  health: AccessibilityHealth | null;
  healthLoading: boolean;
  refreshHealth: () => Promise<void>;
}

const VoiceModeContext = createContext<VoiceModeContextValue | null>(null);

const VOICE_MODE_KEY = "guidai.voiceMode";
const SELECTED_VOICE_KEY = "guidai.voiceId";

function safeGet(key: string): string | null {
  try {
    return typeof window !== "undefined" ? window.localStorage?.getItem(key) : null;
  } catch {
    return null;
  }
}

function safeSet(key: string, value: string): void {
  try {
    if (typeof window !== "undefined") window.localStorage?.setItem(key, value);
  } catch {
    /* ignore */
  }
}

export function VoiceModeProvider({ children }: { children: ReactNode }) {
  const { i18n } = useTranslation();
  const { user } = useAuth();
  const [voiceMode, setVoiceModeState] = useState<boolean>(() => safeGet(VOICE_MODE_KEY) === "1");
  const [locale, setLocaleState] = useState<SupportedLocale>(() => {
    const current = i18n.language;
    if (current === "te-IN" || current === "hi-IN" || current === "en-IN") return current;
    return "en-IN";
  });
  const [selectedVoice, setSelectedVoiceState] = useState<string>(() => safeGet(SELECTED_VOICE_KEY) || "default");
  const [health, setHealth] = useState<AccessibilityHealth | null>(null);
  const [healthLoading, setHealthLoading] = useState(false);

  const setVoiceMode = useCallback((on: boolean) => {
    setVoiceModeState(on);
    safeSet(VOICE_MODE_KEY, on ? "1" : "0");
  }, []);

  const toggleVoiceMode = useCallback(() => {
    setVoiceModeState((prev) => {
      const next = !prev;
      safeSet(VOICE_MODE_KEY, next ? "1" : "0");
      return next;
    });
  }, []);

  const setSelectedVoice = useCallback((voiceId: string) => {
    setSelectedVoiceState(voiceId);
    safeSet(SELECTED_VOICE_KEY, voiceId);
  }, []);

  const setLocale = useCallback(
    async (next: SupportedLocale, businessId?: string) => {
      setLocaleState(next);
      persistLocale(next);
      await i18n.changeLanguage(next);
      if (businessId) {
        try {
          await api(`/businesses/${businessId}/`, { method: "PATCH", body: { locale: next } });
        } catch {
          /* keep UI locale updated even if offline */
        }
      }
    },
    [i18n],
  );

  const refreshHealth = useCallback(async () => {
    setHealthLoading(true);
    try {
      const data = await api<AccessibilityHealth>("/accessibility/health/");
      setHealth(data);
    } catch {
      setHealth(null);
    } finally {
      setHealthLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user) {
      void refreshHealth();
    } else {
      setHealth(null);
    }
  }, [user, refreshHealth]);

  return (
    <VoiceModeContext.Provider
      value={{
        voiceMode,
        setVoiceMode,
        toggleVoiceMode,
        locale,
        setLocale,
        selectedVoice,
        setSelectedVoice,
        health,
        healthLoading,
        refreshHealth,
      }}
    >
      {children}
    </VoiceModeContext.Provider>
  );
}

export function useVoiceMode(): VoiceModeContextValue {
  const ctx = useContext(VoiceModeContext);
  if (!ctx) {
    throw new Error("useVoiceMode must be used within VoiceModeProvider");
  }
  return ctx;
}
