"""Live 12-question conversational test against FollowupService with NO confirmed profile."""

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

QUESTIONS = [
    "What is your name?",
    "నీ పేరు ఏంటి?",
    "నువ్వు నాకు ఎలా సహాయం చేయగలవు?",
    "Cafe business start చేయడంలో help చేస్తావా?",
    "నా దగ్గర 10 లక్షల budget ఉంది.",
    "కాకినాడలో ఎక్కడ పెట్టడం మంచిది?",
    "దానికి ఎంత investment అవసరం?",
    "Explain it in English.",
    "మళ్ళీ తెలుగులో చెప్పు.",
    "నువ్వు చెప్పిందే మళ్ళీ చెప్తున్నావ్.",
    "What licences are required for my cafe?",
    "क्या आप मेरी मदद कर सकते हैं?",
]


def main() -> int:
    u = User.objects.create_user(email=f"chat12-{int(time.time())}@example.com", password="TempPassword123!")
    ws = Workspace.objects.create(owner=u, name="My Cafe Idea", currency="INR", locale="te-IN")
    BusinessProfile.objects.get_or_create(workspace=ws)
    conv = Conversation.objects.create(workspace=ws, kind=Conversation.Kind.FOLLOWUP, title="12-Question Live Test")
    svc = FollowupService(conv, u)

    seen_replies: set[str] = set()
    failures = 0
    try:
        for i, q in enumerate(QUESTIONS, 1):
            t0 = time.perf_counter()
            res = svc.respond(q)
            ms = int((time.perf_counter() - t0) * 1000)
            msg = res["assistant_message"]
            meta = msg["metadata"]
            text = msg["content"].strip()
            duplicate = text in seen_replies
            is_static = "does not have a confirmed profile yet" in text
            if duplicate or is_static:
                failures += 1
            seen_replies.add(text)
            print(
                f"{i:2d}. [{ms:4d} ms] intent={meta['routing']['intent']} "
                f"lang={meta.get('response_language')} used_saved={meta.get('used_saved_data')} "
                f"fallback={meta.get('fallback')} llm={(meta.get('llm') or {}).get('model')}"
            )
            print(f"    Q: {q}")
            print(f"    A: {text[:240]}")
            print()
    finally:
        ws.delete()
        u.delete()

    print(f"=== Unique replies: {len(seen_replies)}/{len(QUESTIONS)} | Failures: {failures} ===")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
