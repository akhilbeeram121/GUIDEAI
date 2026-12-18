from django.urls import path

from apps.evidence import views

urlpatterns = [
    path("businesses/<uuid:business_id>/evidence/", views.EvidenceListView.as_view(), name="evidence-list"),
    path("businesses/<uuid:business_id>/market-findings/", views.MarketFindingListView.as_view(), name="market-findings"),
    path("businesses/<uuid:business_id>/competitors/", views.CompetitorListView.as_view(), name="competitor-list"),
    path("evidence/<uuid:evidence_id>/", views.EvidenceDetailView.as_view(), name="evidence-detail"),
    path("competitors/<uuid:competitor_id>/", views.CompetitorDetailView.as_view(), name="competitor-detail"),
]
