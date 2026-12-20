import { useMutation, useQueryClient } from "@tanstack/react-query";
import { LoaderCircle, Mic, MicOff, RotateCcw, Search, Send } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";

import { keys } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/format";
import { useLocale } from "@/lib/i18n";
import type { Conversation, OnboardingState } from "@/lib/types";

interface AiAssistantInputProps {
  businessId: string;
  onboardingStatus: "not_started" | "in_progress" | "awaiting_review" | "confirmed";
  highlight?: boolean;
}

interface SpeechRecognitionLike {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

export function AiAssistantInput({ businessId, onboardingStatus, highlight }: AiAssistantInputProps) {
  const { t, speechLang } = useLocale();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const [listening, setListening] = useState(false);
  const [failedText, setFailedText] = useState<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 140)}px`;
  }, [text]);

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop();
    };
  }, []);

  const submitMutation = useMutation({
    mutationFn: async (content: string) => {
      if (onboardingStatus === "not_started" || onboardingStatus === "in_progress") {
        const onboarding = await api<OnboardingState>(`/businesses/${businessId}/onboarding/`);
        await api(`/conversations/${onboarding.conversation.id}/messages/`, {
          method: "POST",
          body: { content },
        });
        return { target: `/app/b/${businessId}/onboarding` };
      }

      const conversation = await api<Conversation>("/conversations/", {
        method: "POST",
        body: { business_id: businessId, kind: "followup", title: content.slice(0, 80) },
      });
      await api(`/conversations/${conversation.id}/messages/`, {
        method: "POST",
        body: { content },
      });
      return { target: `/app/b/${businessId}/chat/${conversation.id}` };
    },
    onSuccess: ({ target }) => {
      setFailedText(null);
      setText("");
      queryClient.invalidateQueries({ queryKey: keys.conversations(businessId) });
      queryClient.invalidateQueries({ queryKey: keys.onboarding(businessId) });
      navigate(target);
    },
    onError: (err, content) => {
      setFailedText(content);
      toast.error(errorMessage(err) || t("ai.errorDefault"));
    },
  });

  const handleSubmit = (overrideText?: string) => {
    const trimmed = (overrideText ?? text).trim();
    if (!trimmed || submitMutation.isPending) return;
    submitMutation.mutate(trimmed);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const toggleVoice = () => {
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionLike;
      webkitSpeechRecognition?: new () => SpeechRecognitionLike;
    };
    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SpeechRec) {
      toast.info("Voice input is not supported in this browser.");
      return;
    }
    try {
      const rec = new SpeechRec();
      rec.lang = speechLang;
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onresult = (event) => {
        const transcript = event.results?.[0]?.[0]?.transcript?.trim();
        if (transcript) {
          setText((prev) => (prev ? `${prev} ${transcript}` : transcript));
          textareaRef.current?.focus();
        }
      };
      rec.onerror = () => {
        setListening(false);
        toast.error("Could not capture voice input. Please try again.");
      };
      rec.onend = () => {
        setListening(false);
      };
      recognitionRef.current = rec;
      setListening(true);
      rec.start();
    } catch {
      setListening(false);
      toast.error("Voice input could not be started.");
    }
  };

  return (
    <div className="space-y-2">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleSubmit();
        }}
        className={cn(
          "flex items-center gap-3 rounded-xl border bg-white px-4 py-2.5 shadow-2xs transition-colors duration-150 focus-within:border-[#091A36] focus-within:ring-2 focus-within:ring-[#091A36]/10",
          highlight ? "border-[#FF6500]/70 ring-2 ring-[#FF6500]/15" : "border-[#E2E8F0]",
        )}
      >
        <Search className="size-5 shrink-0 text-[#64748B]" aria-hidden="true" />
        <label htmlFor="dashboard-ai-input" className="sr-only">
          {t("ai.placeholder")}
        </label>
        <textarea
          id="dashboard-ai-input"
          ref={textareaRef}
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={t("ai.placeholder")}
          disabled={submitMutation.isPending}
          className="max-h-36 min-h-[26px] flex-1 resize-none bg-transparent py-1 text-[15px] text-[#0F172A] placeholder:text-[#64748B] focus:outline-none disabled:opacity-60"
        />
        <div className="flex shrink-0 items-center gap-2 sm:gap-3">
          <span className="hidden h-5 w-px bg-[#E2E8F0] sm:inline-block" aria-hidden="true" />
          <button
            type="button"
            onClick={toggleVoice}
            disabled={submitMutation.isPending}
            aria-label={listening ? t("ai.listening") : t("ai.voiceInput")}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm font-medium transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-[#091A36]",
              listening
                ? "bg-red-50 text-[#DC2626]"
                : "text-[#091A36] underline decoration-[#091A36]/40 underline-offset-4 hover:bg-[#F5F7FA]",
            )}
          >
            {listening ? <MicOff className="size-4" aria-hidden="true" /> : <Mic className="size-4 sm:hidden" aria-hidden="true" />}
            <span className="hidden sm:inline">{listening ? t("ai.listening") : t("ai.voiceInput")}</span>
          </button>
          <button
            type="submit"
            disabled={submitMutation.isPending || !text.trim()}
            aria-label={t("ai.send")}
            className="grid h-10 w-12 shrink-0 place-items-center rounded-lg bg-[#FF6500] text-white transition-colors duration-150 hover:bg-[#e65b00] focus-visible:outline-2 focus-visible:outline-[#091A36] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitMutation.isPending ? (
              <LoaderCircle className="size-5 animate-spin" aria-hidden="true" />
            ) : (
              <Send className="size-4" aria-hidden="true" />
            )}
          </button>
        </div>
      </form>

      {submitMutation.isError && failedText ? (
        <div className="flex items-center justify-between rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-[#DC2626]" role="alert">
          <span>{t("ai.errorDefault")}</span>
          <button
            type="button"
            onClick={() => handleSubmit(failedText)}
            className="inline-flex items-center gap-1 font-semibold underline hover:no-underline"
          >
            <RotateCcw className="size-3.5" aria-hidden="true" /> {t("ai.retry")}
          </button>
        </div>
      ) : null}
    </div>
  );
}
