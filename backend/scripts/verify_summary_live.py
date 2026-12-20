"""Live benchmark for AI Business Summary - Generate & Listen.

Exercises real Gemini LLM + IndicTrans2 v2.0.0 + VoiceStudio v0.6.1 against a
temporary BusinessReport, prints latency & compression metrics, and cleans up.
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

from rest_framework.test import APIClient  # noqa: E402

from apps.accessibility.models import AudioCacheEntry  # noqa: E402
from apps.accounts.models import User  # noqa: E402
from apps.businesses.models import BusinessProfile, Workspace  # noqa: E402
from apps.reports.models import BusinessReport  # noqa: E402


def main() -> int:
    u = User.objects.create_user(email=f"sum-live-{int(time.time())}@example.com", password="TempPassword123!")
    ws = Workspace.objects.create(owner=u, name="Kakinada Bakery", currency="INR", locale="te-IN")
    BusinessProfile.objects.get_or_create(workspace=ws)
    report = BusinessReport.objects.create(
        workspace=ws,
        version=1,
        status=BusinessReport.Status.COMPLETE,
        title="Kakinada Bakery Feasibility Report",
        sections={
            "market": {
                "findings": [
                    {
                        "statement": "Local bakery demand in Kakinada grew 15% in 2026 with average customer spend of ₹250.",
                        "label": "Verified fact",
                        "evidence_ids": ["EV-101"],
                        "url": "https://fssai.gov.in/report",
                    }
                ]
            },
            "competitors": {
                "competitors": [
                    {"name": "Surya Bakers", "description": "Popular neighborhood bakery charging ₹40 per loaf with strong evening footfall."},
                    {"name": "Annapurna Sweets", "description": "Focuses on traditional sweets and occasion cakes."},
                ]
            },
            "financials": {
                "products": [
                    {
                        "name": "Bread Loaf",
                        "explanations": [
                            "Estimated initial investment ₹1,50,000.",
                            "Selling price ₹40 and variable cost ₹20 give contribution ₹20 per loaf.",
                            "Break-even at 120 units per month assuming fixed rent ₹25,000.",
                        ],
                    }
                ]
            },
            "requirements": {
                "requirements": [
                    {"name": "FSSAI Registration", "status": "mandatory_verified", "status_label": "Mandatory", "official_url": "https://fssai.gov.in"},
                    {"name": "GST Registration", "status": "needs_confirmation", "status_label": "Needs confirmation", "official_url": "https://gst.gov.in"},
                ]
            },
            "roadmap": {
                "phases": [
                    {"title": "Days 1-30", "description": "Confirm shop lease, apply for FSSAI Registration, and finalize suppliers."}
                ]
            },
        },
        warnings=[
            "Confirm monthly rent estimate of ₹25,000 with the landlord before signing.",
            "Verify GST registration threshold with a local accountant.",
        ],
        assumptions=["Operating 26 days per month."],
    )
    client = APIClient()
    client.force_authenticate(user=u)
    failures = 0

    try:
        print("=== 1. Generate EN Summary (Real Gemini LLM) ===")
        t0 = time.perf_counter()
        r1 = client.post(f"/api/reports/{report.id}/summary/", {"language": "en-IN"}, format="json")
        en_ms = int((time.perf_counter() - t0) * 1000)
        print(f"HTTP {r1.status_code} ({en_ms} ms)")
        if r1.status_code == 200:
            d = r1.json()["data"]
            print(f"words={d['word_count']} report_chars={d['report_char_count']} summary_chars={d['summary_char_count']} reduction={d['reduction_percent']}% llm_ms={d['generation_ms']}")
            print("EN SUMMARY:", d["summary_text"])
        else:
            failures += 1
            print(r1.content[:500])

        print("\n=== 2. Translate ONLY Summary to Telugu (Real IndicTrans2 v2.0.0) ===")
        t0 = time.perf_counter()
        r2 = client.post(f"/api/reports/{report.id}/summary/", {"language": "te-IN"}, format="json")
        te_ms = int((time.perf_counter() - t0) * 1000)
        print(f"HTTP {r2.status_code} ({te_ms} ms)")
        if r2.status_code == 200:
            d2 = r2.json()["data"]
            print(f"summary_cached={d2['summary_cached']} translation_cached={d2['translation_cached']} tr_ms={d2['translation_ms']} preserved={d2['preserved_tokens_ok']}")
            print("TE SUMMARY:", d2["summary_text"])
            if not d2["preserved_tokens_ok"]:
                print("WARNING translation_error:", d2["translation_error"], "missing:", d2["missing_tokens"])
        else:
            failures += 1
            print(r2.content[:500])

        print("\n=== 3. Repeat Telugu Summary (Full Cache Hit) ===")
        t0 = time.perf_counter()
        r3 = client.post(f"/api/reports/{report.id}/summary/", {"language": "te-IN"}, format="json")
        ms3 = int((time.perf_counter() - t0) * 1000)
        d3 = r3.json()["data"]
        print(f"HTTP {r3.status_code} ({ms3} ms) summary_cached={d3['summary_cached']} translation_cached={d3['translation_cached']}")

        print("\n=== 4. Translate ONLY Summary to Hindi (Real IndicTrans2 v2.0.0) ===")
        t0 = time.perf_counter()
        r4 = client.post(f"/api/reports/{report.id}/summary/", {"language": "hi-IN"}, format="json")
        hi_ms = int((time.perf_counter() - t0) * 1000)
        d4 = r4.json()["data"]
        print(f"HTTP {r4.status_code} ({hi_ms} ms) preserved={d4['preserved_tokens_ok']}")
        print("HI SUMMARY:", d4["summary_text"][:300])

        print("\n=== 5. Narrate Telugu Summary (Real VoiceStudio) ===")
        t0 = time.perf_counter()
        n1 = client.post(f"/api/reports/{report.id}/summary/narrate/", {"language": "te-IN", "response_format": "wav"}, format="json")
        n1_ms = int((time.perf_counter() - t0) * 1000)
        print(f"HTTP {n1.status_code} ({n1_ms} ms) {len(n1.content)} bytes cache={n1.get('X-GuidAI-Cache-Hit')} translated={n1.get('X-GuidAI-Translated')}")
        if n1.status_code != 200:
            failures += 1
            print(n1.content[:300])

        print("\n=== 6. Repeat Telugu Summary Narration (Audio Cache Hit) ===")
        t0 = time.perf_counter()
        n2 = client.post(f"/api/reports/{report.id}/summary/narrate/", {"language": "te-IN", "response_format": "wav"}, format="json")
        n2_ms = int((time.perf_counter() - t0) * 1000)
        print(f"HTTP {n2.status_code} ({n2_ms} ms) {len(n2.content)} bytes cache={n2.get('X-GuidAI-Cache-Hit')}")

        report.refresh_from_db()
        print(f"\nOriginal report unchanged: '{report.title}'")
    finally:
        for entry in AudioCacheEntry.objects.filter(workspace=ws):
            Path(entry.file_path).unlink(missing_ok=True)
        ws.delete()
        u.delete()

    print(f"=== Done. Failures: {failures} ===")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
