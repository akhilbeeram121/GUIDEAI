"""Live verification of natural multilingual conversation across all 7 styles (ZERO IndicTrans2)."""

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

from apps.accounts.models import User  # noqa: E402
from apps.businesses.models import BusinessProfile, Workspace  # noqa: E402
from apps.conversations.followup import FollowupService  # noqa: E402
from apps.conversations.models import Conversation  # noqa: E402
from apps.conversations.onboarding import handle_turn, start_onboarding  # noqa: E402


def main() -> int:
    u = User.objects.create_user(email=f"conv-live-{int(time.time())}@example.com", password="TempPassword123!")
    ws = Workspace.objects.create(owner=u, name="Kakinada Bakery", currency="INR", locale="en-IN")
    BusinessProfile.objects.get_or_create(workspace=ws)
    try:
        print("=== LIVE ONBOARDING (Natural Register + Script Matching, ZERO IndicTrans2) ===\n")
        ob_conv = start_onboarding(ws)
        for label, text in [
            ("Native Telugu", "నేను కాకినాడలో బేకరీ పెట్టాలనుకుంటున్నాను."),
            ("Romanized Telugu", "Nenu Kakinada lo bakery start cheddam anukuntunna. Na budget 5 lakhs."),
            ("Romanized Hindi", "Mujhe bakery business start karna hai."),
            ("English", "I want to start a bakery."),
        ]:
            t0 = time.perf_counter()
            res = handle_turn(ob_conv, u, content=text)
            ms = int((time.perf_counter() - t0) * 1000)
            msg = res["assistant_message"]
            meta = msg["metadata"]
            print(
                f"[{label}] ({ms} ms) detected={meta.get('detected_language')} "
                f"resp_lang={meta.get('response_language')} romanized={meta.get('romanized')} "
                f"native={meta.get('native_rendered')}"
            )
            print("   IN :", text)
            print("   OUT:", msg["content"])
            print()

        print("=== LIVE FOLLOW-UP CHAT (Code-Switching + Language Switching) ===\n")
        chat_conv = Conversation.objects.create(workspace=ws, kind=Conversation.Kind.FOLLOWUP, title="Live Multilingual")
        svc = FollowupService(chat_conv, u)
        for label, text in [
            ("Native Hindi", "मुझे काकीनाडा में बेकरी शुरू करनी है।"),
            ("HI-EN Mixed", "Mera budget 150000 hai, marketing kaise karein?"),
            ("TE-EN Mixed", "Na bakery ki FSSAI license kavala?"),
        ]:
            t0 = time.perf_counter()
            res = svc.respond(text)
            ms = int((time.perf_counter() - t0) * 1000)
            msg = res["assistant_message"]
            meta = msg["metadata"]
            print(
                f"[{label}] ({ms} ms) detected={meta.get('detected_language')} "
                f"resp_lang={meta.get('response_language')} romanized={meta.get('romanized')} "
                f"native={meta.get('native_rendered')}"
            )
            print("   IN :", text)
            print("   OUT:", msg["content"])
            print()

        ws.profile.refresh_from_db()
        print("Extracted canonical profile facts keys:", sorted(ws.profile.facts.keys()))
    finally:
        ws.delete()
        u.delete()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
