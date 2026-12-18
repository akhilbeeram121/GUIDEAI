"""Workspace and profile services (FR-001, FR-004, FR-005, FR-019)."""

from __future__ import annotations

import copy
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.analytics.events import track
from apps.businesses.models import BusinessProfile, ProfileVersion, Workspace
from apps.businesses.profile_schema import (
    FIELD_MAP,
    FactValidationError,
    canonical_dict,
    completeness,
    is_known,
    make_fact,
    normalise_value,
)


@transaction.atomic
def create_workspace(owner, *, name: str, currency: str = "INR", timezone_name: str = "Asia/Kolkata", locale: str = "en-IN") -> Workspace:
    workspace = Workspace.objects.create(owner=owner, name=name.strip(), currency=currency, timezone=timezone_name, locale=locale)
    BusinessProfile.objects.create(workspace=workspace, facts={}, onboarding_state={})
    from apps.conversations.onboarding import start_onboarding

    start_onboarding(workspace)
    track("workspace_created", user=owner, workspace=workspace)
    return workspace


def apply_corrections(workspace: Workspace, *, values: dict[str, Any], unknown: list[str], user) -> list[dict[str, Any]]:
    """Apply user corrections from the profile review form. Corrections override extraction (FR-005)."""
    profile = workspace.profile
    facts = copy.deepcopy(profile.facts)
    errors: dict[str, list[str]] = {}
    changes = []
    for key, raw in values.items():
        if key not in FIELD_MAP:
            errors[key] = ["Unknown profile field."]
            continue
        try:
            value = normalise_value(key, raw)
        except FactValidationError as exc:
            errors[key] = [exc.message]
            continue
        previous = facts.get(key, {}).get("value") if facts.get(key) else None
        if value is None:
            facts.pop(key, None)
        else:
            facts[key] = make_fact(value, source="correction", method="form")
        changes.append({"key": key, "label": FIELD_MAP[key].label, "previous": previous, "value": value})
    for key in unknown:
        if key not in FIELD_MAP:
            errors[key] = ["Unknown profile field."]
            continue
        previous = facts.get(key, {}).get("value") if facts.get(key) else None
        facts[key] = make_fact(None, status="unknown", source="correction", method="form")
        changes.append({"key": key, "label": FIELD_MAP[key].label, "previous": previous, "value": None, "status": "unknown"})
    if errors:
        raise ValidationError({"facts": errors})
    if changes:
        profile.facts = facts
        profile.draft_revision += 1
        profile.save(update_fields=["facts", "draft_revision", "updated_at"])
        workspace.save(update_fields=["updated_at"])
        track("profile_corrected", user=user, workspace=workspace, fields=len(changes))
    return changes


def latest_version(workspace: Workspace) -> ProfileVersion | None:
    return workspace.profile_versions.order_by("-revision").first()


def _diff_facts(old: dict[str, Any], new: dict[str, Any]) -> list[dict[str, Any]]:
    keys = sorted(set(old) | set(new))
    diff = []
    for key in keys:
        a = old.get(key) or {}
        b = new.get(key) or {}
        if (a.get("value"), a.get("status")) != (b.get("value"), b.get("status")):
            diff.append({"key": key, "label": FIELD_MAP[key].label if key in FIELD_MAP else key, "previous": a.get("value"), "value": b.get("value")})
    return diff


def confirm_profile(workspace: Workspace, user) -> ProfileVersion:
    profile = workspace.profile
    facts = profile.facts
    if not is_known(facts, "activity.primary"):
        raise ValidationError({"activity.primary": ["Add what the business does before confirming. Missing activity blocks analysis."]})
    previous = latest_version(workspace)
    if previous is not None and not _diff_facts(previous.facts, facts):
        return previous
    for _ in range(3):
        try:
            with transaction.atomic():
                revision = (workspace.profile_versions.aggregate(m=Max("revision"))["m"] or 0) + 1
                version = ProfileVersion.objects.create(
                    workspace=workspace,
                    revision=revision,
                    data=canonical_dict(facts),
                    facts=copy.deepcopy(facts),
                    completeness=completeness(facts),
                    change_summary=_diff_facts(previous.facts if previous else {}, facts),
                    confirmed_at=timezone.now(),
                    confirmed_by=user,
                )
                profile.based_on_version = version
                profile.save(update_fields=["based_on_version", "updated_at"])
                workspace.onboarding_status = Workspace.OnboardingStatus.CONFIRMED
                workspace.save(update_fields=["onboarding_status", "updated_at"])
                track("profile_confirmed", user=user, workspace=workspace, revision=revision)
                return version
        except IntegrityError:
            continue
    raise RuntimeError("Could not allocate a profile revision.")


def profile_state(workspace: Workspace) -> dict[str, Any]:
    profile = workspace.profile
    version = latest_version(workspace)
    has_changes = version is None or bool(_diff_facts(version.facts, profile.facts))
    return {
        "draft_revision": profile.draft_revision,
        "completeness": completeness(profile.facts),
        "latest_version": {
            "id": str(version.id),
            "revision": version.revision,
            "confirmed_at": version.confirmed_at.isoformat(),
            "completeness": version.completeness,
        }
        if version
        else None,
        "has_unconfirmed_changes": has_changes,
        "pending_changes": _diff_facts(version.facts, profile.facts) if version else [],
    }
