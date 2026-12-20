import { CheckCircle2, Loader2, WifiOff } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useVoiceMode } from "@/hooks/useVoiceMode";

export function VoiceStatusIndicator({ compact = false }: { compact?: boolean }) {
  const { t } = useTranslation();
  const { health, healthLoading } = useVoiceMode();

  if (healthLoading && !health) {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground" role="status">
        <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
        {compact ? null : t("voice.checking")}
      </span>
    );
  }

  const sttOk = Boolean(health?.stt?.available);
  const ttsOk = Boolean(health?.tts?.available);
  const connected = sttOk && ttsOk;

  return (
    <span
      role="status"
      title={health?.stt?.detail || t("voice.offline")}
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
        connected
          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
          : "border-amber-200 bg-amber-50 text-amber-800"
      }`}
    >
      {connected ? (
        <CheckCircle2 className="size-3.5 shrink-0" aria-hidden="true" />
      ) : (
        <WifiOff className="size-3.5 shrink-0" aria-hidden="true" />
      )}
      {compact ? (connected ? "Voice" : "Offline") : connected ? t("voice.connected") : t("voice.offline")}
    </span>
  );
}
