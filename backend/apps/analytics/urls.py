from django.urls import path

from apps.analytics import views

urlpatterns = [
    path("businesses/<uuid:business_id>/trends/", views.TrendView.as_view(), name="trends"),
    path("businesses/<uuid:business_id>/forecasts/", views.ForecastView.as_view(), name="forecasts"),
]
