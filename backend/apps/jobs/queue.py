"""Minimal database-backed job queue.

Claiming uses a conditional UPDATE (``status=queued`` → ``running``) so that it is
race-safe on both SQLite and PostgreSQL without row-lock features.
"""

from __future__ import annotations

import logging
import traceback
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import close_old_connections
from django.db.models import F
from django.utils import timezone

from apps.jobs.models import BackgroundJob
from apps.jobs.registry import get_handler

logger = logging.getLogger("guidai.jobs")


def _eager() -> bool:
    return bool(settings.GUIDAI["JOBS"]["EAGER"])


def enqueue(
    kind: str,
    payload: dict[str, Any] | None = None,
    *,
    run_after=None,
    priority: int = 100,
    max_attempts: int = 1,
    dedupe_key: str | None = None,
) -> BackgroundJob:
    if dedupe_key:
        job, created = BackgroundJob.objects.get_or_create(
            dedupe_key=dedupe_key,
            defaults={
                "kind": kind,
                "payload": payload or {},
                "run_after": run_after or timezone.now(),
                "priority": priority,
                "max_attempts": max_attempts,
            },
        )
        if not created:
            return job
    else:
        job = BackgroundJob.objects.create(
            kind=kind,
            payload=payload or {},
            run_after=run_after or timezone.now(),
            priority=priority,
            max_attempts=max_attempts,
        )
    if _eager():
        claimed = BackgroundJob.objects.filter(id=job.id, status=BackgroundJob.Status.QUEUED).update(
            status=BackgroundJob.Status.RUNNING, locked_at=timezone.now(), locked_by="eager", attempts=F("attempts") + 1
        )
        if claimed:
            job.refresh_from_db()
            run_job(job)
            job.refresh_from_db()
    return job


def claim_next(worker_id: str) -> BackgroundJob | None:
    now = timezone.now()
    candidate_ids = list(
        BackgroundJob.objects.filter(status=BackgroundJob.Status.QUEUED, run_after__lte=now)
        .order_by("priority", "created_at")
        .values_list("id", flat=True)[:10]
    )
    for job_id in candidate_ids:
        updated = BackgroundJob.objects.filter(id=job_id, status=BackgroundJob.Status.QUEUED).update(
            status=BackgroundJob.Status.RUNNING, locked_at=now, locked_by=worker_id, attempts=F("attempts") + 1
        )
        if updated:
            return BackgroundJob.objects.get(id=job_id)
    return None


def run_job(job: BackgroundJob) -> None:
    handler = get_handler(job.kind)
    if handler is None:
        job.status = BackgroundJob.Status.FAILED
        job.last_error = f"No handler registered for job kind '{job.kind}'."
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "last_error", "finished_at", "updated_at"])
        logger.error("No handler for job %s (%s)", job.id, job.kind)
        return
    try:
        handler(job.payload, job=job)
    except Exception as exc:  # noqa: BLE001 - the worker must survive handler errors
        logger.exception("Job %s (%s) failed", job.id, job.kind)
        job.last_error = "".join(traceback.format_exception_only(type(exc), exc)).strip()[:4000]
        if job.attempts < job.max_attempts:
            job.status = BackgroundJob.Status.QUEUED
            job.run_after = timezone.now() + timedelta(seconds=min(60, 5 * job.attempts))
            job.locked_at = None
            job.locked_by = ""
        else:
            job.status = BackgroundJob.Status.FAILED
            job.finished_at = timezone.now()
            if job.kind == "analysis.execute" and job.payload.get("run_id"):
                try:
                    from apps.agents.models import AnalysisRun, ExecutionStatus

                    AnalysisRun.objects.filter(id=job.payload["run_id"], status__in=[ExecutionStatus.QUEUED, ExecutionStatus.RUNNING]).update(
                        status=ExecutionStatus.FAILED, finished_at=job.finished_at
                    )
                except Exception:  # noqa: BLE001 - never crash worker cleanup
                    logger.exception("Failed to mark AnalysisRun %s as failed", job.payload.get("run_id"))
        job.save(update_fields=["status", "last_error", "run_after", "locked_at", "locked_by", "finished_at", "updated_at"])
        return
    job.status = BackgroundJob.Status.SUCCEEDED
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "finished_at", "updated_at"])


def recover_stale_jobs(stale_after_seconds: int | None = None) -> int:
    stale_after_seconds = stale_after_seconds or settings.GUIDAI["JOBS"]["STALE_LOCK_SECONDS"]
    cutoff = timezone.now() - timedelta(seconds=stale_after_seconds)
    stale = BackgroundJob.objects.filter(status=BackgroundJob.Status.RUNNING, locked_at__lt=cutoff)
    count = 0
    for job in stale:
        if job.attempts < job.max_attempts:
            job.status = BackgroundJob.Status.QUEUED
        else:
            job.status = BackgroundJob.Status.FAILED
            job.finished_at = timezone.now()
            if job.kind == "analysis.execute" and job.payload.get("run_id"):
                try:
                    from apps.agents.models import AnalysisRun, ExecutionStatus

                    AnalysisRun.objects.filter(id=job.payload["run_id"], status__in=[ExecutionStatus.QUEUED, ExecutionStatus.RUNNING]).update(
                        status=ExecutionStatus.FAILED, finished_at=job.finished_at
                    )
                except Exception:  # noqa: BLE001 - never crash worker cleanup
                    logger.exception("Failed to mark AnalysisRun %s as failed", job.payload.get("run_id"))
        job.last_error = (job.last_error + "\nRecovered from a stale worker lock.").strip()
        job.locked_at = None
        job.locked_by = ""
        job.save(update_fields=["status", "last_error", "locked_at", "locked_by", "finished_at", "updated_at"])
        count += 1
    return count


def process_available(worker_id: str, limit: int | None = None) -> int:
    processed = 0
    while limit is None or processed < limit:
        close_old_connections()
        job = claim_next(worker_id)
        if job is None:
            break
        run_job(job)
        processed += 1
    return processed
