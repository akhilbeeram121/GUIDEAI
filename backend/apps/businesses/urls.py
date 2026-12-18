from django.urls import path

from apps.businesses import views

urlpatterns = [
    path("profile-schema/", views.ProfileSchemaView.as_view(), name="profile-schema"),
    path("businesses/", views.WorkspaceListView.as_view(), name="business-list"),
    path("businesses/<uuid:business_id>/", views.WorkspaceDetailView.as_view(), name="business-detail"),
    path("businesses/<uuid:business_id>/overview/", views.OverviewView.as_view(), name="business-overview"),
    path("businesses/<uuid:business_id>/profile/confirm/", views.ProfileConfirmView.as_view(), name="profile-confirm"),
    path("businesses/<uuid:business_id>/profile/versions/", views.ProfileVersionListView.as_view(), name="profile-versions"),
    path("businesses/<uuid:business_id>/profile/versions/<uuid:version_id>/", views.ProfileVersionDetailView.as_view(), name="profile-version-detail"),
]
