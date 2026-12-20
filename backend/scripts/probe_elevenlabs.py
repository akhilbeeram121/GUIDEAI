from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from config.env import load_dotenv  # noqa: E402

load_dotenv(BASE_DIR / ".env", BASE_DIR.parent / ".env")
KEY = os.environ.get("GUIDAI_ELEVENLABS_API_KEY", "").strip()
if not KEY or KEY == "YOUR_ELEVENLABS_API_KEY":
    raise SystemExit("Set GUIDAI_ELEVENLABS_API_KEY in .env before running this script.")
HEADERS = {"xi-api-key": KEY}


def main() -> None:
    print("=== MODELS (supporting te/hi/en or turbo/v3/v4/flash) ===")
    r = httpx.get("https://api.elevenlabs.io/v1/models", headers=HEADERS, timeout=15)
    print("STATUS:", r.status_code)
    if r.status_code == 200:
        for m in r.json():
            langs = {language.get("language_id") for language in m.get("languages", [])}
            mid = m.get("model_id", "")
            if (
                "te" in langs
                or {"hi", "en"} <= langs
                or any(k in mid for k in ("turbo", "flash", "v3", "v4", "multilingual"))
            ):
                print(
                    f"{mid:32s} | tts={m.get('can_do_text_to_speech')} | "
                    f"te={'te' in langs} hi={'hi' in langs} en={'en' in langs} | "
                    f"langs={len(langs)} | {m.get('name')}"
                )
    else:
        print(r.text[:400])

    print("\n=== VOICES (v2) ===")
    rv = httpx.get("https://api.elevenlabs.io/v2/voices", headers=HEADERS, params={"page_size": 10}, timeout=15)
    print("STATUS:", rv.status_code)
    if rv.status_code == 200:
        voices = rv.json().get("voices", [])
        print("COUNT:", len(voices))
        for v in voices[:10]:
            print(f"{v.get('voice_id'):24s} | {str(v.get('name')):24s} | cat={v.get('category')} | labels={v.get('labels')}")
    else:
        print(rv.text[:400])

    print("\n=== SUBSCRIPTION ===")
    rs = httpx.get("https://api.elevenlabs.io/v1/user/subscription", headers=HEADERS, timeout=15)
    print("STATUS:", rs.status_code)
    if rs.status_code == 200:
        s = rs.json()
        print("tier:", s.get("tier"), "used:", s.get("character_count"), "/", s.get("character_limit"))
    else:
        print(rs.text[:300])


if __name__ == "__main__":
    main()
