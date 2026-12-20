import { Globe } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useVoiceMode } from "@/hooks/useVoiceMode";
import { SUPPORTED_LOCALES, type SupportedLocale } from "@/lib/i18n";

export function LanguageSelector({ businessId, className = "" }: { businessId?: string; className?: string }) {
  const { t } = useTranslation();
  const { locale, setLocale } = useVoiceMode();

  return (
    <label className={`inline-flex items-center gap-1.5 text-sm ${className}`}>
      <Globe className="size-4 text-muted-foreground" aria-hidden="true" />
      <span className="sr-only">{t("voice.selectLanguage")}</span>
      <select
        value={locale}
        onChange={(e) => void setLocale(e.target.value as SupportedLocale, businessId)}
        aria-label={t("voice.selectLanguage")}
        className="h-9 max-w-[112px] rounded-lg border border-border bg-background px-2 text-xs font-medium text-foreground focus-visible:outline-2 focus-visible:outline-ring sm:max-w-none sm:px-2.5 sm:text-sm"
      >
        {SUPPORTED_LOCALES.map((item) => (
          <option key={item.code} value={item.code}>
            {item.nativeLabel}
          </option>
        ))}
      </select>
    </label>
  );
}
