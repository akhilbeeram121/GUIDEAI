from __future__ import annotations

from datetime import date

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.views import APIView

from apps.accounts.audit_service import record_audit
from apps.accounts.models import AuditLog
from apps.agents.models import AgentExecution, ExecutionStatus
from apps.businesses.profile_schema import canonical_dict
from apps.common.envelope import envelope
from apps.common.scoping import WorkspaceScopedMixin
from apps.common.throttles import UserScopedThrottle
from apps.requirements.models import ComplianceChecklistItem
from apps.requirements.rules import (
    SUPPORTED_BUSINESS_TYPES,
    detect_business_type,
    get_requirements,
    load_compliance_rules,
)
from apps.requirements.services import active_entries, coverage_info, search_passages
from apps.requirements.support_centres import match_support_centres


class BusinessRequirementsView(WorkspaceScopedMixin, APIView):
    @extend_schema(summary="Latest requirements checklist for this business")
    def get(self, request, business_id):
        execution = (
            AgentExecution.objects.filter(
                workspace=self.get_workspace(), agent_key="business_requirements", is_current=True,
                status__in=[ExecutionStatus.COMPLETED, ExecutionStatus.PARTIAL, ExecutionStatus.NEEDS_INPUT],
            )
            .exclude(run=None)
            .order_by("-finished_at")
            .first()
        )
        if execution is None:
            return envelope({"available": False, "message": "No requirements check has run yet."})
        return envelope({"available": True, "execution_id": str(execution.id), "status": execution.status, "finished_at": execution.finished_at, **execution.output.get("data", {})})


class LibraryListView(APIView):
    @extend_schema(summary="Reviewed requirements library with review dates")
    def get(self, request):
        entries = active_entries()
        for entry in entries:
            entry.pop("passages", None)
            entry.pop("rule_params", None)
        return envelope({"coverage": coverage_info(), "entries": entries})


class LibrarySearchView(APIView):
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "search"

    @extend_schema(
        parameters=[
            OpenApiParameter("q", str, required=True),
            OpenApiParameter("activity", str),
            OpenApiParameter("state", str),
            OpenApiParameter("country", str),
        ],
        summary="Search reviewed passages (RAG retrieval). Returns a coverage gap when nothing matches.",
    )
    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        if len(query) < 2:
            raise ValidationError({"q": ["Enter a question or keywords to search."]})
        if len(query) > 300:
            raise ValidationError({"q": ["Keep the search under 300 characters."]})
        result = search_passages(
            active_entries(),
            query,
            activity=request.query_params.get("activity") or None,
            state=request.query_params.get("state") or None,
            country=request.query_params.get("country") or "India",
        )
        return envelope(result)


class ChecklistItemUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ComplianceChecklistItem.ProgressStatus.choices, required=False)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    document_checklist = serializers.DictField(child=serializers.BooleanField(), required=False)
    needs_review = serializers.BooleanField(required=False)


def _merge_checklist(workspace, rules_list: list[dict]) -> tuple[list[dict], dict]:
    items = {
        item.requirement_id: item
        for item in ComplianceChecklistItem.objects.filter(workspace=workspace)
    }
    merged = []
    counts = {"total": 0, "completed": 0, "in_progress": 0, "submitted": 0, "blocked": 0, "not_started": 0, "not_applicable": 0}
    for rule in rules_list:
        rid = rule["requirement_id"]
        item = items.get(rid)
        rule_verified = date.fromisoformat(rule["verified_at"])
        needs_review = False
        if item is not None:
            needs_review = item.needs_review or (item.last_verified_at is not None and item.last_verified_at < rule_verified)
            if needs_review and not item.needs_review:
                item.needs_review = True
                item.save(update_fields=["needs_review", "updated_at"])
            progress = {
                "status": item.status,
                "notes": item.notes,
                "document_checklist": item.document_checklist or {},
                "started_at": item.started_at.isoformat() if item.started_at else None,
                "submitted_at": item.submitted_at.isoformat() if item.submitted_at else None,
                "completed_at": item.completed_at.isoformat() if item.completed_at else None,
                "last_verified_at": item.last_verified_at.isoformat() if item.last_verified_at else None,
                "needs_review": needs_review,
                "updated_at": item.updated_at.isoformat(),
            }
        else:
            default_status = "not_applicable" if rule["status"] == "not_applicable" else "not_started"
            progress = {
                "status": default_status,
                "notes": "",
                "document_checklist": {},
                "started_at": None,
                "submitted_at": None,
                "completed_at": None,
                "last_verified_at": None,
                "needs_review": False,
                "updated_at": None,
            }
        pstatus = progress["status"]
        if pstatus != "not_applicable":
            counts["total"] += 1
        if pstatus in counts:
            counts[pstatus] += 1
        merged.append({**rule, "progress": progress})
    counts["completion_pct"] = round((counts["completed"] / counts["total"]) * 100) if counts["total"] else 0
    return merged, counts


