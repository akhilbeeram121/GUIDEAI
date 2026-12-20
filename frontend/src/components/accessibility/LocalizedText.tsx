import { Loader2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useLocalizedText } from "@/hooks/useLocalizedText";

export function LocalizedText({
  text,
  className = "whitespace-pre-wrap",
  onResolved,
}: {
  text: string;
  className?: string;
  onResolved?: (localized: string) => void;
}) {
  const { t } = useTranslation();
  const state = useLocalizedText(text);
  const [showOriginal, setShowOriginal] = useState(false);

  if (state.isTranslated && onResolved) {
    onResolved(state.text);
  }

  if (state.loading) {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground" role="status">
        <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
        {t("voice.translating")}
      </span>
    );
  }

  if (state.error) {
    return (
      <div className="space-y-1.5">
        <p className="text-xs text-amber-800" role="alert">
          {state.error}{" "}
          <button
            type="button"
            className="underline hover:text-amber-950"
            onClick={state.retry}
          >
            {t("common.retry")}
          </button>
          {" · "}
          <button
            type="button"
            className="underline hover:text-amber-950"
            onClick={() => setShowOriginal((prev) => !prev)}
          >
            {showOriginal ? t("common.close") : t("report.showOriginal")}
          </button>
        </p>
        {showOriginal ? (
          <p className={`${className} rounded-md border border-border bg-muted/40 p-2 text-xs text-muted-foreground`}>
            {state.originalText}
          </p>
        ) : null}
      </div>
    );
  }

  return <p className={className}>{state.text}</p>;
}
