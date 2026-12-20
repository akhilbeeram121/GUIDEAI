"""Live verification of native multilingual LLM summaries & follow-ups (no IndicTrans2 needed)."""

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

from apps.accounts.models import User  # noqa: E402
from apps.businesses.models import BusinessProfile, Workspace  # noqa: E402
from apps.reports.models import BusinessReport  # noqa: E402


def main() -> int:
    u = User.objects.create_user(email=f"native-live-{int(time.time())}@example.com", password="TempPassword123!")
    ws = Workspace.objects.create(owner=u, name="Kakinada Bakery", currency="INR", locale="te-IN")
    BusinessProfile.objects.get_or_create(workspace=ws)
    report = BusinessReport.objects.create(
        workspace=ws,
        version=1,
        status=BusinessReport.Status.COMPLETE,
        title="Kakinada Bakery Feasibility Report",
        sections={
            "market": {"findings": [{"statement": "Demand grew 15% in 2026 with average spend ₹250."}]},
            "financials": {"products": [{"name": "Bread Loaf", "explanations": ["Estimated investment ₹1,50,000, rent ₹25,000, break-even at 120 units."]}]},
            "requirements": {"requirements": [{"name": "FSSAI Registration", "status_label": "Mandatory"}]},
        },
        warnings=["Confirm monthly rent of ₹25,000 with landlord."],
        assumptions=["Operating 26 days per month."],
    )
    client = APIClient()
    client.force_authenticate(user=u)
    failures = 0
    try:
        for lang in ("en-IN", "te-IN", "hi-IN"):
            t0 = time.perf_counter()
            r = client.post(f"/api/reports/{report.id}/summary/", {"language": lang}, format="json")
            ms = int((time.perf_counter() - t0) * 1000)
            d = r.json()["data"]
            ok = r.status_code == 200 and d["preserved_tokens_ok"]
            if not ok:
                failures += 1
            print(f"[{'PASS' if ok else 'FAIL'}] {lang} HTTP {r.status_code} ({ms} ms) provider={d['translation_provider']} model={d['translation_model']}")
            print("   TEXT:", d["summary_text"][:260])
    finally:
        ws.delete()
        u.delete()
    print(f"=== Done. Failures: {failures} ===")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
