"""Live integration verification for GuidAI Voice Assist (VoiceStudio + IndicTrans2).

Run from ``backend/`` with both VoiceStudio (127.0.0.1:3900) and IndicTrans2
(127.0.0.1:8100) running:

    .\\.venv\\Scripts\\python.exe scripts\\verify_voice_live.py

Creates a temporary test user/workspace/report inside the script, exercises
the real Django REST endpoints against the live local providers, prints
latency and accuracy details, and cleans up the temporary database records.
"""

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

from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402

from apps.accounts.models import User  # noqa: E402
from apps.businesses.models import BusinessProfile, Workspace  # noqa: E402
from apps.reports.models import BusinessReport  # noqa: E402


def main() -> int:
    print("=== GuidAI Voice Assist Live Verification ===\n")
    user = User.objects.create_user(
        email=f"voice-live-{int(time.time())}@example.com",
        password="TempPassword123!",
    )
    ws = Workspace.objects.create(owner=user, name="Kakinada Bakery", currency="INR", locale="en-IN")
    BusinessProfile.objects.get_or_create(workspace=ws)
    report = BusinessReport.objects.create(
        workspace=ws,
        version=1,
        status=BusinessReport.Status.COMPLETE,
        title="Kakinada Bakery Feasibility",
        sections={
            "market": {
                "findings": [
                    {
                        "statement": "Bakery demand in Kakinada grew 15% in 2026 with average spend ₹250.",
                        "label": "Verified fact",
                        "evidence_ids": ["EV-101"],
                        "url": "https://fssai.gov.in/report",
                    }
                ]
            },
            "financials": {
                "products": [
                    {"name": "Bread Loaf", "explanations": ["Break-even at 120 units per month with budget ₹1,50,000."]}
                ]
            },
            "requirements": {
                "requirements": [
                    {
                        "name": "FSSAI Registration",
                        "status": "mandatory_verified",
                        "status_label": "Mandatory",
                        "official_url": "https://fssai.gov.in",
                    }
                ]
            },
        },
        warnings=["Confirm rent estimate of ₹25,000 with landlord before 2026-12-31."],
        assumptions=["Operating 26 days per month."],
    )

    client = APIClient()
    client.force_authenticate(user=user)
    failures = 0

    try:
        # 1. Health, languages, voices
        for ep in ["/api/accessibility/health/", "/api/accessibility/languages/", "/api/accessibility/voices/"]:
            t0 = time.perf_counter()
            res = client.get(ep)
            ms = int((time.perf_counter() - t0) * 1000)
            ok = res.status_code == 200
            if not ok:
                failures += 1
            print(f"[{'PASS' if ok else 'FAIL'}] GET {ep} -> HTTP {res.status_code} ({ms} ms)")
            if ep.endswith("health/") and ok:
                d = res.json()["data"]
                print(f"       STT={d['stt']['available']} TTS={d['tts']['available']} Translation={d['translation']['available']}")
            elif ep.endswith("voices/") and ok:
                print(f"       voices={len(res.json()['data']['voices'])}")

        # 2. Translation tests (EN->TE, TE->EN, EN->HI, HI->EN) with token preservation
        cases = [
            (
                "EN->TE",
                "en-IN",
                "te-IN",
                "Kakinada Bakery budget is ₹1,50,000 with 15% growth, ref REQ-01 on 2026-12-19 at https://fssai.gov.in",
            ),
            (
                "TE->EN",
                "te-IN",
                "en-IN",
                "నేను కాకినాడలో ₹2,00,000 బడ్జెట్‌తో బేకరీ ప్రారంభించాలనుకుంటున్నాను.",
            ),
            (
                "EN->HI",
                "en-IN",
                "hi-IN",
                "Bakery budget is ₹1,50,000 with 12.5% margin at https://fssai.gov.in",
            ),
            (
                "HI->EN",
                "hi-IN",
                "en-IN",
                "मैं काकीनाडा में ₹2,00,000 के बजट के साथ बेकरी शुरू करना चाहता हूं।",
            ),
        ]
        print()
        for label, src, tgt, text in cases:
            t0 = time.perf_counter()
            res = client.post(
                "/api/accessibility/translate/",
                {"text": text, "source_language": src, "target_language": tgt},
                format="json",
            )
            ms = int((time.perf_counter() - t0) * 1000)
            if res.status_code == 200:
                d = res.json()["data"]
                ok = d["preserved_tokens_ok"] and bool(d["translated_text"])
                if not ok:
                    failures += 1
                print(f"[{'PASS' if ok else 'WARN'}] TRANSLATE {label} -> HTTP 200 ({ms} ms) preserved={d['preserved_tokens_ok']} missing={d['missing_tokens']}")
                print(f"       OUT: {d['translated_text']}")
            else:
                failures += 1
                print(f"[FAIL] TRANSLATE {label} -> HTTP {res.status_code} ({ms} ms): {res.content[:300]}")

        # 3. TTS synthesis (EN, TE, HI) + caching check
        print()
        samples = [
            ("en-IN", "Welcome to GuidAI Voice Assist. Your budget is ₹1,50,000."),
            ("te-IN", "కాకినాడలో బేకరీ ప్రారంభించడానికి మీకు స్వాగతం."),
            ("hi-IN", "काकीनाडा में बेकरी शुरू करने के लिए आपका स्वागत है।"),
        ]
        saved_wav: bytes | None = None
        for lang, text in samples:
            t0 = time.perf_counter()
            res = client.post(
                "/api/accessibility/speak/",
                {
                    "text": text,
                    "language": lang,
                    "voice": "default",
                    "response_format": "wav",
                    "business_id": str(ws.id),
                    "section_key": f"live-{lang}",
                },
                format="json",
            )
            ms = int((time.perf_counter() - t0) * 1000)
            ok = res.status_code == 200 and len(res.content) > 100
            if not ok:
                failures += 1
            print(f"[{'PASS' if ok else 'FAIL'}] SPEAK {lang} -> HTTP {res.status_code}, {len(res.content)} bytes, {ms} ms, cache={res.get('X-GuidAI-Cache-Hit')}")
            if lang == "en-IN" and ok:
                saved_wav = res.content
                # Verify cache hit
                t1 = time.perf_counter()
                res2 = client.post(
                    "/api/accessibility/speak/",
                    {
                        "text": text,
                        "language": lang,
                        "voice": "default",
                        "response_format": "wav",
                        "business_id": str(ws.id),
                        "section_key": f"live-{lang}",
                    },
                    format="json",
                )
                ms2 = int((time.perf_counter() - t1) * 1000)
                print(f"[{'PASS' if res2.get('X-GuidAI-Cache-Hit') == 'true' else 'FAIL'}] SPEAK CACHE HIT -> HTTP {res2.status_code}, {ms2} ms, cache={res2.get('X-GuidAI-Cache-Hit')}")

        # 4. STT round-trip using generated EN wav
        print()
        if saved_wav:
            t0 = time.perf_counter()
            upload = SimpleUploadedFile("en_check.wav", saved_wav, content_type="audio/wav")
            res = client.post(
                "/api/accessibility/transcribe/",
                {"audio": upload, "language": "en-IN", "business_id": str(ws.id)},
                format="multipart",
            )
            ms = int((time.perf_counter() - t0) * 1000)
            if res.status_code == 200:
                d = res.json()["data"]
                print(f"[PASS] TRANSCRIBE EN -> HTTP 200 ({ms} ms): '{d['original_transcript']}'")
            else:
                failures += 1
                print(f"[FAIL] TRANSCRIBE EN -> HTTP {res.status_code} ({ms} ms): {res.content[:300]}")

        # 5. Report translation (TE & HI) verifying original report unchanged
        print()
        for tgt in ("te-IN", "hi-IN"):
            t0 = time.perf_counter()
            res = client.post(
                f"/api/reports/{report.id}/translate/",
                {"target_language": tgt, "source_language": "en-IN"},
                format="json",
            )
            ms = int((time.perf_counter() - t0) * 1000)
            if res.status_code == 200:
                d = res.json()["data"]
                finding = d["sections"]["market"]["findings"][0]
                ok = (
                    finding["evidence_ids"] == ["EV-101"]
                    and finding["url"] == "https://fssai.gov.in/report"
                )
                if not ok:
                    failures += 1
                print(f"[{'PASS' if ok else 'FAIL'}] REPORT TRANSLATE {tgt} -> HTTP 200 ({ms} ms) status={d['validation_status']} untranslated={d['untranslated_fields']}")
                print(f"       TITLE: {d['title']}")
                print(f"       FINDING: {finding['statement']}")
            else:
                failures += 1
                print(f"[FAIL] REPORT TRANSLATE {tgt} -> HTTP {res.status_code} ({ms} ms): {res.content[:300]}")

        report.refresh_from_db()
        orig_ok = report.title == "Kakinada Bakery Feasibility"
        print(f"[{'PASS' if orig_ok else 'FAIL'}] ORIGINAL REPORT UNCHANGED -> '{report.title}'")
        if not orig_ok:
            failures += 1

        # 6. Report narration (summary in EN)
        t0 = time.perf_counter()
        res = client.post(
            f"/api/reports/{report.id}/narrate/",
            {"section": "summary", "language": "en-IN", "response_format": "wav"},
            format="json",
        )
        ms = int((time.perf_counter() - t0) * 1000)
        ok = res.status_code == 200 and len(res.content) > 100
        if not ok:
            failures += 1
        print(f"[{'PASS' if ok else 'FAIL'}] REPORT NARRATE summary en-IN -> HTTP {res.status_code}, {len(res.content)} bytes, {ms} ms")

    finally:
        # Clean up temporary records and cached audio files
        from apps.accessibility.models import AudioCacheEntry

        for entry in AudioCacheEntry.objects.filter(workspace=ws):
            p = Path(entry.file_path)
            if p.is_file():
                p.unlink(missing_ok=True)
        ws.delete()
        user.delete()

    print(f"\n=== Done. Failures: {failures} ===")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
