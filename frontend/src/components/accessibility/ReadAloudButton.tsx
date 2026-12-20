import { Loader2, Square, Volume2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { hasTargetScript, translateCached } from "@/hooks/useLocalizedText";
import { useSpeechGeneration } from "@/hooks/useSpeechGeneration";
import { useVoiceMode } from "@/hooks/useVoiceMode";
import { errorMessage } from "@/lib/api";

export function ReadAloudButton({
  text,
  label,
  businessId,
  sectionKey = "custom",
  autoTranslate = true,
  size = "sm",
  variant = "outline",
}: {
  text: string;
  label?: string;
  businessId?: string;
  sectionKey?: string;
  autoTranslate?: boolean;
  size?: "sm" | "default" | "icon";
  variant?: "outline" | "ghost" | "default";
}) {
  const { t } = useTranslation();
  const { locale, selectedVoice } = useVoiceMode();
  const { state, error, speakText, stop } = useSpeechGeneration();
  const [translating, setTranslating] = useState(false);
  const [translateError, setTranslateError] = useState<string | null>(null);

  // Cancel active playback if user switches language.
  useEffect(() => {
    stop();
    setTranslateError(null);
  }, [locale, stop]);

  const busy = translating || state === "loading";
  const playing = state === "playing";
  const shownError = translateError || error;

  const handleClick = async () => {
    if (playing || busy) {
      stop();
      setTranslating(false);
      return;
    }
    setTranslateError(null);
    let textToSpeak = text;
    if (autoTranslate && !locale.toLowerCase().startsWith("en") && !hasTargetScript(text, locale)) {
      setTranslating(true);
      try {
        // Wait for IndicTrans2 translation; never silently send English with a TE/HI tag.
        textToSpeak = await translateCached(text, locale);
      } catch (err) {
        setTranslateError(errorMessage(err));
        setTranslating(false);
        return;
      } finally {
        setTranslating(false);
      }
    }
    await speakText(textToSpeak, {
      language: locale,
      voice: selectedVoice,
      businessId,
      sectionKey,
      label,
    });
  };

  return (
    <span className="inline-flex flex-col items-start gap-1">
      <Button
        type="button"
        variant={variant}
        size={size}
        onClick={() => void handleClick()}
        aria-label={playing ? t("voice.stop") : label || t("voice.readAloud")}
        className="gap-1.5"
      >
        {busy ? (
          <Loader2 className="size-4 animate-spin" aria-hidden="true" />
        ) : playing ? (
          <Square className="size-4" aria-hidden="true" />
        ) : (
          <Volume2 className="size-4" aria-hidden="true" />
        )}
        {size === "icon" ? null : (
          <span>
            {translating
              ? t("voice.translating")
              : playing
                ? t("voice.stop")
                : label || t("voice.readAloud")}
          </span>
        )}
      </Button>
      {shownError ? (
        <span className="max-w-60 text-[0.7rem] text-destructive" role="alert">
          {shownError}
        </span>
      ) : null}
    </span>
  );
}
