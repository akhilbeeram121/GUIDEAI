from django.urls import path

from apps.requirements import views

urlpatterns = [
    path("businesses/<uuid:business_id>/requirements/", views.BusinessRequirementsView.as_view(), name="business-requirements"),
    path("businesses/<uuid:business_id>/compliance/", views.ComplianceChecklistView.as_view(), name="business-compliance"),
    path("businesses/<uuid:business_id>/compliance/<slug:requirement_id>/", views.ComplianceChecklistDetailView.as_view(), name="business-compliance-detail"),
    path("businesses/<uuid:business_id>/support-centres/", views.SupportCentresView.as_view(), name="business-support-centres"),
    path("requirements-library/", views.LibraryListView.as_view(), name="requirements-library"),
    path("requirements-library/search/", views.LibrarySearchView.as_view(), name="requirements-library-search"),
]
