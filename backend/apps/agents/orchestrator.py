"""The orchestrator — coordination layer for the six specialist agents (PRD §11.7, §12).

Responsibilities: select only the necessary modules, prepare validated inputs,
sequence dependent modules and parallelise independent ones, enforce timeouts,
retries and call budgets, validate and persist outputs, preserve successful work
during failures, support selective retries and build versioned reports.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.agents.base_agent import AgentContext, AgentResult, MissingInput
from apps.agents.business_requirements.agent import estimate_annual_turnover
from apps.agents.models import AgentExecution, AnalysisRun, ExecutionStatus, ProviderUsage, RuntimeFlag
from apps.agents.providers.base import CallBudget, CallContext, UsageQuota
from apps.agents.providers.llm import get_llm_provider
from apps.agents.providers.search import get_search_provider
from apps.agents.registry import (
    AGENTS,
    ALL_GOALS,
    BU,
    COMPETITORS,
    FINANCE,
    GOAL_TO_MODULE,
    INDEPENDENT_MODULES,
    LABELS,
    MARKET,
    MODULE_ORDER,
    REQUIREMENTS,
    ROADMAP,
)
from apps.analytics.events import track
from apps.common.exceptions import Conflict
from apps.evidence.models import Competitor, MarketFinding, ResearchEvidence
from apps.finance.models import FinancialAssumption, FinancialResult
from apps.jobs.queue import enqueue
from apps.requirements.models import BusinessRequirement
from apps.requirements.services import active_entries

logger = logging.getLogger("guidai.orchestrator")

SEARCH_FAILURE_FLAG = "demo.search_failure"
REUSE_WINDOW = timedelta(hours=24)
REUSABLE_MODULES = {MARKET, COMPETITORS}


# --- planning --------------------------------------------------------------------------------


def plan_modules(goals: list[str]) -> list[str]:
    selected = {GOAL_TO_MODULE[g] for g in goals}
    return [BU] + [m for m in MODULE_ORDER if m in selected]


def routing_decision(goals: list[str], question: str = "", intent: dict[str, Any] | None = None) -> dict[str, Any]:
    selected = plan_modules(goals)
    skipped = [{"module": m, "label": LABELS[m], "reason": "Not needed for the requested goals"} for m in MODULE_ORDER if m not in selected]
    return {
        "goals": goals,
        "question": question,
        "intent": intent,
        "selected": [{"module": m, "label": LABELS[m]} for m in selected],
        "skipped": skipped,
        "order": "Business Understanding first; market, competitor, finance and requirements in parallel; roadmap last.",
        "decided_at": timezone.now().isoformat(),
    }


def _payload_hash(profile_version_id: str, goals: list[str], question: str) -> str:
    raw = json.dumps({"pv": str(profile_version_id), "goals": sorted(goals), "q": question.strip()}, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def validate_goals(goals: Any) -> list[str]:
    if not isinstance(goals, list) or not goals:
        raise ValidationError({"goals": ["Select at least one analysis goal."]})
    unknown = [g for g in goals if g not in ALL_GOALS]
    if unknown:
        raise ValidationError({"goals": [f"Unknown goal(s): {', '.join(map(str, unknown))}. Allowed: {', '.join(ALL_GOALS)}."]})
    return [g for g in ALL_GOALS if g in goals]


@transaction.atomic
def create_run(*, workspace, user, profile_version, goals: list[str], question: str = "", request_key: str | None = None,
               trigger: str = AnalysisRun.Trigger.USER, enqueue_job: bool = True) -> tuple[AnalysisRun, bool]:
    goals = validate_goals(goals)
    if profile_version.workspace_id != workspace.id:
        raise ValidationError({"profile_version_id": ["Profile version does not belong to this business."]})
    payload_hash = _payload_hash(profile_version.id, goals, question)
    if request_key:
        existing = AnalysisRun.objects.filter(workspace=workspace, request_key=request_key).first()
        if existing is not None:
            if existing.payload_hash == payload_hash:
                return existing, False
            raise Conflict("This Idempotency-Key was already used with a different request payload.")
    if trigger == AnalysisRun.Trigger.USER:
        active_duplicate = (
            AnalysisRun.objects.filter(
                workspace=workspace,
                profile_version=profile_version,
                payload_hash=payload_hash,
                trigger=trigger,
                status__in=[ExecutionStatus.QUEUED, ExecutionStatus.RUNNING],
            )
            .order_by("-created_at")
            .first()
        )
        if active_duplicate is not None:
            return active_duplicate, False
    run = AnalysisRun.objects.create(
        workspace=workspace,
        profile_version=profile_version,
        goals=goals,
        question=question,
        trigger=trigger,
        status=ExecutionStatus.QUEUED,
        request_key=request_key,
        payload_hash=payload_hash,
        routing=routing_decision(goals, question),
        created_by=user,
    )
    for module in plan_modules(goals):
        AgentExecution.objects.create(run=run, workspace=workspace, agent_key=module, status=ExecutionStatus.QUEUED, attempt=1)
    track("analysis_started", user=user, workspace=workspace, goals=",".join(goals))
    if enqueue_job:
        # The job row is written in the same transaction as the run, so the worker can
        # only see it after the run is committed (and it disappears if the run rolls back).
        enqueue("analysis.execute", {"run_id": str(run.id)})
    return run, True


def retry_modules(run: AnalysisRun, modules: list[str], user=None) -> AnalysisRun:
    if run.status in {ExecutionStatus.QUEUED, ExecutionStatus.RUNNING}:
        raise Conflict("This analysis is still running. Wait for it to finish before retrying.")
    if not isinstance(modules, list) or not modules:
        raise ValidationError({"modules": ["Choose at least one module to retry."]})
    current = {e.agent_key: e for e in run.executions.filter(is_current=True)}
    invalid = [m for m in modules if m not in current]
    if invalid:
        raise ValidationError({"modules": [f"Module(s) not part of this run: {', '.join(map(str, invalid))}."]})
    targets = set(modules)
    if targets & set(INDEPENDENT_MODULES) and ROADMAP in current:
        targets.add(ROADMAP)
    if BU in targets:
        targets |= set(current)
    with transaction.atomic():
        for module in [m for m in MODULE_ORDER if m in targets]:
            old = current[module]
            old.is_current = False
            old.save(update_fields=["is_current"])
            AgentExecution.objects.create(
                run=run, workspace=run.workspace, agent_key=module, status=ExecutionStatus.QUEUED, attempt=old.attempt + 1
            )
        run.status = ExecutionStatus.QUEUED
        run.finished_at = None
        run.save(update_fields=["status", "finished_at"])
    enqueue("analysis.execute", {"run_id": str(run.id), "retry": sorted(targets)})
    return run


# --- context preparation -------------------------------------------------------------------


def _usage_today(user, kind: str) -> int:
    if user is None:
        return 0
    start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return ProviderUsage.objects.filter(user=user, kind=kind, created_at__gte=start).count()


def make_call_context(user) -> CallContext:
    run_cfg = settings.GUIDAI["RUN"]
    usage_cfg = settings.GUIDAI["USAGE"]
    return CallContext(
        budget=CallBudget(run_cfg["MAX_EXTERNAL_CALLS_PER_RUN"]),
        timeout=float(run_cfg["EXTERNAL_CALL_TIMEOUT_SECONDS"]),
        retries=int(run_cfg["TRANSIENT_RETRIES"]),
        quota=UsageQuota(
            llm_remaining=max(0, usage_cfg["DAILY_LLM_CALLS_PER_USER"] - _usage_today(user, "llm")),
            search_remaining=max(0, usage_cfg["DAILY_SEARCH_CALLS_PER_USER"] - _usage_today(user, "search")),
        ),
    )


def assumptions_as_dicts(workspace) -> list[dict[str, Any]]:
    return [
        {
            "id": str(a.id),
            "category": a.category,
            "label": a.label,
            "product": a.product,
            "amount": str(a.amount),
            "unit": a.unit,
            "source_type": a.source_type,
            "source_note": a.source_note,
        }
        for a in FinancialAssumption.objects.filter(workspace=workspace)
    ]


def user_competitors(workspace) -> list[dict[str, Any]]:
    return [
        {
            "id": str(c.id),
            "name": c.name,
            "location": c.location,
            "website": c.website,
            "products": c.products,
            "pricing_evidence": c.pricing_evidence,
            "channels": c.channels,
            "positioning": c.positioning,
            "notes": c.notes,
        }
        for c in Competitor.objects.filter(workspace=workspace, origin=Competitor.Origin.USER, is_active=True)
    ]


def latest_outputs(workspace, profile_version, exclude_run=None) -> dict[str, dict[str, Any]]:
    outputs: dict[str, dict[str, Any]] = {}
    qs = AgentExecution.objects.filter(
        workspace=workspace,
        run__profile_version=profile_version,
        is_current=True,
        status__in=[ExecutionStatus.COMPLETED, ExecutionStatus.PARTIAL],
    ).order_by("-finished_at")
    if exclude_run is not None:
        qs = qs.exclude(run=exclude_run)
    for execution in qs:
        if execution.agent_key not in outputs and execution.agent_key in INDEPENDENT_MODULES:
            outputs[execution.agent_key] = {"status": execution.status, "data": execution.output.get("data", {}), "execution_id": str(execution.id)}
    return outputs


def build_context(*, workspace, profile_version, user, goals, question, call, requested_modules, mode="analysis",
                  extra_saved: dict[str, Any] | None = None, run=None) -> AgentContext:
    from apps.tasks.services import current_approved, roadmap_day, task_to_dict

    now = timezone.now()
    today = timezone.localtime(now, timezone=_tz(workspace.timezone)).date()
    assumptions = assumptions_as_dicts(workspace)
    turnover, basis = estimate_annual_turnover(assumptions, profile_version.data if profile_version else {})
    approved = current_approved(workspace)
    saved: dict[str, Any] = {
        "workspace_name": workspace.name,
        "completeness": profile_version.completeness if profile_version else None,
        "requested_modules": requested_modules,
        "financial_assumptions": assumptions,
        "user_competitors": user_competitors(workspace),
        "library_entries": active_entries(today) if REQUIREMENTS in requested_modules else [],
        "requirements_context": {"estimated_annual_turnover": turnover, "turnover_basis": basis},
        "latest_outputs": latest_outputs(workspace, profile_version, exclude_run=run) if profile_version else {},
        "current_tasks": [task_to_dict(t) for t in workspace.tasks.all()] if mode == "revision" else [],
        "roadmap_day": roadmap_day(approved, today) if mode == "revision" else None,
        "performance": _performance_snapshot(workspace, assumptions, today) if mode == "revision" else {},
    }
    if extra_saved:
        saved.update(extra_saved)
    demo = settings.GUIDAI["DEMO_MODE"]
    simulate = demo and RuntimeFlag.get_bool(SEARCH_FAILURE_FLAG)
    search = get_search_provider(simulate_failure=simulate)
    return AgentContext(
        workspace_id=str(workspace.id),
        currency=workspace.currency,
        timezone=workspace.timezone,
        locale=workspace.locale,
        profile=profile_version.data if profile_version else {},
        facts=profile_version.facts if profile_version else {},
        profile_version_id=str(profile_version.id) if profile_version else None,
        profile_revision=profile_version.revision if profile_version else None,
        goals=goals,
        question=question,
        call=call,
        llm=get_llm_provider(),
        search=search,
        today=today,
        now=now,
        saved=saved,
        is_demo=demo,
        mode=mode,
    )


def _performance_snapshot(workspace, assumptions: list[dict[str, Any]], today) -> dict[str, Any]:
    """Actual sales in the last 30 days versus the monthly revenue implied by assumptions."""
    from django.db.models import Sum

    from apps.finance.models import FinancialRecord

    prices: dict[str, Decimal] = {}
    volumes: dict[str, Decimal] = {}
    for row in assumptions:
        name = row.get("product") or "Main product"
        if row["category"] == "price":
            prices[name] = Decimal(row["amount"])
        elif row["category"] == "volume":
            volumes[name] = Decimal(row["amount"])
    estimate = sum((prices[n] * volumes[n] for n in prices if n in volumes), Decimal(0))
    records = FinancialRecord.objects.filter(
        workspace=workspace, kind="sale", nature="actual", occurred_on__gt=today - timedelta(days=30), occurred_on__lte=today
    )
    if not records.exists():
        return {}
    actual = records.aggregate(total=Sum("amount"))["total"] or Decimal(0)
    return {"actual_monthly_sales": str(actual), "estimated_monthly_revenue": str(estimate) if estimate else None}


def _tz(name: str):
    from zoneinfo import ZoneInfo

    try:
        return ZoneInfo(name)
    except Exception:  # noqa: BLE001
        return ZoneInfo("UTC")


# --- execution -------------------------------------------------------------------------------


def _run_agent(module: str, ctx: AgentContext, call: CallContext) -> tuple[AgentResult, int]:
    agent = AGENTS[module]
    child_ctx = AgentContext(**{**ctx.__dict__, "call": call})
    started = time.perf_counter()
    try:
        result = agent.run(child_ctx)
    except Exception as exc:  # noqa: BLE001 - one module must never take down the run
        logger.exception("Agent %s crashed", module)
        result = agent.result(
            "failed",
            error={"code": "agent_error", "message": f"The module failed unexpectedly ({type(exc).__name__}). It can be retried."},
        )
    return result, int((time.perf_counter() - started) * 1000)


def _walk_refs(value: Any, ref_map: dict[str, str]) -> Any:
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key in {"evidence_ids"} and isinstance(item, list):
                out[key] = [ref_map.get(i, i) for i in item]
            elif key == "evidence_id" and isinstance(item, str):
                out[key] = ref_map.get(item, item)
            else:
                out[key] = _walk_refs(item, ref_map)
        return out
    if isinstance(value, list):
        return [_walk_refs(v, ref_map) for v in value]
    return value


def _parse_dt(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return timezone.now()


def persist_result(execution: AgentExecution, result: AgentResult, *, duration_ms: int, call: CallContext, run: AnalysisRun | None) -> AgentResult:
    workspace = execution.workspace
    with transaction.atomic():
        ref_map: dict[str, str] = {}
        for item in result.evidence:
            evidence = ResearchEvidence.objects.create(
                workspace=workspace,
                execution=execution,
                run=run,
                claim=item.claim[:2000],
                source_title=item.source_title[:400],
                url=item.url[:1000],
                publisher=item.publisher[:200],
                source_type=item.source_type,
                excerpt=item.excerpt,
                accessed_at=_parse_dt(item.accessed_at),
                published_at=item.published_at[:60],
                geographic_relevance=item.geographic_relevance[:120],
                confidence=item.confidence,
                limitations=item.limitations,
                query=item.query[:300],
                is_demo=item.is_demo,
            )
            ref_map[item.ref] = str(evidence.id)
        data = _walk_refs(result.data, ref_map)

        if execution.agent_key == MARKET:
            for finding in data.get("findings", []):
                record = MarketFinding.objects.create(
                    workspace=workspace,
                    execution=execution,
                    category=finding["category"],
                    finding=finding["statement"],
                    label=finding["label"] if finding["label"] in MarketFinding.Label.values else "hypothesis",
                    confidence=finding.get("confidence", "medium"),
                    is_demo=result.is_demo,
                )
                ids = [i for i in finding.get("evidence_ids", []) if i in ref_map.values()]
                if ids:
                    record.evidence.set(ids)
                old_id = finding["id"]
                finding["id"] = str(record.id)
                data["opportunities"] = [str(record.id) if x == old_id else x for x in data.get("opportunities", [])]
                data["barriers"] = [str(record.id) if x == old_id else x for x in data.get("barriers", [])]
        elif execution.agent_key == COMPETITORS:
            for comp in data.get("competitors", []):
                if comp.get("origin") != "discovered":
                    continue
                existing = Competitor.objects.filter(workspace=workspace, origin=Competitor.Origin.DISCOVERED, name__iexact=comp["name"]).first()
                fields = dict(
                    location=comp.get("location") or "",
                    website=(comp.get("website") or "")[:500],
                    products=[p["text"] for p in comp.get("products", [])],
                    pricing_evidence=comp.get("prices", []),
                    channels=[c["text"] for c in comp.get("channels", [])],
                    positioning=(comp.get("positioning") or {}).get("text", "") if comp.get("positioning") else "",
                    unknown_fields=comp.get("unknown_fields", []),
                    discovered_by=execution,
                    is_demo=result.is_demo,
                )
                if existing is None:
                    existing = Competitor.objects.create(workspace=workspace, name=comp["name"][:200], origin=Competitor.Origin.DISCOVERED, **fields)
                else:
                    for key, value in fields.items():
                        setattr(existing, key, value)
                    existing.save()
                ids = [i for i in comp.get("evidence_ids", []) if i in ref_map.values()]
                if ids:
                    existing.evidence.add(*ids)
                comp["id"] = str(existing.id)
                comp["is_active"] = existing.is_active
        elif execution.agent_key == FINANCE:
            for product in data.get("products", []):
                for metric in product.get("metrics", {}).values():
                    FinancialResult.objects.create(
                        workspace=workspace,
                        execution=execution,
                        product=product.get("product", "")[:120],
                        metric=metric["key"],
                        value=Decimal(metric["exact_value"]) if metric.get("exact_value") is not None else None,
                        unit=metric["unit"],
                        formula_key=metric["formula_key"],
                        input_snapshot=metric.get("inputs", {}),
                        status=metric["status"],
                        reason=(metric.get("reason") or "")[:300],
                    )
        elif execution.agent_key == REQUIREMENTS:
            for record in data.get("requirements", []) + data.get("schemes", []):
                requirement = BusinessRequirement.objects.create(
                    workspace=workspace,
                    execution=execution,
                    library_entry_id=record.get("library_entry_id"),
                    kind=record["kind"],
                    name=record["name"],
                    jurisdiction=record["jurisdiction"],
                    status=record["status"],
                    reason=record["reason"],
                    conditions=record["conditions"],
                    documents=record["documents"],
                    process=record["process"],
                    official_url=record["official_url"],
                    source_title=record["source_title"],
                    verified_at=record["verified_at"],
                    fees_time=record["fees_time"],
                    warnings=record["warnings"],
                    missing_facts=record["missing_facts"],
                    next_action=record["next_action"],
                    is_stale=record["is_stale"],
                )
                record["id"] = str(requirement.id)
        elif execution.agent_key == ROADMAP and result.useful:
            data = _persist_roadmap(execution, run, data, result)

        result.data = data
        execution.status = result.status
        execution.output = result.output_payload()
        execution.warnings = result.warnings
        execution.missing_inputs = [m.as_dict() for m in result.missing_inputs]
        execution.error = result.error or {}
        execution.provider = result.provider
        execution.prompt_version = result.prompt_version
        execution.schema_version = result.schema_version
        execution.is_demo = result.is_demo
        execution.external_calls = call.calls_made
        execution.finished_at = timezone.now()
        execution.duration_ms = duration_ms
        execution.save()
    event = {"completed": "agent_completed", "partial": "agent_partial", "failed": "agent_failed", "needs_input": "agent_needs_input"}.get(result.status)
    if event:
        track(event, workspace=workspace, agent=execution.agent_key, attempt=execution.attempt)
    return result


def _persist_roadmap(execution: AgentExecution, run: AnalysisRun | None, data: dict[str, Any], result: AgentResult) -> dict[str, Any]:
    from apps.tasks.models import RoadmapVersion
    from apps.tasks.services import approve_version, create_version, current_approved, diff_plan, has_progress

    workspace = execution.workspace
    approved = current_approved(workspace)
    version = create_version(workspace, plan=data, run=run, execution=execution, is_demo=result.is_demo,
                             rationale="Generated from the validated profile and analysis outputs.")
    version.diff = diff_plan(workspace, data)
    version.save(update_fields=["diff"])
    auto_adopt = approved is None or (run is not None and approved.source_run_id == run.id and not has_progress(workspace, approved))
    if auto_adopt and (run is None or run.trigger != AnalysisRun.Trigger.REVISION):
        approve_version(version, user=run.created_by if run else None, note="Adopted automatically as the first plan for this analysis.")
    data = {**data, "roadmap_version_id": str(version.id), "roadmap_version": version.version}
    version.refresh_from_db()
    data["roadmap_status"] = version.status
    if version.status == RoadmapVersion.Status.PROPOSED:
        track("roadmap_revised", workspace=workspace, version=version.version)
    return data


def _rehydrate(execution: AgentExecution) -> AgentResult:
    output = execution.output or {}
    return AgentResult(
        agent_key=execution.agent_key,
        status=execution.status,
        data=output.get("data", {}),
        assumptions=output.get("assumptions", []),
        warnings=execution.warnings or [],
        missing_inputs=[MissingInput(**m) for m in execution.missing_inputs or []],
        error=execution.error or None,
        is_demo=execution.is_demo,
    )


def _reuse_candidate(run: AnalysisRun, module: str) -> AgentExecution | None:
    if module not in REUSABLE_MODULES or run.question:
        return None
    is_demo = bool(settings.GUIDAI["DEMO_MODE"])
    return (
        AgentExecution.objects.filter(
            workspace=run.workspace,
            run__profile_version=run.profile_version,
            agent_key=module,
            status=ExecutionStatus.COMPLETED,
            is_current=True,
            is_demo=is_demo,
            finished_at__gte=timezone.now() - REUSE_WINDOW,
        )
        .exclude(run=run)
        .order_by("-finished_at")
        .first()
    )


def execute_run(run_id: str, *, retry: list[str] | None = None) -> AnalysisRun:
    run = AnalysisRun.objects.select_related("workspace", "profile_version", "created_by").get(id=run_id)
    current = {e.agent_key: e for e in run.executions.filter(is_current=True)}
    to_run = [m for m in MODULE_ORDER if m in current and current[m].status == ExecutionStatus.QUEUED]
    if not to_run:
        return finalize_run(run, [])
    run.status = ExecutionStatus.RUNNING
    run.started_at = run.started_at or timezone.now()
    run.pass_count += 1
    run.save(update_fields=["status", "started_at", "pass_count"])

    call = make_call_context(run.created_by)
    ctx = build_context(
        workspace=run.workspace, profile_version=run.profile_version, user=run.created_by, goals=run.goals,
        question=run.question, call=call, requested_modules=list(current), mode="revision" if run.trigger == AnalysisRun.Trigger.REVISION else "analysis",
        run=run,
    )
    results: dict[str, AgentResult] = {m: _rehydrate(e) for m, e in current.items() if m not in to_run}
    children: list[CallContext] = []

    def run_and_persist(module: str, result: AgentResult, duration: int, child: CallContext) -> None:
        results[module] = persist_result(current[module], result, duration_ms=duration, call=child, run=run)

    def mark_running(modules: list[str]) -> None:
        now = timezone.now()
        for module in modules:
            execution = current[module]
            execution.status = ExecutionStatus.RUNNING
            execution.started_at = now
            execution.input_version = f"pv:{run.profile_version.revision}:{run.payload_hash[:12]}"
            execution.input = {"goals": run.goals, "question": run.question, "profile_version_id": str(run.profile_version_id)}
            execution.save(update_fields=["status", "started_at", "input_version", "input"])

    # Stage 1 — Business Understanding validates the confirmed profile.
    if BU in to_run:
        mark_running([BU])
        child = call.child()
        children.append(child)
        result, duration = _run_agent(BU, ctx, child)
        run_and_persist(BU, result, duration, child)
        if result.status == "needs_input":
            blocked = [m for m in to_run if m != BU]
            for module in blocked:
                execution = current[module]
                execution.status = ExecutionStatus.NEEDS_INPUT
                execution.missing_inputs = [m.as_dict() for m in result.missing_inputs]
                execution.error = {"code": "blocked_by_profile", "message": "Waiting for the business activity before this module can run."}
                execution.finished_at = timezone.now()
                execution.save(update_fields=["status", "missing_inputs", "error", "finished_at"])
            return finalize_run(run, children)

    # Stage 2 — independent modules (parallel when enabled). Agents do not touch the DB.
    independents = [m for m in INDEPENDENT_MODULES if m in to_run]
    reused: dict[str, AgentExecution] = {}
    if retry is None:
        for module in list(independents):
            candidate = _reuse_candidate(run, module)
            if candidate is not None:
                reused[module] = candidate
                independents.remove(module)
    for module, source in reused.items():
        execution = current[module]
        execution.status = source.status
        execution.output = source.output
        execution.warnings = source.warnings
        execution.provider = {**source.provider, "reused_from_execution": str(source.id)}
        execution.prompt_version = source.prompt_version
        execution.schema_version = source.schema_version
        execution.is_demo = source.is_demo
        execution.started_at = execution.finished_at = timezone.now()
        execution.duration_ms = 0
        execution.save()
        results[module] = _rehydrate(execution)
    if independents:
        mark_running(independents)
        child_calls = {m: call.child() for m in independents}
        children.extend(child_calls.values())
        outcomes: dict[str, tuple[AgentResult, int]] = {}
        if settings.GUIDAI["RUN"]["PARALLEL_MODULES"] and len(independents) > 1:
            with ThreadPoolExecutor(max_workers=min(4, len(independents)), thread_name_prefix="guidai-agent") as pool:
                futures = {m: pool.submit(_run_agent, m, ctx, child_calls[m]) for m in independents}
                for module, future in futures.items():
                    outcomes[module] = future.result()
        else:
            for module in independents:
                outcomes[module] = _run_agent(module, ctx, child_calls[module])
        for module in independents:
            result, duration = outcomes[module]
            run_and_persist(module, result, duration, child_calls[module])

    # Stage 3 — roadmap after its dependencies are ready.
    if ROADMAP in to_run:
        mark_running([ROADMAP])
        ctx.upstream = {m: r for m, r in results.items() if m in INDEPENDENT_MODULES}
        child = call.child()
        children.append(child)
        result, duration = _run_agent(ROADMAP, ctx, child)
        run_and_persist(ROADMAP, result, duration, child)

    return finalize_run(run, children)


def compute_run_status(statuses: dict[str, str]) -> str:
    if statuses and all(s == ExecutionStatus.COMPLETED for s in statuses.values()):
        return ExecutionStatus.COMPLETED
    others = {k: v for k, v in statuses.items() if k != BU}
    if any(v in {ExecutionStatus.COMPLETED, ExecutionStatus.PARTIAL} for v in others.values()):
        return ExecutionStatus.PARTIAL
    if any(v == ExecutionStatus.NEEDS_INPUT for v in statuses.values()):
        return ExecutionStatus.NEEDS_INPUT
    return ExecutionStatus.FAILED


def finalize_run(run: AnalysisRun, calls: list[CallContext]) -> AnalysisRun:
    from apps.reports.builder import build_report

    executions = list(run.executions.filter(is_current=True))
    statuses = {e.agent_key: e.status for e in executions}
    status = compute_run_status(statuses)
    questions = []
    for e in executions:
        for item in e.missing_inputs or []:
            if item not in questions:
                questions.append({**item, "module": e.agent_key})
    failed = [e.agent_key for e in executions if e.status == ExecutionStatus.FAILED]
    usage_rows = []
    for call in calls:
        for entry in call.usage_records:
            usage_rows.append(
                ProviderUsage(
                    user=run.created_by,
                    workspace=run.workspace,
                    kind=entry.get("kind", "llm"),
                    provider=str(entry.get("provider", ""))[:60],
                    model=str(entry.get("model", ""))[:120],
                    success=bool(entry.get("success", False)),
                    prompt_tokens=int(entry.get("prompt_tokens", 0) or 0),
                    completion_tokens=int(entry.get("completion_tokens", 0) or 0),
                    duration_ms=int(entry.get("duration_ms", 0) or 0),
                    error_code=str(entry.get("error_code", ""))[:60],
                )
            )
    if usage_rows:
        ProviderUsage.objects.bulk_create(usage_rows)
    message = {
        ExecutionStatus.COMPLETED: "All requested analysis sections completed and passed validation.",
        ExecutionStatus.PARTIAL: "Some sections completed; others are unavailable or need input. Successful results are saved and failed sections can be retried.",
        ExecutionStatus.NEEDS_INPUT: "The analysis is paused until you answer the questions below.",
        ExecutionStatus.FAILED: "The analysis could not produce validated results. You can retry the failed modules.",
    }[status]
    run.status = status
    run.finished_at = timezone.now()
    run.external_calls_used = (run.external_calls_used or 0) + sum(c.calls_made for c in calls)
    run.is_demo = any(e.is_demo for e in executions)
    run.summary = {
        "message": message,
        "modules": {
            e.agent_key: {"label": LABELS[e.agent_key], "status": e.status, "attempt": e.attempt, "error": e.error or None}
            for e in sorted(executions, key=lambda x: MODULE_ORDER.index(x.agent_key))
        },
        "questions": questions,
        "failed_modules": failed,
        "retryable_modules": [e.agent_key for e in executions if e.status in {ExecutionStatus.FAILED, ExecutionStatus.PARTIAL, ExecutionStatus.NEEDS_INPUT}],
    }
    run.save(update_fields=["status", "finished_at", "external_calls_used", "is_demo", "summary"])
    build_report(run)
    try:
        from apps.reports.viability import evaluate_run_viability

        evaluate_run_viability(run)
    except Exception:
        logger.exception("Viability assessment calculation failed for run %s", run.id)
    return run


# --- conversation-triggered quick calculations (FR-007, PRD §27.3 step 2) ------------------


def run_quick_finance(workspace, user, adhoc: dict[str, Any], profile_version=None) -> tuple[AgentExecution, AgentResult]:
    """Run only the Financial Feasibility Agent on values stated in conversation (no research, licensing or planning)."""
    call = make_call_context(user)
    ctx = build_context(
        workspace=workspace, profile_version=profile_version, user=user, goals=["financials"], question="",
        call=call, requested_modules=[FINANCE], extra_saved={"adhoc_unit_economics": adhoc},
    )
    execution = AgentExecution.objects.create(
        run=None, workspace=workspace, agent_key=FINANCE, status=ExecutionStatus.RUNNING, attempt=1,
        input={"adhoc_unit_economics": adhoc, "trigger": "conversation"}, started_at=timezone.now(),
        input_version=f"pv:{profile_version.revision if profile_version else 'draft'}:chat",
    )
    result, duration = _run_agent(FINANCE, ctx, call)
    result = persist_result(execution, result, duration_ms=duration, call=call, run=None)
    return execution, result


@transaction.atomic
def request_roadmap_revision(workspace, user, profile_version, note: str = "") -> AnalysisRun:
    """Create a revision run: the roadmap agent proposes changes that the owner approves or rejects."""
    run = AnalysisRun.objects.create(
        workspace=workspace, profile_version=profile_version, goals=["roadmap"], question=note[:500],
        trigger=AnalysisRun.Trigger.REVISION, status=ExecutionStatus.QUEUED,
        payload_hash=_payload_hash(profile_version.id, ["roadmap", "revision"], note + timezone.now().isoformat()),
        routing=routing_decision(["roadmap"], note, {"intent": "roadmap_revision"}), created_by=user,
    )
    AgentExecution.objects.create(run=run, workspace=workspace, agent_key=ROADMAP, status=ExecutionStatus.QUEUED, attempt=1)
    enqueue("analysis.execute", {"run_id": str(run.id)})
    return run
