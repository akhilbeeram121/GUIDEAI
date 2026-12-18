"""Build immutable, versioned report snapshots from a run's current module outputs (FR-013)."""

from __future__ import annotations

from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Max

from apps.agents.models import AnalysisRun, ExecutionStatus
from apps.agents.registry import COMPETITORS, FINANCE, LABELS, MARKET, MODULE_ORDER, REQUIREMENTS, ROADMAP
from apps.evidence.models import ResearchEvidence
from apps.reports.models import BusinessReport

RUN_TO_REPORT_STATUS = {
    ExecutionStatus.COMPLETED: BusinessReport.Status.COMPLETE,
    ExecutionStatus.PARTIAL: BusinessReport.Status.PARTIAL,
    ExecutionStatus.NEEDS_INPUT: BusinessReport.Status.NEEDS_INPUT,
    ExecutionStatus.FAILED: BusinessReport.Status.FAILED,
}
SECTION_KEYS = {MARKET: "market", COMPETITORS: "competitors", FINANCE: "financials", REQUIREMENTS: "requirements", ROADMAP: "roadmap"}


def _collect_ids(value: Any, found: set[str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "evidence_ids" and isinstance(item, list):
                found.update(str(i) for i in item if i)
            elif key == "evidence_id" and isinstance(item, str):
                found.add(item)
            else:
                _collect_ids(item, found)
    elif isinstance(value, list):
        for item in value:
            _collect_ids(item, found)


def evidence_snapshot(evidence: ResearchEvidence) -> dict[str, Any]:
    return {
        "id": str(evidence.id),
        "source_title": evidence.source_title,
        "url": evidence.url,
        "publisher": evidence.publisher,
        "source_type": evidence.source_type,
        "excerpt": evidence.excerpt,
        "accessed_at": evidence.accessed_at.isoformat(),
        "published_at": evidence.published_at,
        "geographic_relevance": evidence.geographic_relevance,
        "confidence": evidence.confidence,
        "limitations": evidence.limitations,
        "is_demo": evidence.is_demo,
    }


def build_sections(run: AnalysisRun) -> tuple[dict[str, Any], list[str], list[str], bool]:
    executions = {e.agent_key: e for e in run.executions.filter(is_current=True)}
    sections: dict[str, Any] = {
        "run": {
            "id": str(run.id),
            "goals": run.goals,
            "question": run.question,
            "trigger": run.trigger,
            "created_at": run.created_at.isoformat(),
            "status": run.status,
            "profile_version_id": str(run.profile_version_id),
            "profile_revision": run.profile_version.revision,
        },
        "modules": {},
        "profile": run.profile_version.data,
    }
    warnings: list[str] = []
    assumptions: list[str] = []
    ids: set[str] = set()
    for key in MODULE_ORDER:
        execution = executions.get(key)
        if execution is None:
            continue
        output = execution.output or {}
        sections["modules"][key] = {
            "label": LABELS[key],
            "status": execution.status,
            "attempt": execution.attempt,
            "error": execution.error or None,
            "missing_inputs": execution.missing_inputs or [],
            "warnings": execution.warnings or [],
            "finished_at": execution.finished_at.isoformat() if execution.finished_at else None,
            "is_demo": execution.is_demo,
            "reused": bool((execution.provider or {}).get("reused_from_execution")),
        }
        if key == "business_understanding":
            sections["understanding"] = output.get("data", {})
        elif key in SECTION_KEYS:
            sections[SECTION_KEYS[key]] = output.get("data") if output else None
            _collect_ids(output.get("data", {}), ids)
        for warning in execution.warnings or []:
            warnings.append(f"{LABELS[key]}: {warning}")
        for item in output.get("assumptions", []):
            assumptions.append(f"{LABELS[key]}: {item}")
        if execution.status == ExecutionStatus.FAILED:
            message = (execution.error or {}).get("message", "The module failed.")
            warnings.append(f"{LABELS[key]} is unavailable: {message} Other sections are preserved; this module can be retried.")
        elif execution.status == ExecutionStatus.NEEDS_INPUT:
            questions = "; ".join(m.get("question", "") for m in execution.missing_inputs or [])
            warnings.append(f"{LABELS[key]} needs input: {questions}")
    evidence = ResearchEvidence.objects.filter(id__in=[i for i in ids if len(i) == 36])
    sections["evidence"] = [evidence_snapshot(e) for e in evidence]
    is_demo = run.is_demo or any(e["is_demo"] for e in sections["evidence"])
    if is_demo:
        warnings.insert(0, "Demo data: this report contains simulated research results from local demo mode. They are not real findings.")
    return sections, list(dict.fromkeys(warnings)), list(dict.fromkeys(assumptions)), is_demo


def build_report(run: AnalysisRun) -> BusinessReport:
    sections, warnings, assumptions, is_demo = build_sections(run)
    status = RUN_TO_REPORT_STATUS.get(run.status, BusinessReport.Status.PARTIAL)
    for _ in range(3):
        try:
            with transaction.atomic():
                version = (BusinessReport.objects.filter(workspace=run.workspace).aggregate(m=Max("version"))["m"] or 0) + 1
                return BusinessReport.objects.create(
                    workspace=run.workspace,
                    run=run,
                    profile_version=run.profile_version,
                    version=version,
                    status=status,
                    title=f"{run.workspace.name} — analysis report v{version}",
                    sections=sections,
                    warnings=warnings,
                    assumptions=assumptions,
                    is_demo=is_demo,
                )
        except IntegrityError:
            continue
    raise RuntimeError("Could not allocate a report version number.")
