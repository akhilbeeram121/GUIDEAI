import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Bot, LoaderCircle, MessageSquare, Plus, Send } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { LocalizedText } from "@/components/accessibility/LocalizedText";
import { ReadAloudButton } from "@/components/accessibility/ReadAloudButton";
import { VoiceInput } from "@/components/accessibility/VoiceInput";
import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { translateCached } from "@/hooks/useLocalizedText";
import { useSpeechGeneration } from "@/hooks/useSpeechGeneration";
import { useVoiceMode } from "@/hooks/useVoiceMode";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { keys } from "@/hooks/queries";
import { api, errorMessage, newIdempotencyKey } from "@/lib/api";
import { cn, relative } from "@/lib/format";
import { MODULE_LABELS } from "@/lib/labels";
import type { AnalysisRun, Conversation, Message } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";

const SUGGESTIONS = ["What should I do this week?", "Which licences may apply?", "At ₹40 selling price and ₹20 variable cost, what is my contribution per loaf?", "Is there demand for cakes near me?"];

const OPEN_LINKS: Record<string, string> = { open_tasks: "tasks", open_financials: "financials", open_profile: "profile", open_roadmap: "roadmap" };

function AssistantActions({ message, businessId }: { message: Message; businessId: string }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const actions: any[] = message.metadata?.actions ?? [];
  const start = useMutation({
    mutationFn: (goals: string[]) => api<AnalysisRun>(`/businesses/${businessId}/analysis-runs/`, { method: "POST", body: { goals }, headers: { "Idempotency-Key": newIdempotencyKey() } }),
    onSuccess: (run) => navigate(`/app/b/${businessId}/analysis/${run.id}`),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const revise = useMutation({
    mutationFn: () => api(`/businesses/${businessId}/roadmap/revisions/`, { method: "POST", body: { note: "Requested from Ask GuidAI" } }),
    onSuccess: () => {
      toast.success("Revision requested — review it on the roadmap page.");
      navigate(`/app/b/${businessId}/roadmap`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const save = useMutation({
    mutationFn: async (values: Record<string, string>) => {
      const unit = values.unit_label ?? "unit";
      const rows: [string, string, string | undefined, string][] = [
        ["price", `Selling price — ${unit}`, values.price, `per ${unit}`],
        ["variable_cost", `Variable cost — ${unit}`, values.variable_cost, `per ${unit}`],
      ];
      for (const [category, label, amount, unitText] of rows) {
        if (amount) await api(`/businesses/${businessId}/assumptions/`, { method: "POST", body: { category, label, amount, product: unit, unit: unitText, source_type: "user_provided", source_note: "Saved from Ask GuidAI" } });
      }
    },
    onSuccess: () => {
      toast.success("Saved as editable financial assumptions.");
      queryClient.invalidateQueries({ queryKey: keys.assumptions(businessId) });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (!actions.length) return null;
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {actions.map((action, i) => {
        if (action.type === "start_analysis")
          return (
            <Button key={i} size="sm" variant="outline" onClick={() => start.mutate(action.goals)} disabled={start.isPending}>
              {action.label}
            </Button>
          );
        if (action.type === "request_revision")
          return (
            <Button key={i} size="sm" variant="outline" onClick={() => revise.mutate()} disabled={revise.isPending}>
              {action.label}
            </Button>
          );
        if (action.type === "save_assumptions" && action.values)
          return (
            <Button key={i} size="sm" variant="outline" onClick={() => save.mutate(action.values)} disabled={save.isPending || save.isSuccess}>
              {save.isSuccess ? "Saved" : action.label}
            </Button>
          );
        if (OPEN_LINKS[action.type])
          return (
            <Button key={i} asChild size="sm" variant="ghost">
              <Link to={`/app/b/${businessId}/${OPEN_LINKS[action.type]}`}>
                {action.label} <ArrowRight />
              </Link>
            </Button>
          );
        return null;
      })}
    </div>
  );
}

function Thread({ conversationId, businessId }: { conversationId: string; businessId: string }) {
  const { voiceMode, locale, selectedVoice } = useVoiceMode();
  const speech = useSpeechGeneration();
  const lastSpokenRef = useRef<string>("");
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const endRef = useRef<HTMLDivElement>(null);
  const conversation = useQuery({ queryKey: keys.conversation(conversationId), queryFn: () => api<Conversation & { messages: Message[] }>(`/conversations/${conversationId}/`) });
  const send = useMutation({
    mutationFn: (content: string) => api(`/conversations/${conversationId}/messages/`, { method: "POST", body: { content } }),
    onSuccess: () => {
      setText("");
      conversation.refetch();
      queryClient.invalidateQueries({ queryKey: keys.conversations(businessId) });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const messages = conversation.data?.messages ?? [];
  useEffect(() => {
    // Block body: newer browsers return a Promise from scrollIntoView, which React must not receive as a cleanup.
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  useEffect(() => {
    if (!voiceMode) {
      speech.stop();
      return;
    }
    const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant" && m.content?.trim());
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
            businessId,
            sectionKey: "chat",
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
  }, [messages, locale, voiceMode, selectedVoice, businessId]); // eslint-disable-line react-hooks/exhaustive-deps
  if (conversation.isLoading) return <LoadingBlock rows={2} />;
  if (conversation.error) return <ErrorState error={conversation.error} onRetry={() => conversation.refetch()} />;
  return (
    <Card className="flex min-h-[34rem] flex-col overflow-hidden">
      <ol className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-6" aria-live="polite" aria-label="Conversation">
        {!messages.length ? (
          <li>
            <EmptyState
              icon={MessageSquare}
              title="Ask about this business"
              description="Answers use this business's saved profile, analysis, tasks and records — never another business."
              action={SUGGESTIONS.map((s) => (
                <Button key={s} size="sm" variant="outline" onClick={() => send.mutate(s)}>
                  {s}
                </Button>
              ))}
            />
          </li>
        ) : null}
        {messages.map((m) => (
          <li key={m.id} className={cn("flex gap-3", m.role === "user" && "justify-end")}>
            {m.role !== "user" ? (
              <span className="mt-1 grid size-8 shrink-0 place-items-center rounded-full bg-navy text-white" aria-hidden="true">
                <Bot className="size-4" />
              </span>
            ) : null}
            <div className={cn("max-w-[88%] rounded-2xl px-4 py-3 text-sm leading-relaxed", m.role === "user" ? "rounded-br-md bg-primary text-primary-foreground" : "rounded-bl-md border border-border bg-card")}>
              <span className="sr-only">{m.role === "user" ? "You:" : "GuidAI:"}</span>
              {m.role === "assistant" && !m.metadata?.native_rendered ? (
                <LocalizedText text={m.content} />
              ) : (
                <p className="whitespace-pre-wrap">{m.content}</p>
              )}
              {m.role === "assistant" ? (
                <>
                  {m.metadata?.citations?.length ? (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {m.metadata.citations.slice(0, 6).map((c: any, i: number) =>
                        c.url ? (
                          <a key={i} href={c.url} target="_blank" rel="noopener noreferrer" className="rounded-md border border-border px-1.5 py-0.5 text-xs text-primary hover:bg-secondary">
                            {c.label}
                          </a>
                        ) : (
                          <Badge key={i} tone="outline">
                            {c.type}: {String(c.label).slice(0, 40)}
                          </Badge>
                        ),
                      )}
                    </div>
                  ) : null}
                  {m.metadata?.routing ? (
                    <p className="mt-2 text-[0.7rem] text-muted-foreground">
                      Routed as “{m.metadata.routing.intent}” ·{" "}
                      {m.metadata.routing.executed_modules?.length
                        ? `ran ${m.metadata.routing.executed_modules.map((k: string) => MODULE_LABELS[k] ?? k).join(" + ")}`
                        : m.metadata.fallback
                          ? "provider fallback"
                          : m.metadata.used_saved_data
                            ? "answered from saved data"
                            : m.metadata.llm?.model
                              ? `answered by ${m.metadata.llm.model}`
                              : "direct response"}
                      {m.metadata.response_language ? ` · ${m.metadata.response_language}` : ""}
                      {m.metadata.latency_ms ? ` · ${m.metadata.latency_ms} ms` : ""}
                    </p>
                  ) : null}
                  <AssistantActions message={m} businessId={businessId} />
                  <div className="mt-2">
                    <ReadAloudButton
                      text={m.content}
                      autoTranslate={!m.metadata?.native_rendered}
                      businessId={businessId}
                      size="sm"
                      variant="ghost"
                      sectionKey="chat"
                    />
                  </div>
                </>
              ) : null}
            </div>
          </li>
        ))}
        {send.isPending ? (
          <li className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
            <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> Thinking with your saved context…
          </li>
        ) : null}
        <div ref={endRef} />
      </ol>
      <form
        className="flex items-end gap-2 border-t border-border bg-[#fbfaf7] p-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim()) send.mutate(text.trim());
        }}
      >
        <label htmlFor="chat-input" className="sr-only">
          Message
        </label>
        <Textarea
          id="chat-input"
          rows={2}
          maxLength={4000}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              if (text.trim()) send.mutate(text.trim());
            }
          }}
          placeholder="Ask about your plan, costs, licences, market…"
          className="min-h-12 resize-none"
          disabled={send.isPending}
        />
        <VoiceInput
          businessId={businessId}
          large={voiceMode}
          onConfirmed={(confirmedText) => {
            setText(confirmedText);
            send.mutate(confirmedText);
          }}
        />
        <Button type="submit" size="icon" aria-label="Send message" disabled={!text.trim() || send.isPending}>
          <Send />
        </Button>
      </form>
    </Card>
  );
}

export default function Chat() {
  const { business } = useBusinessContext();
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const conversations = useQuery({ queryKey: keys.conversations(business.id), queryFn: () => api<Conversation[]>(`/businesses/${business.id}/conversations/?kind=followup`) });
  const create = useMutation({
    mutationFn: () => api<Conversation>("/conversations/", { method: "POST", body: { business_id: business.id } }),
    onSuccess: (c) => {
      conversations.refetch();
      navigate(`/app/b/${business.id}/chat/${c.id}`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const activeId = conversationId ?? conversations.data?.[0]?.id;
  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Context-aware follow-ups"
        title="Ask GuidAI"
        description="Questions are routed to only the specialists they need, and answers cite the saved data they use."
        actions={
          <Button onClick={() => create.mutate()} disabled={create.isPending}>
            <Plus /> New conversation
          </Button>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[260px_minmax(0,1fr)]">
        <nav aria-label="Conversations" className="space-y-2">
          {conversations.isLoading ? (
            <LoadingBlock rows={2} />
          ) : conversations.data?.length ? (
            conversations.data.map((c) => (
              <Link
                key={c.id}
                to={`/app/b/${business.id}/chat/${c.id}`}
                className={cn("block rounded-xl border p-3 text-sm transition hover:border-primary/40", c.id === activeId ? "border-primary bg-[#f3f8ff]" : "border-border bg-card")}
                aria-current={c.id === activeId ? "page" : undefined}
              >
                <p className="truncate font-medium">{c.title || "New conversation"}</p>
                <p className="text-xs text-muted-foreground">
                  {c.message_count} messages · {relative(c.updated_at)}
                </p>
              </Link>
            ))
          ) : (
            <p className="text-sm text-muted-foreground">No conversations yet.</p>
          )}
        </nav>
        {activeId ? (
          <Thread key={activeId} conversationId={activeId} businessId={business.id} />
        ) : (
          <EmptyState icon={MessageSquare} title="Start a conversation" description="Ask what to do this week, about costs, licences or your market." action={<Button onClick={() => create.mutate()}>New conversation</Button>} />
        )}
      </div>
    </div>
  );
}
