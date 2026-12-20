import { ChevronLeft, ChevronRight, Loader2, Pause, Play, RotateCcw, Square } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import type { PlaybackState } from "@/hooks/useSpeechGeneration";

export function AudioPlayer({
  state,
  label,
  error,
  speed,
  onPause,
  onResume,
  onStop,
  onReplay,
  onSpeedChange,
  onPrevSection,
  onNextSection,
  large = false,
}: {
  state: PlaybackState;
  label?: string | null;
  error?: string | null;
  speed: number;
  onPause: () => void;
  onResume: () => void;
  onStop: () => void;
  onReplay: () => void;
  onSpeedChange: (speed: number) => void;
  onPrevSection?: () => void;
  onNextSection?: () => void;
  large?: boolean;
}) {
  const { t } = useTranslation();
  const btnSize = large ? "default" : "sm";

  if (state === "idle" && !error && !label) return null;

  return (
    <div
      className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card px-3 py-2 shadow-sm"
      role="region"
      aria-label="Audio playback controls"
    >
      {label ? <span className="max-w-44 truncate text-xs font-medium text-foreground">{label}</span> : null}
      {state === "loading" ? (
        <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground" role="status">
          <Loader2 className="size-4 animate-spin" aria-hidden="true" />
          {t("voice.generatingAudio")}
        </span>
      ) : null}
      {onPrevSection ? (
        <Button type="button" variant="outline" size={btnSize} onClick={onPrevSection} aria-label={t("voice.prevSection")}>
          <ChevronLeft className="size-4" />
        </Button>
      ) : null}
      {state === "playing" ? (
        <Button type="button" variant="outline" size={btnSize} onClick={onPause} aria-label={t("voice.pause")}>
          <Pause className="size-4" /> {large ? t("voice.pause") : null}
        </Button>
      ) : (
        <Button
          type="button"
          variant="outline"
          size={btnSize}
          onClick={state === "paused" ? onResume : onReplay}
          disabled={state === "loading"}
          aria-label={state === "paused" ? t("voice.resume") : t("voice.replay")}
        >
          <Play className="size-4" /> {large ? (state === "paused" ? t("voice.resume") : t("voice.replay")) : null}
        </Button>
      )}
      <Button type="button" variant="outline" size={btnSize} onClick={onReplay} disabled={state === "loading"} aria-label={t("voice.replay")}>
        <RotateCcw className="size-4" />
      </Button>
      <Button type="button" variant="outline" size={btnSize} onClick={onStop} aria-label={t("voice.stop")}>
        <Square className="size-4" />
      </Button>
      {onNextSection ? (
        <Button type="button" variant="outline" size={btnSize} onClick={onNextSection} aria-label={t("voice.nextSection")}>
          <ChevronRight className="size-4" />
        </Button>
      ) : null}
      <label className="ml-auto inline-flex items-center gap-1 text-xs text-muted-foreground">
        <span>{t("voice.speed")}</span>
        <select
          value={speed}
          onChange={(e) => onSpeedChange(Number(e.target.value))}
          aria-label={t("voice.speed")}
          className="h-7 rounded-md border border-border bg-background px-1.5 text-xs text-foreground"
        >
          <option value={0.75}>0.75x</option>
          <option value={1}>1x</option>
          <option value={1.25}>1.25x</option>
          <option value={1.5}>1.5x</option>
        </select>
      </label>
      {error ? (
        <p className="w-full text-xs text-destructive" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
