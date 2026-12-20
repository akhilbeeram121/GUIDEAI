import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Bot, CircleCheck, CircleDashed, CircleDot, CircleHelp, LoaderCircle, Send, Undo2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";

import { LocalizedText } from "@/components/accessibility/LocalizedText";
import { ReadAloudButton } from "@/components/accessibility/ReadAloudButton";
import { VoiceInput } from "@/components/accessibility/VoiceInput";
import { ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { translateCached } from "@/hooks/useLocalizedText";
import { useSpeechGeneration } from "@/hooks/useSpeechGeneration";
import { useVoiceMode } from "@/hooks/useVoiceMode";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { Progress } from "@/components/ui/misc";
import { keys, useProfileSchema } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { cn, money } from "@/lib/format";
import type { Facts, Message, OnboardingState, Question } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";

export function factDisplay(key: string, value: any, facts: Facts, schemaFields?: { key: string; kind: string; options: { value: string; label: string }[] }[]): string {
  if (value === null || value === undefined) return "Unknown";
  const field = schemaFields?.find((f) => f.key === key);
  const label = (v: string) => field?.options.find((o) => o.value === v)?.label ?? v;
  if (Array.isArray(value)) return value.length ? value.map((v) => label(String(v))).join(", ") : "None";
  if (field?.kind === "money") return money(value, facts["budget.currency"]?.value ?? "INR");
  if (field?.kind === "enum") return label(String(value));
  return String(value);
}

function Bubble({ message }: { message: Message }) {
  const isUser = message.role === "user";
  const question: Question | undefined = message.metadata?.question;
  return (
    <li className={cn("flex gap-3", isUser && "justify-end")}>
      {!isUser ? (
        <span className="mt-1 grid size-8 shrink-0 place-items-center rounded-full bg-navy text-white" aria-hidden="true">
          <Bot className="size-4" />
        </span>
      ) : null}
      <div className={cn("max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-xs", isUser ? "rounded-br-md bg-primary text-primary-foreground" : "rounded-bl-md border border-border bg-card")}>
        <span className="sr-only">{isUser ? "You said:" : "GuidAI said:"}</span>
        {isUser || message.metadata?.native_rendered ? (
          <p className="whitespace-pre-wrap">{message.content}</p>
        ) : (
          <LocalizedText text={message.content} />
        )}
        {!isUser ? (
          <div className="mt-2 flex items-center gap-2">
            <ReadAloudButton
              text={message.content}
              autoTranslate={!message.metadata?.native_rendered}
              size="sm"
              variant="ghost"
              sectionKey="onboarding"
            />
          </div>
        ) : null}
        {!isUser && question?.why && message.metadata?.kind === "question" ? (
          <p className="mt-2 flex items-start gap-1.5 border-t border-border pt-2 text-xs text-muted-foreground">
            <CircleHelp className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" /> Why I ask: {question.why}
          </p>
        ) : null}
      </div>
    </li>
  );
}

export default function Onboarding() {
  const { business, refetch: refetchBusiness } = useBusinessContext();
  const { voiceMode, locale, selectedVoice } = useVoiceMode();
  const speech = useSpeechGeneration();
  const lastSpokenRef = useRef<string>("");
  const queryClient = useQueryClient();
  const schema = useProfileSchema();
  const [text, setText] = useState("");
  const [multi, setMulti] = useState<string[]>([]);
  const listRef = useRef<HTMLOListElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const navigate = useNavigate();
  const autoNavigatedRef = useRef(false);
  const wasIncompleteRef = useRef(false);
  const state = useQuery({ queryKey: keys.onboarding(business.id), queryFn: () => api<OnboardingState>(`/businesses/${business.id}/onboarding/`) });

  useEffect(() => {
    if (state.data && state.data.next_question) {
      wasIncompleteRef.current = true;
    }
  }, [state.data]);

  useEffect(() => {
    if (
      state.data &&
      !state.data.next_question &&
      wasIncompleteRef.current &&
      !autoNavigatedRef.current
    ) {
      autoNavigatedRef.current = true;
      const timer = window.setTimeout(() => {
        navigate(`/app/b/${business.id}/profile`);
      }, 900);
      return () => window.clearTimeout(timer);
    }
  }, [state.data, business.id, navigate]);

  const send = useMutation({
    mutationFn: (payload: { content?: string; answer?: { field?: string; value: any }; action?: "unknown" | "skip" | "back" }) =>
      api(`/conversations/${state.data!.conversation.id}/messages/`, { method: "POST", body: payload }),
    onSuccess: async () => {
      setText("");
      setMulti([]);
      await state.refetch();
      queryClient.invalidateQueries({ queryKey: keys.business(business.id) });
      queryClient.invalidateQueries({ queryKey: keys.businesses });
      inputRef.current?.focus();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const messages = state.data?.conversation.messages ?? [];
  useEffect(() => {
    listRef.current?.lastElementChild?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length]);

  useEffect(() => {
    if (!voiceMode) {
      speech.stop();
      return;
    }
    const lastAssistant = [...messages].reverse().find((m) => m.role !== "user" && m.content?.trim());
    if (!lastAssistant) return;
    const spokenKey = `${lastAssistant.id}::${locale}`;
    if (lastSpokenRef.current === spokenKey) return;
    lastSpokenRef.current = spokenKey;
    let cancelled = false;
    void (async () => {
      try {
        const alreadyNative = Boolean(lastAssistant.metadata?.native_rendered);
        const targetLang = lastAssistant.metadata?.response_language || locale;
        const textToSpeak = alreadyNative || targetLang.toLowerCase().startsWith("en")
          ? lastAssistant.content
          : await translateCached(lastAssistant.content, targetLang);
        if (!cancelled) {
          await speech.speakText(textToSpeak, {
            language: targetLang,
            voice: selectedVoice,
            businessId: business.id,
            sectionKey: "onboarding",
          });
        }
      } catch {
        // Translation error is already shown inline by LocalizedText; never silently speak English.
      }
    })();
    return () => {
      cancelled = true;
      speech.stop();
    };
  }, [messages, locale, voiceMode, selectedVoice, business.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (state.data?.onboarding_status === "awaiting_review") refetchBusiness();
  }, [state.data?.onboarding_status, refetchBusiness]);

  if (state.isLoading) return <LoadingBlock label="Loading your briefing" />;
  if (state.error || !state.data) return <ErrorState error={state.error} onRetry={() => state.refetch()} />;
  const { next_question: question, progress, facts } = state.data;
  const complete = !question;
  const fields = schema.data?.fields ?? [];
  const known = Object.entries(facts).filter(([key, fact]) => key !== "description" && (fact.status === "unknown" || (fact.value !== null && fact.value !== "")));

  const submitText = () => {
    const content = text.trim();
    if (!content) return;
    send.mutate({ content });
  };

  return (
    <div>
      <PageHeader
        eyebrow="Business briefing"
        title="Tell GuidAI about your business"
        description="One question at a time. Say “not sure” whenever you don't know — unknowns stay unknown, and you can correct anything on the next screen."
        actions={
          <Button asChild variant={complete ? "accent" : "outline"}>
            <Link to={`/app/b/${business.id}/profile`}>
              Review profile <ArrowRight />
            </Link>
          </Button>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Card className="flex min-h-[32rem] flex-col overflow-hidden">
          <ol ref={listRef} className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-6" aria-live="polite" aria-label="Briefing conversation">
            {messages.map((m) => (
              <Bubble key={m.id} message={m} />
            ))}
            {send.isPending ? (
              <li className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
                <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> Reading your answer…
              </li>
            ) : null}
          </ol>
          <div className="border-t border-border bg-[#fbfaf7] p-3 sm:p-4">
            {complete ? (
              <div className="flex flex-col items-start gap-3 sm:flex-row sm:items-center sm:justify-between">
                <p className="flex items-center gap-2 text-sm font-medium text-success">
                  <CircleCheck className="size-4" aria-hidden="true" /> Your business details are ready. Let&apos;s review your profile before starting the analysis.
                </p>
                <Button asChild variant="accent">
                  <Link to={`/app/b/${business.id}/profile`}>
                    Review and confirm <ArrowRight />
                  </Link>
                </Button>
              </div>
            ) : (
              <div className="space-y-3">
                {question?.input_hint ? <p className="text-xs text-muted-foreground">{question.input_hint}</p> : null}
                {question && question.options.length ? (
                  <div className="flex flex-wrap gap-2" role="group" aria-label="Answer options">
                    {question.options.map((option) => {
                      const selected = multi.includes(option.value);
                      return (
                        <button
                          key={option.value}
                          type="button"
                          disabled={send.isPending}
                          aria-pressed={question.multi ? selected : undefined}
                          onClick={() => {
                            if (question.multi) setMulti((prev) => (prev.includes(option.value) ? prev.filter((v) => v !== option.value) : [...prev, option.value]));
                            else if (question.conflict_id) send.mutate({ answer: { value: option.value } });
                            else send.mutate({ answer: { field: question.options_field ?? question.fields[0], value: option.value } });
                          }}
                          className={cn(
                            "rounded-full border px-3 py-1.5 text-sm transition focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-50",
                            selected ? "border-primary bg-primary text-primary-foreground" : "border-input bg-card hover:border-primary/50 hover:bg-secondary",
                          )}
                        >
                          {option.label}
                        </button>
                      );
                    })}
                    {question.multi ? (
                      <Button size="sm" disabled={!multi.length || send.isPending} onClick={() => send.mutate({ answer: { field: question.options_field ?? question.fields[0], value: multi } })}>
                        Confirm selection
                      </Button>
                    ) : null}
                  </div>
                ) : null}
                <form
                  className="flex items-end gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    submitText();
                  }}
                >
                  <label htmlFor="answer" className="sr-only">
                    Your answer
                  </label>
                  <Textarea
                    id="answer"
                    ref={inputRef}
                    rows={2}
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        submitText();
                      }
                    }}
                    placeholder="Type your answer…"
                    maxLength={4000}
                    className="min-h-12 resize-none"
                    disabled={send.isPending}
                  />
                  <VoiceInput
                    businessId={business.id}
                    large={voiceMode}
                    onConfirmed={(confirmedText) => {
                      setText(confirmedText);
                      send.mutate({ content: confirmedText });
                    }}
                  />
                  <Button type="submit" size="icon" aria-label="Send answer" disabled={!text.trim() || send.isPending}>
                    <Send />
                  </Button>
                </form>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="ghost" onClick={() => send.mutate({ action: "unknown" })} disabled={send.isPending}>
                    <CircleHelp /> Not sure
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => send.mutate({ action: "back" })} disabled={send.isPending || messages.filter((m) => m.role === "user").length === 0}>
                    <Undo2 /> Back / edit previous answer
                  </Button>
                </div>
              </div>
            )}
          </div>
        </Card>

        <aside className="space-y-4">
          <Card className="p-4">
            <div className="mb-2 flex items-center justify-between text-sm">
              <span className="font-semibold text-navy">Progress</span>
              <span className="text-muted-foreground">
                {progress.completed}/{progress.total} groups
              </span>
            </div>
            <Progress value={progress.percent} label="Briefing progress" />
            <ul className="mt-4 space-y-2 text-sm">
              {progress.groups.map((group) => (
                <li key={group.key} className="flex items-center gap-2">
                  {group.status === "complete" ? (
                    <CircleCheck className="size-4 text-success" aria-hidden="true" />
                  ) : group.status === "partial" ? (
                    <CircleDot className="size-4 text-warning" aria-hidden="true" />
                  ) : (
                    <CircleDashed className="size-4 text-muted-foreground" aria-hidden="true" />
                  )}
                  <span className={cn(group.status === "complete" ? "text-foreground" : "text-muted-foreground")}>{group.label}</span>
                  <span className="sr-only">— {group.status}</span>
                </li>
              ))}
            </ul>
          </Card>
          <Card className="p-4">
            <p className="mb-2 text-sm font-semibold text-navy">What I have so far</p>
            {known.length ? (
              <dl className="space-y-2 text-sm">
                {known.map(([key, fact]) => (
                  <div key={key}>
                    <dt className="text-xs text-muted-foreground">{fields.find((f) => f.key === key)?.label ?? key}</dt>
                    <dd className="flex items-center gap-2">
                      {fact.status === "unknown" ? <Badge tone="neutral">Unknown</Badge> : <span className="font-medium">{factDisplay(key, fact.value, facts, fields)}</span>}
                    </dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="text-sm text-muted-foreground">Facts appear here as you answer.</p>
            )}
          </Card>
        </aside>
      </div>
    </div>
  );
}
