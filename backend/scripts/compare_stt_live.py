"""Live comparison: ElevenLabs Scribe v2 vs VoiceStudio Faster-Whisper Turbo on TE, TE-EN, HI, EN."""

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
    el_tts = get_tts_provider("elevenlabs")
    el_stt = get_stt_provider("elevenlabs")
    vs_stt = VoiceStudioProvider()

    before = el_tts.health().extra
    before_used = before.get("characters_used", 0)

    cases = [
        ("te-IN", "నేను కాకినాడలో ₹5,00,000 బడ్జెట్‌తో బేకరీ ప్రారంభించాలనుకుంటున్నాను."),
        ("te-IN", "నా bakery కి FSSAI registration మరియు GST అవసరమా?"),
        ("hi-IN", "मैं काकीनाडा में ₹1,50,000 के बजट के साथ बेकरी शुरू करना चाहता हूं।"),
        ("en-IN", "I want to open a bakery in Kakinada with a budget of ₹5,00,000 and check FSSAI rules."),
    ]

    print("=== Live STT Comparison: ElevenLabs Scribe v2 vs VoiceStudio Whisper ===")
    print("(Synthesized test clips via ElevenLabs eleven_v4_turbo — human mic validation still recommended)\n")
    for lang, original in cases:
        spoken = normalize_text_for_speech(original, lang)
        clip = el_tts.synthesize(text=spoken, language=lang, response_format="mp3")

        t0 = time.perf_counter()
        s_el = el_stt.transcribe(audio_bytes=clip.audio_bytes, filename="clip.mp3", content_type="audio/mpeg", language=lang)
        el_ms = int((time.perf_counter() - t0) * 1000)

        t1 = time.perf_counter()
        s_vs = vs_stt.transcribe(audio_bytes=clip.audio_bytes, filename="clip.mp3", content_type="audio/mpeg", language=lang)
        vs_ms = int((time.perf_counter() - t1) * 1000)

        print(f"[{lang}] REF: {spoken}")
        print(f"   Scribe v2   ({el_ms:5d} ms, lang={s_el.language}): {s_el.text}")
        print(f"   VoiceStudio ({vs_ms:5d} ms, lang={s_vs.language}): {s_vs.text}")
        print()

    after = el_tts.health().extra
    after_used = after.get("characters_used", 0)
    print(f"ElevenLabs Quota: {before_used} -> {after_used} (delta={after_used - before_used}) | Remaining: {after.get('characters_remaining')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
