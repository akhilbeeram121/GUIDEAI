from __future__ import annotations

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.views import APIView

from apps.analytics.events import track
from apps.common.envelope import envelope
from apps.common.scoping import WorkspaceScopedMixin, owned
from apps.evidence.models import Competitor, MarketFinding, ResearchEvidence


class EvidenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResearchEvidence
        fields = [
            "id", "claim", "source_title", "url", "publisher", "source_type", "excerpt", "accessed_at", "published_at",
            "geographic_relevance", "confidence", "limitations", "query", "is_demo", "execution", "run",
        ]


class MarketFindingSerializer(serializers.ModelSerializer):
    evidence = EvidenceSerializer(many=True, read_only=True)

    class Meta:
        model = MarketFinding
        fields = ["id", "category", "finding", "label", "confidence", "assumptions", "evidence", "is_demo", "created_at", "execution"]


class CompetitorSerializer(serializers.ModelSerializer):
    evidence = EvidenceSerializer(many=True, read_only=True)

    class Meta:
        model = Competitor
        fields = [
            "id", "name", "location", "website", "products", "pricing_evidence", "channels", "target_customers", "positioning",
            "strengths", "weaknesses", "review_themes", "unknown_fields", "notes", "origin", "is_active", "evidence", "is_demo",
            "created_at", "updated_at", "removed_at",
        ]
        read_only_fields = ["id", "origin", "is_active", "evidence", "is_demo", "created_at", "updated_at", "removed_at", "unknown_fields", "pricing_evidence"]


class CompetitorWriteSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=2, max_length=200)
    location = serializers.CharField(max_length=200, required=False, allow_blank=True)
    website = serializers.URLField(max_length=500, required=False, allow_blank=True)
    products = serializers.ListField(child=serializers.CharField(max_length=120), required=False, max_length=20)
    channels = serializers.ListField(child=serializers.CharField(max_length=80), required=False, max_length=10)
    positioning = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    notes = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    price_notes = serializers.ListField(
        child=serializers.DictField(child=serializers.CharField(max_length=120)), required=False, max_length=20
    )


def _unknown_fields(competitor: Competitor) -> list[str]:
    unknown = []
    for field, label in (("location", "location"), ("website", "website"), ("products", "products"), ("pricing_evidence", "pricing"), ("channels", "channels"), ("positioning", "positioning")):
        if not getattr(competitor, field):
            unknown.append(label)
    unknown.append("reviews")
    return unknown


class EvidenceListView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=EvidenceSerializer(many=True), summary="Evidence records for this business")
    def get(self, request, business_id):
        qs = ResearchEvidence.objects.filter(workspace=self.get_workspace())
        source_type = request.query_params.get("source_type")
        if source_type:
            qs = qs.filter(source_type=source_type)
        return envelope(EvidenceSerializer(qs[:300], many=True).data)


class EvidenceDetailView(APIView):
    @extend_schema(responses=EvidenceSerializer, summary="One evidence record")
    def get(self, request, evidence_id):
        evidence = owned(ResearchEvidence, request, evidence_id)
        track("evidence_opened", user=request.user, workspace=evidence.workspace, source_type=evidence.source_type)
        return envelope(EvidenceSerializer(evidence).data)


class MarketFindingListView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=MarketFindingSerializer(many=True), summary="Saved market findings")
    def get(self, request, business_id):
        qs = MarketFinding.objects.filter(workspace=self.get_workspace()).prefetch_related("evidence")
        return envelope(MarketFindingSerializer(qs[:200], many=True).data)


class CompetitorListView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=CompetitorSerializer(many=True), summary="Managed competitor list")
    def get(self, request, business_id):
        qs = Competitor.objects.filter(workspace=self.get_workspace()).prefetch_related("evidence")
        if request.query_params.get("include_removed") != "true":
            qs = qs.filter(is_active=True)
        return envelope(CompetitorSerializer(qs, many=True).data)

    @extend_schema(request=CompetitorWriteSerializer, responses=CompetitorSerializer, summary="Add a competitor you know (user-provided)")
    def post(self, request, business_id):
        workspace = self.get_workspace()
        serializer = CompetitorWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        competitor = Competitor.objects.create(
            workspace=workspace,
            name=data["name"].strip(),
            location=data.get("location", ""),
            website=data.get("website", ""),
            products=data.get("products", []),
            channels=data.get("channels", []),
            positioning=data.get("positioning", ""),
            notes=data.get("notes", ""),
            pricing_evidence=[{"item": p.get("item", ""), "price_text": p.get("price_text", ""), "evidence_id": None, "label": "user_provided"} for p in data.get("price_notes", [])],
            origin=Competitor.Origin.USER,
        )
        competitor.unknown_fields = _unknown_fields(competitor)
        competitor.save(update_fields=["unknown_fields"])
        return envelope(CompetitorSerializer(competitor).data, status=status.HTTP_201_CREATED)


class CompetitorDetailView(APIView):
    @extend_schema(responses=CompetitorSerializer, summary="One competitor")
    def get(self, request, competitor_id):
        return envelope(CompetitorSerializer(owned(Competitor, request, competitor_id)).data)

    @extend_schema(request=CompetitorWriteSerializer, responses=CompetitorSerializer, summary="Edit or restore a competitor")
    def patch(self, request, competitor_id):
        competitor = owned(Competitor, request, competitor_id)
        if "restore" in request.data:
            competitor.is_active = True
            competitor.removed_at = None
            competitor.save(update_fields=["is_active", "removed_at", "updated_at"])
            return envelope(CompetitorSerializer(competitor).data)
        serializer = CompetitorWriteSerializer(data={"name": competitor.name, **request.data}, partial=True)
        serializer.is_valid(raise_exception=True)
        for field in ("name", "location", "website", "products", "channels", "positioning", "notes"):
            if field in serializer.validated_data:
                setattr(competitor, field, serializer.validated_data[field])
        competitor.unknown_fields = _unknown_fields(competitor)
        competitor.save()
        return envelope(CompetitorSerializer(competitor).data)

    @extend_schema(summary="Remove a competitor from the managed list (old reports keep their snapshot)")
    def delete(self, request, competitor_id):
        competitor = owned(Competitor, request, competitor_id)
        competitor.is_active = False
        competitor.removed_at = timezone.now()
        competitor.save(update_fields=["is_active", "removed_at", "updated_at"])
        return envelope({"removed": True, "id": str(competitor.id)})
