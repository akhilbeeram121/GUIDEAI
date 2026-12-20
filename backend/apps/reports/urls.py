from django.urls import path

from apps.reports import views

urlpatterns = [
    path("businesses/<uuid:business_id>/reports/", views.ReportListView.as_view(), name="report-list"),
    path("businesses/<uuid:business_id>/reports/latest/", views.LatestReportView.as_view(), name="report-latest"),
    path("reports/compare/", views.ReportCompareView.as_view(), name="report-compare"),
    path("reports/<uuid:report_id>/", views.ReportDetailView.as_view(), name="report-detail"),
    path("reports/<uuid:report_id>/pdf/", views.ReportPdfView.as_view(), name="report-pdf"),
    path("businesses/<uuid:business_id>/viability/latest/", views.LatestViabilityView.as_view(), name="viability-latest"),
    path("businesses/<uuid:business_id>/viability/history/", views.ViabilityHistoryView.as_view(), name="viability-history"),
    path("analyses/<uuid:run_id>/viability/", views.AnalysisViabilityView.as_view(), name="analysis-viability"),
    path("analyses/<uuid:run_id>/viability/retry/", views.AnalysisViabilityRetryView.as_view(), name="analysis-viability-retry"),
]