class ComplianceChecklistView(WorkspaceScopedMixin, APIView):
    @extend_schema(summary="Deterministic compliance checklist across 8+ business types with persisted progress")
    def get(self, request, business_id):
        workspace = self.get_workspace()
        profile = canonical_dict(workspace.profile.facts) if hasattr(workspace, "profile") else {}
        requested_type = request.query_params.get("business_type") or None
        if requested_type and requested_type not in SUPPORTED_BUSINESS_TYPES:
            raise ValidationError({"business_type": [f"Unsupported business type '{requested_type}'."]})
        btype = requested_type or detect_business_type(profile)
        rules_list = get_requirements(profile, business_type=btype)
        merged, summary = _merge_checklist(workspace, rules_list)
        centres = match_support_centres(profile, business_type=btype)
        library_meta = load_compliance_rules()
        return envelope({
            "business_type": btype,
            "supported_business_types": library_meta["business_types"],
            "summary": summary,
            "items": merged,
            "support_centres": centres,
            "disclaimer": (
                "General guidance based on reviewed official sources. "
                "It is not a legal determination and does not guarantee registration or scheme approval."
            ),
        })


class ComplianceChecklistDetailView(WorkspaceScopedMixin, APIView):
    @extend_schema(summary="Retrieve one compliance requirement and its persisted checklist progress")
    def get(self, request, business_id, requirement_id):
        workspace = self.get_workspace()
        profile = canonical_dict(workspace.profile.facts) if hasattr(workspace, "profile") else {}
        btype = request.query_params.get("business_type") or detect_business_type(profile)
        rules_list = get_requirements(profile, business_type=btype)
        merged, _ = _merge_checklist(workspace, rules_list)
        match = next((r for r in merged if r["requirement_id"] == requirement_id), None)
        if match is None:
            raise NotFound("Compliance requirement not found.")
        return envelope(match)

    @extend_schema(request=ChecklistItemUpdateSerializer, summary="Update checklist progress, documents, or notes")
    def patch(self, request, business_id, requirement_id):
        workspace = self.get_workspace()
        profile = canonical_dict(workspace.profile.facts) if hasattr(workspace, "profile") else {}
        library_meta = load_compliance_rules()
        rule = next((r for r in library_meta["rules"] if r["requirement_id"] == requirement_id), None)
        if rule is None:
            raise NotFound("Compliance requirement not found.")

        serializer = ChecklistItemUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        btype = detect_business_type(profile)
        evaluated = next((r for r in get_requirements(profile, business_type=btype) if r["requirement_id"] == requirement_id), None)
        applicability = evaluated["status"] if evaluated else rule["applicability"]

        item, _ = ComplianceChecklistItem.objects.get_or_create(
            workspace=workspace,
            requirement_id=requirement_id,
            defaults={
                "applicability": applicability,
                "last_verified_at": date.fromisoformat(rule["verified_at"]),
            },
        )
        now = timezone.now()
        if "status" in validated:
            new_status = validated["status"]
            item.status = new_status
            if new_status == ComplianceChecklistItem.ProgressStatus.IN_PROGRESS and item.started_at is None:
                item.started_at = now
            elif new_status == ComplianceChecklistItem.ProgressStatus.SUBMITTED:
                if item.started_at is None:
                    item.started_at = now
                if item.submitted_at is None:
                    item.submitted_at = now
            elif new_status == ComplianceChecklistItem.ProgressStatus.COMPLETED:
                if item.started_at is None:
                    item.started_at = now
                if item.completed_at is None:
                    item.completed_at = now
        if "notes" in validated:
            item.notes = validated["notes"]
        if "document_checklist" in validated:
            merged_docs = dict(item.document_checklist or {})
            merged_docs.update(validated["document_checklist"])
            item.document_checklist = merged_docs
        if "needs_review" in validated:
            item.needs_review = validated["needs_review"]
        item.applicability = applicability
        item.last_verified_at = date.fromisoformat(rule["verified_at"])
        item.save()
        record_audit(
            "compliance.status_changed",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="compliance_item",
            target_id=requirement_id,
            workspace=workspace,
            request=request,
            metadata={"status": item.status},
        )

        rules_list = get_requirements(profile, business_type=btype)
        merged, _ = _merge_checklist(workspace, rules_list)
        updated = next((r for r in merged if r["requirement_id"] == requirement_id), None)
        return envelope(updated)


class SupportCentresView(WorkspaceScopedMixin, APIView):
    @extend_schema(summary="Nearby incubators, DICs, and MSME support centres from curated official directory")
    def get(self, request, business_id):
        workspace = self.get_workspace()
        profile = canonical_dict(workspace.profile.facts) if hasattr(workspace, "profile") else {}
        btype = request.query_params.get("business_type") or detect_business_type(profile)
        centres = match_support_centres(profile, business_type=btype)
        return envelope({"business_type": btype, "centres": centres})
