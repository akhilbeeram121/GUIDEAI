"""Side-by-side live comparison: ElevenLabs (eleven_v4_turbo) vs VoiceStudio (omnivoice)."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from apps.accessibility.providers import get_stt_provider, get_tts_provider  # noqa: E402
from apps.accessibility.providers.voicestudio import VoiceStudioProvider  # noqa: E402
from apps.accessibility.services import normalize_text_for_speech  # noqa: E402


def main() -> int:
    el = get_tts_provider("elevenlabs")
    vs = VoiceStudioProvider()
    stt = get_stt_provider()

    print("=== Provider Health ===")
    print("STT :", stt.health().as_dict())
    print("TTS (active):", el.health().as_dict())
    print("TTS (fallback):", vs.health().as_dict())

    before_used = el.health().extra.get("characters_used", 0)
    samples = [
        ("en-IN", "Great choice! Your bakery budget is ₹1,50,000."),
        ("te-IN", "సరే! మీ బేకరీ బడ్జెట్ ₹1,50,000. ఏ ప్రాంతంలో ప్రారంభించాలి?"),
        ("hi-IN", "ठीक है! आपका बेकरी बजट ₹1,50,000 है।"),
    ]
    print("\n=== Live Comparison (Identical Sentences) ===")
    for lang, raw in samples:
        spoken = normalize_text_for_speech(raw, lang)
        t0 = time.perf_counter()
        el_res = el.synthesize(text=spoken, language=lang, response_format="mp3")
        el_ms = int((time.perf_counter() - t0) * 1000)

        t1 = time.perf_counter()
        vs_res = vs.synthesize(text=spoken, language=lang, response_format="wav")
        vs_ms = int((time.perf_counter() - t1) * 1000)

        print(f"[{lang}] chars={len(spoken)} | text='{spoken}'")
        print(f"   ElevenLabs ({el_res.model}): {el_ms:6d} ms | {len(el_res.audio_bytes):7d} bytes | {el_res.content_type}")
        print(f"   VoiceStudio ({vs_res.model}): {vs_ms:6d} ms | {len(vs_res.audio_bytes):7d} bytes | {vs_res.content_type}")

    after = el.health().extra
    after_used = after.get("characters_used", 0)
    print(f"\n=== ElevenLabs Free Quota Used By Benchmark ===")
    print(f"Before: {before_used} | After: {after_used} | Delta: {after_used - before_used} chars | Remaining: {after.get('characters_remaining')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
