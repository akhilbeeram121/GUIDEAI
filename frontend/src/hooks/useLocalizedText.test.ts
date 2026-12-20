import { afterEach, describe, expect, it, vi } from "vitest";

import { clearTranslationCache, translateCached } from "@/hooks/useLocalizedText";

afterEach(() => {
  clearTranslationCache();
  vi.restoreAllMocks();
});

describe("translateCached response localization pipeline", () => {
  it("bypasses translation API for English locales", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const out = await translateCached("Hello business owner", "en-IN");
    expect(out).toBe("Hello business owner");
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("translates Telugu once and serves repeat calls from cache", async () => {
    document.cookie = "csrftoken=test-token";
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          request_id: "r1",
          status: "success",
          data: {
            original_text: "What business do you want to start?",
            translated_text: "మీరు ఏ వ్యాపారాన్ని ప్రారంభించాలనుకుంటున్నారు?",
            source_language: "en-IN",
            target_language: "te-IN",
            provider: "indictrans2",
            model: "indictrans2-en-indic-dist-200M",
            preserved_tokens_ok: true,
            missing_tokens: [],
          },
          warnings: [],
          errors: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const first = await translateCached("What business do you want to start?", "te-IN");
    const second = await translateCached("What business do you want to start?", "te-IN");
    expect(first).toBe("మీరు ఏ వ్యాపారాన్ని ప్రారంభించాలనుకుంటున్నారు?");
    expect(second).toBe(first);
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it("throws instead of silently returning English when preserved tokens fail", async () => {
    document.cookie = "csrftoken=test-token";
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          request_id: "r2",
          status: "success",
          data: {
            original_text: "Budget ₹1,50,000",
            translated_text: "బడ్జెట్",
            source_language: "en-IN",
            target_language: "hi-IN",
            provider: "indictrans2",
            model: "test",
            preserved_tokens_ok: false,
            missing_tokens: ["₹1,50,000"],
          },
          warnings: [],
          errors: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    await expect(translateCached("Budget ₹1,50,000", "hi-IN")).rejects.toThrow(/preserve all numbers/i);
  });

  it("skips translation when text is already in target Telugu or Hindi script", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const te = "మీ బేకరీ వ్యాపారం కోసం ఎంత పెట్టుబడి పెట్టాలనుకుంటున్నారు?";
    const hi = "आप अपने बेकरी व्यवसाय में कितना निवेश करना चाहते हैं?";
    expect(await translateCached(te, "te-IN")).toBe(te);
    expect(await translateCached(hi, "hi-IN")).toBe(hi);
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});
