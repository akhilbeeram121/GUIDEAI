import { Loader2, Mic, Square } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { VoiceConfirmationDialog, type VoiceConfirmationPayload } from "@/components/accessibility/VoiceConfirmationDialog";
import { Button } from "@/components/ui/button";
import { useSpeechRecognition } from "@/hooks/useSpeechRecognition";
import { useVoiceMode } from "@/hooks/useVoiceMode";
import { useVoiceRecorder } from "@/hooks/useVoiceRecorder";

export function VoiceInput({
  businessId,
  translateToEnglish = false,
  large = false,
  onConfirmed,
  className = "",
}: {
  businessId?: string;
  translateToEnglish?: boolean;
  large?: boolean;
  onConfirmed: (confirmedText: string, originalTranscript: string) => void;
  className?: string;
}) {
  const { t } = useTranslation();
  const { locale } = useVoiceMode();
  const recorder = useVoiceRecorder(120);
  const stt = useSpeechRecognition();
  const [confirmPayload, setConfirmPayload] = useState<VoiceConfirmationPayload | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);

  // Automatically upload to VoiceStudio once recording stops
  useEffect(() => {
    if (recorder.status !== "stopped" || !recorder.audioBlob) return;
    let cancelled = false;
    void (async () => {
      const result = await stt.transcribeBlob(recorder.audioBlob!, {
        language: locale,
        businessId,
        translateToEnglish: translateToEnglish && !locale.startsWith("en"),
      });
      if (cancelled || !result) return;
      setConfirmPayload({
        originalTranscript: result.original_transcript,
        englishTranslation: result.english_translation,
        languageLocale: result.language_locale,
        audioUrl: recorder.audioUrl,
        warnings: result.warnings,
      });
      setDialogOpen(true);
    })();
    return () => {
      cancelled = true;
    };
  }, [recorder.status, recorder.audioBlob, recorder.audioUrl, businessId, locale, translateToEnglish]); // eslint-disable-line react-hooks/exhaustive-deps

  const isRecording = recorder.status === "recording";
  const isTranscribing = stt.loading;
  const errMessage = recorder.error ? t(`voice.${recorder.error}`) : stt.error;

  const handleToggle = () => {
    stt.clearError();
    if (isRecording) {
      recorder.stop();
    } else {
      void recorder.start();
    }
  };

  return (
    <div className={`inline-flex flex-col gap-1 ${className}`}>
      <Button
        type="button"
        variant={isRecording ? "destructive" : "outline"}
        size={large ? "lg" : "icon"}
        onClick={handleToggle}
        disabled={isTranscribing}
        aria-label={isRecording ? t("voice.recording") : isTranscribing ? t("voice.processing") : t("voice.tapToSpeak")}
        className={large ? "h-14 gap-2 px-6 text-base font-semibold" : "shrink-0"}
      >
        {isTranscribing ? (
          <Loader2 className={large ? "size-5 animate-spin" : "size-4 animate-spin"} aria-hidden="true" />
        ) : isRecording ? (
          <Square className={large ? "size-5" : "size-4"} aria-hidden="true" />
        ) : (
          <Mic className={large ? "size-5" : "size-4"} aria-hidden="true" />
        )}
        {large ? (
          <span>
            {isTranscribing
              ? t("voice.processing")
              : isRecording
                ? `${t("voice.recording")} (${recorder.durationSeconds}s)`
                : t("voice.tapToSpeak")}
          </span>
        ) : null}
      </Button>
      {errMessage ? (
        <span className="max-w-72 text-xs text-destructive" role="alert">
          {errMessage}
        </span>
      ) : null}
      <VoiceConfirmationDialog
        open={dialogOpen}
        payload={confirmPayload}
        onConfirm={(confirmed, original) => {
          setDialogOpen(false);
          recorder.reset();
          onConfirmed(confirmed, original);
        }}
        onReRecord={() => {
          setDialogOpen(false);
          recorder.reset();
          void recorder.start();
        }}
        onClose={() => {
          setDialogOpen(false);
          recorder.reset();
        }}
      />
    </div>
  );
}
