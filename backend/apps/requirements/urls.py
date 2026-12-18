from django.urls import path

from apps.requirements import views

urlpatterns = [
    path("businesses/<uuid:business_id>/requirements/", views.BusinessRequirementsView.as_view(), name="business-requirements"),
    path("requirements-library/", views.LibraryListView.as_view(), name="requirements-library"),
    path("requirements-library/search/", views.LibrarySearchView.as_view(), name="requirements-library-search"),
]
