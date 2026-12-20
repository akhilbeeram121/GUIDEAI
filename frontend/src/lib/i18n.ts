import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import en from "@/locales/en.json";
import hi from "@/locales/hi.json";
import te from "@/locales/te.json";

export const SUPPORTED_LOCALES = [
  { code: "en-IN", label: "English", nativeLabel: "English (India)" },
  { code: "te-IN", label: "Telugu", nativeLabel: "తెలుగు" },
  { code: "hi-IN", label: "Hindi", nativeLabel: "हिन्दी" },
] as const;

export type SupportedLocale = (typeof SUPPORTED_LOCALES)[number]["code"];

const STORAGE_KEY = "guidai.locale";

function getInitialLocale(): SupportedLocale {
  try {
    const saved = typeof window !== "undefined" ? window.localStorage?.getItem(STORAGE_KEY) : null;
    if (saved === "en-IN" || saved === "te-IN" || saved === "hi-IN") return saved;
  } catch {
    /* ignore storage errors */
  }
  return "en-IN";
}

export function persistLocale(locale: string): void {
  try {
    if (typeof window !== "undefined") window.localStorage?.setItem(STORAGE_KEY, locale);
  } catch {
    /* ignore storage errors */
  }
}

void i18n.use(initReactI18next).init({
  resources: {
    "en-IN": { translation: en },
    "te-IN": { translation: te },
    "hi-IN": { translation: hi },
    en: { translation: en },
    te: { translation: te },
    hi: { translation: hi },
  },
  lng: getInitialLocale(),
  fallbackLng: "en-IN",
  interpolation: { escapeValue: false },
});

export * from "./locale";

export default i18n;
