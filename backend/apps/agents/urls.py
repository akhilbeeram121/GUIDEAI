from django.urls import path

from apps.agents import views

urlpatterns = [
    path("health/", views.HealthView.as_view(), name="health"),
    path("system/status/", views.SystemStatusView.as_view(), name="system-status"),
    path("agents/", views.AgentRegistryView.as_view(), name="agent-registry"),
    path("dev/search-failure/", views.DevSearchFailureView.as_view(), name="dev-search-failure"),
    path("businesses/<uuid:business_id>/analysis-runs/", views.AnalysisRunListCreateView.as_view(), name="analysis-runs"),
    path("businesses/<uuid:business_id>/executions/", views.ExecutionHistoryView.as_view(), name="executions"),
    path("analysis-runs/<uuid:run_id>/", views.AnalysisRunDetailView.as_view(), name="analysis-run-detail"),
    path("analysis-runs/<uuid:run_id>/retry/", views.AnalysisRunRetryView.as_view(), name="analysis-run-retry"),
    path("executions/<uuid:execution_id>/", views.ExecutionDetailView.as_view(), name="execution-detail"),
]
