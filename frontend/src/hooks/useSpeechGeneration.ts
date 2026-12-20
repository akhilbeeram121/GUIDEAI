import { useCallback, useEffect, useRef, useState } from "react";

import { readCookie } from "@/lib/api";

export type PlaybackState = "idle" | "loading" | "playing" | "paused" | "error";

async function ensureCsrfHeader(): Promise<Record<string, string>> {
  if (!readCookie("csrftoken")) {
    await fetch("/api/auth/csrf/", { credentials: "include" }).catch(() => undefined);
  }
  const token = readCookie("csrftoken");
  return token ? { "X-CSRFToken": token } : {};
}

/**
 * Split long responses on sentence boundaries so the first sentence starts playing
 * as soon as VoiceStudio returns it while remaining chunks generate sequentially.
 */
export function splitIntoSpeechChunks(text: string, firstMax = 160, maxChunk = 380): string[] {
  const cleaned = text.trim();
  if (!cleaned) return [];
  if (cleaned.length <= firstMax) return [cleaned];

  const sentences = cleaned.split(/(?<=[.!?।])\s+/).filter(Boolean);
  if (sentences.length <= 1) return [cleaned];

  const chunks: string[] = [];
  let current = "";
  for (const sentence of sentences) {
    const limit = chunks.length === 0 ? firstMax : maxChunk;
    if (!current) {
      current = sentence;
    } else if (current.length + 1 + sentence.length <= limit) {
      current = `${current} ${sentence}`;
    } else {
      chunks.push(current);
      current = sentence;
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

export function useSpeechGeneration() {
  const [state, setState] = useState<PlaybackState>("idle");
  const [error, setError] = useState<string | null>(null);
  const [speed, setSpeedState] = useState(1.0);
  const [provider, setProvider] = useState<string | null>(null);
  const [currentLabel, setCurrentLabel] = useState<string | null>(null);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const sessionIdRef = useRef(0);

  const cleanupUrl = useCallback(() => {
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
    }
  }, []);

  const stop = useCallback(() => {
    sessionIdRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.onended = null;
      audioRef.current.currentTime = 0;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setState("idle");
  }, []);

  const playBlobAndWait = useCallback(
    async (blob: Blob, label?: string): Promise<void> => {
      cleanupUrl();
      const url = URL.createObjectURL(blob);
      objectUrlRef.current = url;
      const audio = audioRef.current ?? new Audio();
      audioRef.current = audio;
      audio.src = url;
      audio.playbackRate = speed;
      if (label) setCurrentLabel(label);
      setState("playing");
      await new Promise<void>((resolve, reject) => {
        audio.onended = () => resolve();
        audio.onerror = () => reject(new Error("Could not play the generated audio."));
        void audio.play().catch(reject);
      });
    },
    [cleanupUrl, speed],
  );

  const fetchAudioBlob = useCallback(
    async (path: string, body: Record<string, unknown>, signal: AbortSignal): Promise<Blob> => {
      const csrf = await ensureCsrfHeader();
      const response = await fetch(`/api${path}`, {
        method: "POST",
        credentials: "include",
        signal,
        headers: { "Content-Type": "application/json", ...csrf },
        body: JSON.stringify({ ...body, speed }),
      });
      if (!response.ok) {
        let message = `Speech generation failed (HTTP ${response.status}).`;
        try {
          const payload = await response.json();
          message = payload?.errors?.[0]?.message ?? message;
        } catch {
          /* ignore */
        }
        throw new Error(message);
      }
      setProvider(response.headers.get("X-GuidAI-Voice-Provider") ?? "voicestudio");
      const blob = await response.blob();
      if (!blob.size) throw new Error("VoiceStudio returned empty audio.");
      return blob;
    },
    [speed],
  );

  const fetchAndPlay = useCallback(
    async (path: string, body: Record<string, unknown>, label?: string): Promise<boolean> => {
      stop();
      const mySession = sessionIdRef.current;
      setError(null);
      setState("loading");
      const controller = new AbortController();
      abortRef.current = controller;
      try {
        const blob = await fetchAudioBlob(path, body, controller.signal);
        if (sessionIdRef.current !== mySession) return false;
        await playBlobAndWait(blob, label);
        if (sessionIdRef.current === mySession) setState("idle");
        return true;
      } catch (err) {
        if ((err as Error)?.name === "AbortError" || sessionIdRef.current !== mySession) {
          return false;
        }
        setError((err as Error)?.message || "Could not reach VoiceStudio.");
        setState("error");
        return false;
      }
    },
    [fetchAudioBlob, playBlobAndWait, stop],
  );

  const speakText = useCallback(
    async (
      text: string,
      options: { language?: string; voice?: string; businessId?: string; sectionKey?: string; label?: string } = {},
    ): Promise<boolean> => {
      const chunks = splitIntoSpeechChunks(text);
      if (!chunks.length) return false;
      if (chunks.length === 1) {
        return fetchAndPlay(
          "/accessibility/speak/",
          {
            text: chunks[0],
            language: options.language ?? "en-IN",
            voice: options.voice ?? "default",
            response_format: "mp3",
            business_id: options.businessId ?? null,
            section_key: options.sectionKey ?? "custom",
          },
          options.label,
        );
      }

      stop();
      const mySession = sessionIdRef.current;
      setError(null);
      setState("loading");
      const controller = new AbortController();
      abortRef.current = controller;

      const makeReq = (chunk: string, idx: number) =>
        fetchAudioBlob(
          "/accessibility/speak/",
          {
            text: chunk,
            language: options.language ?? "en-IN",
            voice: options.voice ?? "default",
            response_format: "mp3",
            business_id: options.businessId ?? null,
            section_key: `${options.sectionKey ?? "custom"}-p${idx}`,
          },
          controller.signal,
        );

      try {
        // Prioritize first chunk; start playing immediately while prefetching next chunk.
        let nextPromise: Promise<Blob> | null = makeReq(chunks[0], 0);
        for (let i = 0; i < chunks.length; i += 1) {
          const currentPromise = nextPromise!;
          const blob = await currentPromise;
          if (sessionIdRef.current !== mySession) return false;
          nextPromise = i + 1 < chunks.length ? makeReq(chunks[i + 1], i + 1) : null;
          await playBlobAndWait(blob, options.label);
          if (sessionIdRef.current !== mySession) return false;
        }
        setState("idle");
        return true;
      } catch (err) {
        if ((err as Error)?.name === "AbortError" || sessionIdRef.current !== mySession) {
          return false;
        }
        setError((err as Error)?.message || "Could not reach VoiceStudio.");
        setState("error");
        return false;
      }
    },
    [fetchAndPlay, fetchAudioBlob, playBlobAndWait, stop],
  );

  const narrateReport = useCallback(
    (reportId: string, options: { section: string; language?: string; voice?: string; label?: string }) =>
      fetchAndPlay(
        `/reports/${reportId}/narrate/`,
        {
          section: options.section,
          language: options.language ?? "en-IN",
          voice: options.voice ?? "default",
          response_format: "mp3",
        },
        options.label,
      ),
    [fetchAndPlay],
  );

  const pause = useCallback(() => {
    if (audioRef.current && !audioRef.current.paused) {
      audioRef.current.pause();
      setState("paused");
    }
  }, []);

  const resume = useCallback(() => {
    if (audioRef.current && audioRef.current.paused && audioRef.current.src) {
      void audioRef.current.play();
      setState("playing");
    }
  }, []);

  const replay = useCallback(() => {
    if (audioRef.current && audioRef.current.src) {
      audioRef.current.currentTime = 0;
      void audioRef.current.play();
      setState("playing");
    }
  }, []);

  const setSpeed = useCallback((next: number) => {
    const clamped = Math.max(0.5, Math.min(2.0, next));
    setSpeedState(clamped);
    if (audioRef.current) audioRef.current.playbackRate = clamped;
  }, []);

  useEffect(() => {
    return () => {
      sessionIdRef.current += 1;
      abortRef.current?.abort();
      if (audioRef.current) audioRef.current.pause();
      cleanupUrl();
    };
  }, [cleanupUrl]);

  return {
    state,
    error,
    speed,
    provider,
    currentLabel,
    speakText,
    narrateReport,
    pause,
    resume,
    stop,
    replay,
    setSpeed,
    clearError: () => setError(null),
  };
}
