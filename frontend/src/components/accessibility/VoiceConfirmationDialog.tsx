import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";

export interface VoiceConfirmationPayload {
  originalTranscript: string;
  englishTranslation: string;
  languageLocale: string;
  audioUrl?: string | null;
  warnings?: string[];
}

export function VoiceConfirmationDialog({
  open,
  payload,
  onConfirm,
  onReRecord,
  onClose,
}: {
  open: boolean;
  payload: VoiceConfirmationPayload | null;
  onConfirm: (confirmedText: string, originalTranscript: string) => void;
  onReRecord: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [original, setOriginal] = useState("");
  const [translated, setTranslated] = useState("");

  useEffect(() => {
    if (payload) {
      setOriginal(payload.originalTranscript);
      setTranslated(payload.englishTranslation);
    }
  }, [payload]);

  const hasTranslation = Boolean(payload?.englishTranslation || (payload && !payload.languageLocale.startsWith("en")));
  const finalText = translated.trim() ? translated.trim() : original.trim();

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>{t("voice.confirmTranscript")}</DialogTitle>
          <DialogDescription>{t("voice.editHint")}</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          {payload?.audioUrl ? (
            <audio controls src={payload.audioUrl} className="w-full" aria-label={t("voice.replay")} />
          ) : null}
          {payload?.warnings?.length ? (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900" role="alert">
              {payload.warnings.join(" ")}
            </div>
          ) : null}
          <div className="space-y-1.5">
            <Label htmlFor="voice-original-transcript">{t("voice.originalText")}</Label>
            <textarea
              id="voice-original-transcript"
              value={original}
              onChange={(e) => setOriginal(e.target.value)}
              rows={3}
              className="w-full rounded-lg border border-border bg-background p-2.5 text-sm focus-visible:outline-2 focus-visible:outline-ring"
            />
          </div>
          {hasTranslation ? (
            <div className="space-y-1.5">
              <Label htmlFor="voice-english-translation">{t("voice.englishTranslation")}</Label>
              <textarea
                id="voice-english-translation"
                value={translated}
                onChange={(e) => setTranslated(e.target.value)}
                rows={3}
                className="w-full rounded-lg border border-border bg-background p-2.5 text-sm focus-visible:outline-2 focus-visible:outline-ring"
              />
            </div>
          ) : null}
        </div>
        <DialogFooter className="gap-2 sm:justify-between">
          <Button type="button" variant="outline" onClick={onReRecord}>
            {t("voice.reRecord")}
          </Button>
          <div className="flex gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              {t("voice.cancel")}
            </Button>
            <Button
              type="button"
              disabled={!finalText}
              onClick={() => onConfirm(finalText, original.trim())}
            >
              {t("voice.confirmAndSend")}
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
