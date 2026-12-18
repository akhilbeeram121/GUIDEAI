from __future__ import annotations

import signal
import time
from datetime import datetime

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from apps.notifications.scheduler import dispatch_due


class Command(BaseCommand):
    help = "Run the GuidAI reminder scheduler (in-app reminders, stale requirement checks)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Run one scheduling pass and exit.")
        parser.add_argument("--now", help="ISO datetime to treat as now (testing only), e.g. 2026-12-20T03:30:00+00:00")
        parser.add_argument("--interval", type=int, default=None, help="Seconds between passes.")

    def handle(self, *args, **options):
        now = None
        if options.get("now"):
            try:
                now = datetime.fromisoformat(options["now"])
            except ValueError as exc:
                raise CommandError("--now must be an ISO datetime with offset") from exc
            if now.tzinfo is None:
                raise CommandError("--now must include a UTC offset")
        if options["once"] or now is not None:
            result = dispatch_due(now)
            self.stdout.write(self.style.SUCCESS(f"Scheduler pass: {result}"))
            return
        interval = options["interval"] or settings.GUIDAI["SCHEDULER"]["INTERVAL_SECONDS"]
        running = True

        def _stop(*_):
            nonlocal running
            running = False

        signal.signal(signal.SIGINT, _stop)
        signal.signal(signal.SIGTERM, _stop)
        self.stdout.write(self.style.SUCCESS(f"GuidAI scheduler started (every {interval}s)."))
        while running:
            close_old_connections()
            try:
                result = dispatch_due()
                if result["created"]:
                    self.stdout.write(f"Created {result['created']} notification(s).")
            except Exception as exc:  # noqa: BLE001 - keep the scheduler alive
                self.stderr.write(f"Scheduler error: {exc}")
            for _ in range(interval):
                if not running:
                    break
                time.sleep(1)
        self.stdout.write("GuidAI scheduler stopped.")
