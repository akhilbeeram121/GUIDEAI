from __future__ import annotations

import os
import signal
import socket
import time

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.jobs.queue import process_available, recover_stale_jobs
from apps.jobs.registry import registered_kinds


class Command(BaseCommand):
    help = "Run the GuidAI background worker (database-backed queue)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Process all available jobs once and exit.")
        parser.add_argument("--poll", type=float, default=None, help="Polling interval in seconds.")

    def handle(self, *args, **options):
        worker_id = f"{socket.gethostname()}:{os.getpid()}"
        poll = options["poll"] or settings.GUIDAI["JOBS"]["POLL_SECONDS"]
        recovered = recover_stale_jobs()
        if recovered:
            self.stdout.write(self.style.WARNING(f"Recovered {recovered} stale job(s)."))
        if options["once"]:
            count = process_available(worker_id)
            self.stdout.write(self.style.SUCCESS(f"Processed {count} job(s)."))
            return

        self.stdout.write(self.style.SUCCESS(f"GuidAI worker {worker_id} started. Handlers: {', '.join(registered_kinds())}"))
        running = True

        def _stop(*_):
            nonlocal running
            running = False

        signal.signal(signal.SIGINT, _stop)
        signal.signal(signal.SIGTERM, _stop)
        while running:
            close_old_connections()
            try:
                processed = process_available(worker_id, limit=20)
            except Exception as exc:  # noqa: BLE001 - keep the worker alive on transient DB errors
                self.stderr.write(f"Worker loop error: {exc}")
                processed = 0
            finally:
                close_old_connections()
            if not processed:
                time.sleep(poll)
        self.stdout.write("GuidAI worker stopped.")
