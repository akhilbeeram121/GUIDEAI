from __future__ import annotations

import pytest
from django.utils import timezone

from apps.agents.orchestrator import create_run
from apps.agents.serializers import AgentExecutionSerializer, AnalysisRunSerializer
from tests.conftest import bakery_onboarded


@pytest.mark.django_db
def test_duplicate_active_run_is_reused_across_tabs(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    from apps.accounts.models import User
    from apps.businesses.models import Workspace
    from apps.businesses.services import latest_version

    ws = Workspace.objects.get(id=business_id)
    user = User.objects.get(id=ws.owner_id)
    pv = latest_version(ws)
    assert pv is not None

    run1, created1 = create_run(
        workspace=ws, user=user, profile_version=pv, goals=["market"], question="demand?", request_key="tab-a", enqueue_job=False
    )
    run2, created2 = create_run(
        workspace=ws, user=user, profile_version=pv, goals=["market"], question="demand?", request_key="tab-b", enqueue_job=False
    )
    assert created1 is True
    assert created2 is False
    assert run1.id == run2.id


@pytest.mark.django_db
def test_error_classification_and_outdated_flag(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    from apps.accounts.models import User
    from apps.businesses.models import ProfileVersion, Workspace
    from apps.businesses.services import latest_version

    ws = Workspace.objects.get(id=business_id)
    user = User.objects.get(id=ws.owner_id)
    pv1 = latest_version(ws)
    assert pv1 is not None

    run, _ = create_run(workspace=ws, user=user, profile_version=pv1, goals=["competitors"], enqueue_job=False)
    comp = run.executions.get(agent_key="competitor_intelligence")
    comp.status = "needs_input"
    comp.missing_inputs = [{"field": "location.city", "question": "City?", "why": "Needed"}]
    comp.error = {"code": "missing_input", "message": "City required"}
    comp.save()

    serialized_exec = AgentExecutionSerializer(comp).data
    assert serialized_exec["error_category"] == "MISSING_REQUIRED_INPUT"
    assert serialized_exec["recovery_action"] == "fix_missing_details"

    assert AnalysisRunSerializer(run).data["is_outdated"] is False
    ProfileVersion.objects.create(workspace=ws, revision=pv1.revision + 1, data=pv1.data, facts=pv1.facts, confirmed_at=timezone.now(), confirmed_by=user)
    assert AnalysisRunSerializer(run).data["is_outdated"] is True
