"""Database-backed worker: queued → running → finished, failure handling and stale-lock recovery."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.agents.models import AnalysisRun
from apps.jobs.models import BackgroundJob
from apps.jobs.queue import claim_next, enqueue, process_available, recover_stale_jobs
from apps.jobs.registry import job_handler
from tests.conftest import add_assumption, bakery_onboarded, data

CALLS = []


@job_handler("test.ok")
def _ok(payload, job=None):
    CALLS.append(payload)


@job_handler("test.boom")
def _boom(payload, job=None):
    raise RuntimeError("boom")


@pytest.fixture
def lazy_jobs(settings):
    cfg = dict(settings.GUIDAI)
    cfg["JOBS"] = {**cfg["JOBS"], "EAGER": False}
    settings.GUIDAI = cfg


def test_worker_processes_and_records_failures(db, lazy_jobs):
    CALLS.clear()
    ok = enqueue("test.ok", {"n": 1})
    bad = enqueue("test.boom", {}, max_attempts=2)
    unknown = enqueue("test.missing", {})
    assert ok.status == "queued"
    processed = process_available("worker-1")
    assert processed == 3
    ok.refresh_from_db()
    bad.refresh_from_db()
    unknown.refresh_from_db()
    assert ok.status == "succeeded" and CALLS == [{"n": 1}]
    assert bad.status == "queued" and bad.attempts == 1 and "boom" in bad.last_error  # retried later
    assert unknown.status == "failed"
    BackgroundJob.objects.filter(id=bad.id).update(run_after=timezone.now())
    process_available("worker-1")
    bad.refresh_from_db()
    assert bad.status == "failed" and bad.attempts == 2


def test_claim_is_exclusive_and_stale_recovery(db, lazy_jobs):
    job = enqueue("test.ok", {})
    assert claim_next("a").id == job.id
    assert claim_next("b") is None
    BackgroundJob.objects.filter(id=job.id).update(locked_at=timezone.now() - timedelta(hours=2))
    assert recover_stale_jobs(60) == 1
    job.refresh_from_db()
    assert job.status == "failed"  # max_attempts reached


def test_analysis_queued_until_worker_runs(client, library, lazy_jobs):
    business_id = bakery_onboarded(client)["business"]["id"]
    add_assumption(client, business_id, "price", "Price", "40")
    add_assumption(client, business_id, "variable_cost", "Cost", "20")
    run = data(client.post(f"/api/businesses/{business_id}/analysis-runs/", {"goals": ["financials"]}, format="json"))
    assert run["status"] == "queued"
    assert {m["status"] for m in run["modules"]} == {"queued"}
    process_available("worker-test")
    refreshed = data(client.get(f"/api/analysis-runs/{run['id']}/"))
    assert refreshed["status"] in {"completed", "partial"}
    assert AnalysisRun.objects.get(id=run["id"]).finished_at is not None
