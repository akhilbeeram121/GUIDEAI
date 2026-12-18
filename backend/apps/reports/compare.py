"""Compare two report versions (Phase 2: report version comparison)."""

from __future__ import annotations

from typing import Any


def _metrics(report) -> dict[str, dict[str, Any]]:
    result = {}
    for product in ((report.sections.get("financials") or {}).get("products") or []):
        for metric in product.get("metrics", {}).values():
            result[f"{product['product']} · {metric['label']}"] = {"value": metric.get("value"), "status": metric["status"], "unit": metric["unit"]}
    return result


def _requirements(report) -> dict[str, str]:
    data = report.sections.get("requirements") or {}
    return {r["name"]: r["status_label"] for r in data.get("requirements", []) + data.get("schemes", [])}


def _tasks(report) -> dict[str, dict[str, Any]]:
    roadmap = report.sections.get("roadmap") or {}
    return {t.get("spec_key") or t["title"]: {"title": t["title"], "priority": t["priority"], "phase": t["phase"]} for t in roadmap.get("tasks", [])}


def _diff_maps(a: dict[str, Any], b: dict[str, Any]) -> dict[str, list]:
    added = [{"key": k, "value": b[k]} for k in b if k not in a]
    removed = [{"key": k, "value": a[k]} for k in a if k not in b]
    changed = [{"key": k, "from": a[k], "to": b[k]} for k in a if k in b and a[k] != b[k]]
    return {"added": added, "removed": removed, "changed": changed}


def compare_reports(base, target) -> dict[str, Any]:
    base_profile = base.sections.get("profile") or {}
    target_profile = target.sections.get("profile") or {}
    profile_changes = []
    for key in sorted(set(base_profile) | set(target_profile)):
        if key in {"missing_fields", "unknown_fields", "schema_version"}:
            continue
        if base_profile.get(key) != target_profile.get(key):
            profile_changes.append({"field": key, "from": base_profile.get(key), "to": target_profile.get(key)})
    base_modules = {k: v["status"] for k, v in (base.sections.get("modules") or {}).items()}
    target_modules = {k: v["status"] for k, v in (target.sections.get("modules") or {}).items()}
    return {
        "base": {"id": str(base.id), "version": base.version, "status": base.status, "created_at": base.created_at, "is_demo": base.is_demo},
        "target": {"id": str(target.id), "version": target.version, "status": target.status, "created_at": target.created_at, "is_demo": target.is_demo},
        "profile_changes": profile_changes,
        "module_status": _diff_maps(base_modules, target_modules),
        "financial_metrics": _diff_maps(_metrics(base), _metrics(target)),
        "requirements": _diff_maps(_requirements(base), _requirements(target)),
        "roadmap_tasks": _diff_maps(_tasks(base), _tasks(target)),
        "evidence_count": {"from": len(base.sections.get("evidence", [])), "to": len(target.sections.get("evidence", []))},
        "warnings": {
            "added": [w for w in target.warnings if w not in base.warnings],
            "removed": [w for w in base.warnings if w not in target.warnings],
        },
    }
