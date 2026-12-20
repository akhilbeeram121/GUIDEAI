from django.urls import path

from apps.accessibility import views

urlpatterns = [
    path("accessibility/health/", views.AccessibilityHealthView.as_view(), name="accessibility-health"),
    path("accessibility/languages/", views.AccessibilityLanguagesView.as_view(), name="accessibility-languages"),
    path("accessibility/voices/", views.AccessibilityVoicesView.as_view(), name="accessibility-voices"),
    path("accessibility/transcribe/", views.TranscribeView.as_view(), name="accessibility-transcribe"),
    path("accessibility/speak/", views.SpeakView.as_view(), name="accessibility-speak"),
    path("accessibility/translate/", views.TranslateView.as_view(), name="accessibility-translate"),
    path("reports/<uuid:report_id>/translate/", views.ReportTranslateView.as_view(), name="report-translate"),
    path("reports/<uuid:report_id>/narrate/", views.ReportNarrateView.as_view(), name="report-narrate"),
    path("reports/<uuid:report_id>/summary/", views.ReportSummaryView.as_view(), name="report-summary"),
    path("reports/<uuid:report_id>/summary/narrate/", views.ReportSummaryNarrateView.as_view(), name="report-summary-narrate"),
]
