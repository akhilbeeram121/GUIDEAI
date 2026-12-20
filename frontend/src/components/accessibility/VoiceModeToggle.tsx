import { AudioLines } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { useVoiceMode } from "@/hooks/useVoiceMode";

export function VoiceModeToggle({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  const { voiceMode, toggleVoiceMode } = useVoiceMode();

  return (
    <Button
      type="button"
      variant={voiceMode ? "default" : "outline"}
      size="sm"
      onClick={toggleVoiceMode}
      aria-pressed={voiceMode}
      className={`gap-1.5 ${className}`}
    >
      <AudioLines className="size-4" aria-hidden="true" />
      <span className="hidden sm:inline">{voiceMode ? t("voice.modeOn") : t("voice.modeLabel")}</span>
    </Button>
  );
}
