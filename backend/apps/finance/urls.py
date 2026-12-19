from django.urls import path

from apps.finance import views

urlpatterns = [
    path("businesses/<uuid:business_id>/assumptions/", views.AssumptionListView.as_view(), name="assumption-list"),
    path("businesses/<uuid:business_id>/calculate/", views.CalculateView.as_view(), name="calculate"),
    path("businesses/<uuid:business_id>/sensitivity/", views.SensitivityView.as_view(), name="sensitivity"),
    path("businesses/<uuid:business_id>/loans/options/", views.LoanOptionsView.as_view(), name="loan-options"),
    path("businesses/<uuid:business_id>/financial-records/", views.RecordListView.as_view(), name="financial-records"),
    path("businesses/<uuid:business_id>/cash-book/", views.CashBookView.as_view(), name="cash-book"),
    path("businesses/<uuid:business_id>/cash-flow/", views.CashFlowView.as_view(), name="cash-flow"),
    path("businesses/<uuid:business_id>/performance/", views.PerformanceView.as_view(), name="performance"),
    path("businesses/<uuid:business_id>/growth-tracker/", views.GrowthTrackerView.as_view(), name="growth-tracker"),
    path("businesses/<uuid:business_id>/monthly-plans/", views.MonthlyPlanListView.as_view(), name="monthly-plans"),
    path("businesses/<uuid:business_id>/plan-vs-actual/", views.PlanVsActualView.as_view(), name="plan-vs-actual"),
    path("businesses/<uuid:business_id>/plan-vs-actual/flags/", views.PlanVsActualFlagsView.as_view(), name="plan-vs-actual-flags"),
    path("businesses/<uuid:business_id>/metrics/", views.MetricListView.as_view(), name="metric-list"),
    path("assumptions/<uuid:assumption_id>/", views.AssumptionDetailView.as_view(), name="assumption-detail"),
    path("financial-records/<uuid:record_id>/", views.RecordDetailView.as_view(), name="financial-record-detail"),
    path("monthly-plans/<uuid:plan_id>/", views.MonthlyPlanDetailView.as_view(), name="monthly-plan-detail"),
    path("metrics/<uuid:metric_id>/", views.MetricDetailView.as_view(), name="metric-detail"),
]
