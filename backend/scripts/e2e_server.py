"""Start an isolated GuidAI stack for end-to-end tests (cross-platform).

Resets a dedicated SQLite database, migrates, seeds the requirements library,
then runs the API server and the background worker until interrupted.
Demo mode is enabled so research results come from labelled fixtures.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
PORT = os.environ.get("GUIDAI_E2E_BACKEND_PORT", "8100")
DB_NAME = "e2e.sqlite3"

ENV = {
    **os.environ,
    "DJANGO_DEBUG": "true",
    "GUIDAI_SQLITE_PATH": DB_NAME,
    "GUIDAI_DEMO_MODE": "true",
    "GUIDAI_SEARCH_PROVIDER": "fixture",
    "GUIDAI_LLM_PROVIDER": "none",
    "GUIDAI_ENABLE_PAID_CALLS": "false",
    "GUIDAI_JOBS_EAGER": "false",
    "GUIDAI_WORKER_POLL_SECONDS": "0.3",
    "GUIDAI_ENABLE_SANDBOX_CONNECTOR": "true",
    "GUIDAI_THROTTLE_AUTH": "1000/min",
    "THROTTLE_AUTH_LOGIN": "1000/min",
    "THROTTLE_AUTH_REGISTER": "1000/min",
    "GUIDAI_THROTTLE_ANALYSIS": "1000/hour",
    "THROTTLE_ANALYSIS": "1000/min",
    "THROTTLE_SEARCH": "1000/min",
    "THROTTLE_FINANCIAL": "1000/min",
    "THROTTLE_REPORTS": "1000/min",
    "THROTTLE_EXPORTS": "1000/min",
    "THROTTLE_MENTOR": "1000/min",
    "THROTTLE_ADMIN": "1000/min",
    "THROTTLE_ADMIN_DASHBOARD": "1000/min",
    "THROTTLE_ADMIN_USERS": "1000/min",
    "THROTTLE_ADMIN_MENTORS": "1000/min",
    "THROTTLE_ADMIN_INVITATIONS": "1000/min",
    "THROTTLE_ADMIN_AUDIT": "1000/min",
    "THROTTLE_INVITATION_ACCEPT": "1000/min",
    "THROTTLE_AUDIT": "1000/min",
    "GUIDAI_THROTTLE_CHAT": "1000/hour",
    "GUIDAI_THROTTLE_IMPORT": "1000/hour",
    "GUIDAI_THROTTLE_EXPORT": "1000/hour",
    "GUIDAI_THROTTLE_VOICE_STT": "1000/hour",
    "GUIDAI_THROTTLE_VOICE_TTS": "1000/hour",
    "GUIDAI_THROTTLE_VOICE_TRANSLATE": "1000/hour",
    "GUIDAI_LOG_LEVEL": "WARNING",
    "PYTHONUNBUFFERED": "1",
}


def manage(*args: str) -> None:
    subprocess.run([sys.executable, "manage.py", *args], cwd=BACKEND, env=ENV, check=True)


def main() -> int:
    for suffix in ("", "-wal", "-shm"):
        path = BACKEND / f"{DB_NAME}{suffix}"
        if path.exists():
            path.unlink()
    manage("migrate", "--noinput", "-v", "0")
    manage("seed_library")
    manage("seed_demo")
    processes = [
        subprocess.Popen([sys.executable, "manage.py", "runserver", f"127.0.0.1:{PORT}", "--noreload"], cwd=BACKEND, env=ENV),
        subprocess.Popen([sys.executable, "manage.py", "run_worker"], cwd=BACKEND, env=ENV),
    ]

    def stop(*_):
        for proc in processes:
            if proc.poll() is None:
                proc.terminate()
        for proc in processes:
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        while all(proc.poll() is None for proc in processes):
            time.sleep(0.5)
    finally:
        stop()
    return 1


if __name__ == "__main__":
    sys.exit(main())
