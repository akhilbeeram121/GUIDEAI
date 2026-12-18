from __future__ import annotations

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from apps.agents.models import AgentExecution, ExecutionStatus
from apps.common.envelope import envelope
from apps.common.scoping import WorkspaceScopedMixin
from apps.requirements.services import active_entries, coverage_info, search_passages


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
