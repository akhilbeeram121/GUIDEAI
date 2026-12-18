"""Background job handlers for analysis runs."""

from __future__ import annotations

import logging

from apps.agents.models import AgentExecution, AnalysisRun, ExecutionStatus
from apps.jobs.registry import job_handler

logger = logging.getLogger("guidai.jobs.analysis")


@job_handler("analysis.execute")
def execute_analysis(payload: dict, job=None) -> None:
    from apps.agents.orchestrator import execute_run, finalize_run

    run_id = payload["run_id"]
    try:
        execute_run(run_id, retry=payload.get("retry"))
    except Exception:
        logger.exception("Analysis run %s crashed; marking unfinished modules as failed", run_id)
        run = AnalysisRun.objects.filter(id=run_id).first()
        if run is None:
            return
        for execution in AgentExecution.objects.filter(run=run, is_current=True, status__in=[ExecutionStatus.QUEUED, ExecutionStatus.RUNNING]):
            execution.status = ExecutionStatus.FAILED
            execution.error = {"code": "run_error", "message": "The analysis worker stopped unexpectedly. Retry this module."}
            execution.save(update_fields=["status", "error"])
        finalize_run(run, [])
