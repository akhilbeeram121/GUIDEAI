"""FR-012, FR-015, FR-017: grounded roadmap, task tracking, dependencies and revision approval (PRD §27.4 steps 1 & 3)."""

import pytest

from apps.agents.strategy_roadmap.planner import Planner, find_cycle, validate_plan
from apps.tasks.models import BusinessTask, RoadmapVersion
from tests.conftest import add_assumption, bakery_onboarded, data


@pytest.fixture
def planned(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    add_assumption(client, business_id, "price", "Selling price", "40")
    add_assumption(client, business_id, "variable_cost", "Ingredients", "20")
    add_assumption(client, business_id, "volume", "Monthly loaves", "1500", unit="per month")
    add_assumption(client, business_id, "fixed_cost", "Rent", "15000", product="", unit="per month")
    response = client.post(f"/api/businesses/{business_id}/analysis-runs/", {"goals": ["financials", "requirements", "roadmap"]}, format="json")
    assert response.status_code == 202
    return business_id


def test_roadmap_has_three_phases_grounded_tasks_and_valid_dependencies(client, planned):
    roadmap = data(client.get(f"/api/businesses/{planned}/roadmap/"))
    assert roadmap["current"]["status"] == "approved" and roadmap["day"] == 1
    plan = roadmap["current"]["plan"]
    assert [p["key"] for p in plan["phases"]] == ["days_1_30", "days_31_60", "days_61_90"]
    assert all(p["tasks"] for p in plan["phases"])
    for task in plan["tasks"]:
        assert task["source_refs"], task["title"]
        assert task["rationale"] and task["success_criteria"]
        assert task["priority"] in {"critical", "high", "medium", "low"}
        assert 1 <= task["due_start_day"] <= task["due_end_day"] <= 90
    graph = {t["temp_id"]: t["dependencies"] for t in plan["tasks"]}
    assert find_cycle(graph) == []
    titles = " ".join(t["title"] for t in plan["tasks"])
    assert "FSSAI" in titles  # grounded in the mandatory requirement
    assert "break-even" not in titles.lower() or "41" not in titles  # no invented numbers
    assert any(t["title"].startswith("Set a sales target of at least 750") for t in plan["tasks"])  # 15000/20 from inputs
    tasks = roadmap["tasks"]
    assert len(tasks) == len(plan["tasks"])


def test_task_status_block_reason_and_persistence(client, planned):
    task = data(client.get(f"/api/businesses/{planned}/tasks/"))[0]
    no_reason = client.patch(f"/api/tasks/{task['id']}/", {"status": "blocked"}, format="json")
    assert no_reason.status_code == 400
    blocked = client.patch(f"/api/tasks/{task['id']}/", {"status": "blocked", "blocked_reason": "Waiting for landlord's NOC"}, format="json")
    assert blocked.status_code == 200
    reloaded = data(client.get(f"/api/tasks/{task['id']}/"))
    assert reloaded["status"] == "blocked" and reloaded["blocked_reason"] == "Waiting for landlord's NOC"
    done = data(client.patch(f"/api/tasks/{task['id']}/", {"status": "completed"}, format="json"))
    assert done["completed_at"] and done["blocked_reason"] == ""


def test_circular_dependencies_rejected(client, planned):
    a = data(client.post(f"/api/businesses/{planned}/tasks/", {"title": "Task A"}, format="json"))
    b = data(client.post(f"/api/businesses/{planned}/tasks/", {"title": "Task B", "dependency_ids": [a["id"]]}, format="json"))
    cycle = client.patch(f"/api/tasks/{a['id']}/", {"dependency_ids": [b["id"]]}, format="json")
    assert cycle.status_code == 400 and "circular" in cycle.json()["errors"][0]["message"]
    self_dep = client.patch(f"/api/tasks/{a['id']}/", {"dependency_ids": [a["id"]]}, format="json")
    assert self_dep.status_code == 400


def test_task_validation_and_isolation(client, other_client, planned):
    assert client.post(f"/api/businesses/{planned}/tasks/", {"title": "ab"}, format="json").status_code == 400
    window = client.post(f"/api/businesses/{planned}/tasks/", {"title": "Window", "due_start_day": 10, "due_end_day": 5}, format="json")
    assert window.status_code == 400
    task = data(client.get(f"/api/businesses/{planned}/tasks/"))[0]
    assert other_client.patch(f"/api/tasks/{task['id']}/", {"status": "completed"}, format="json").status_code == 404
    assert other_client.get(f"/api/businesses/{planned}/tasks/").status_code == 404


def test_revision_reject_then_approve_preserves_completed(client, planned):
    tasks = data(client.get(f"/api/businesses/{planned}/tasks/"))
    completed = tasks[0]
    client.patch(f"/api/tasks/{completed['id']}/", {"status": "completed"}, format="json")
    blocked = tasks[1]
    client.patch(f"/api/tasks/{blocked['id']}/", {"status": "blocked", "blocked_reason": "Supplier unavailable"}, format="json")
    before = data(client.get(f"/api/businesses/{planned}/roadmap/"))["current"]

    assert client.post(f"/api/businesses/{planned}/roadmap/revisions/", {"note": "Update after first week"}, format="json").status_code == 202
    proposal = data(client.get(f"/api/businesses/{planned}/roadmap/"))["proposals"][0]
    assert proposal["status"] == "proposed"
    detail = data(client.get(f"/api/roadmap-versions/{proposal['id']}/"))
    assert any(a["title"].startswith("Unblock:") for a in detail["diff"]["added"])
    assert client.post(f"/api/businesses/{planned}/roadmap/revisions/", format="json").status_code == 409  # one pending proposal at a time
    rejected = data(client.post(f"/api/roadmap-versions/{proposal['id']}/reject/", {"note": "Not now"}, format="json"))
    assert rejected["status"] == "rejected"
    after_reject = data(client.get(f"/api/businesses/{planned}/roadmap/"))["current"]
    assert after_reject["id"] == before["id"] and after_reject["version"] == before["version"]

    client.post(f"/api/businesses/{planned}/roadmap/revisions/", format="json")
    second = data(client.get(f"/api/businesses/{planned}/roadmap/"))["proposals"][0]
    approved = data(client.post(f"/api/roadmap-versions/{second['id']}/approve/", format="json"))
    assert approved["status"] == "approved"
    current = data(client.get(f"/api/businesses/{planned}/roadmap/"))["current"]
    assert current["id"] == second["id"]
    assert RoadmapVersion.objects.get(id=before["id"]).status == "superseded"
    kept = BusinessTask.objects.get(id=completed["id"])
    assert kept.status == "completed" and kept.completed_at is not None
    assert BusinessTask.objects.filter(workspace_id=planned, title__startswith="Unblock:").exists()
    assert client.post(f"/api/roadmap-versions/{second['id']}/approve/", format="json").status_code == 409


def test_validate_plan_rejects_ungrounded_and_cyclic_tasks():
    plan = {
        "tasks": [
            {"temp_id": "T1", "title": "Grounded", "phase": "days_1_30", "due_start_day": 1, "due_end_day": 5, "dependencies": ["T2"], "source_refs": [{"type": "goal", "id": "plan_launch"}]},
            {"temp_id": "T2", "title": "Also grounded", "phase": "days_1_30", "due_start_day": 3, "due_end_day": 9, "dependencies": ["T1"], "source_refs": [{"type": "goal", "id": "plan_launch"}]},
            {"temp_id": "T3", "title": "Filler", "phase": "days_1_30", "due_start_day": 1, "due_end_day": 2, "dependencies": [], "source_refs": [{"type": "finding", "id": "made-up"}]},
        ]
    }
    valid, errors = validate_plan(plan, {("goal", "plan_launch")})
    assert [t["temp_id"] for t in valid] == ["T1", "T2"]
    assert all(t["dependencies"] == [] for t in valid)
    assert any("no valid source" in e for e in errors) and any("Circular" in e for e in errors)


def test_planner_without_analysis_creates_evidence_gathering_tasks():
    planner = Planner(profile={"classification": {"activity": {"primary": "food", "detail": "bakery"}}, "products": ["bread"], "stage": "pre_launch", "goals": ["plan_launch"]},
                      outputs={"market_research": {"status": "failed", "data": {"findings": []}}}, goals=["roadmap"], currency="INR")
    plan = planner.build()
    valid, errors = validate_plan(plan, planner.allowed_refs)
    assert len(valid) == len(plan["tasks"]) and not errors
    assert any("Collect local demand evidence" in t["title"] for t in valid)
