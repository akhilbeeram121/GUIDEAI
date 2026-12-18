from django.urls import path

from apps.tasks import views

urlpatterns = [
    path("businesses/<uuid:business_id>/tasks/", views.TaskListView.as_view(), name="task-list"),
    path("businesses/<uuid:business_id>/roadmap/", views.RoadmapView.as_view(), name="roadmap"),
    path("businesses/<uuid:business_id>/roadmap/versions/", views.RoadmapVersionListView.as_view(), name="roadmap-versions"),
    path("businesses/<uuid:business_id>/roadmap/revisions/", views.RoadmapRevisionView.as_view(), name="roadmap-revision"),
    path("tasks/<uuid:task_id>/", views.TaskDetailView.as_view(), name="task-detail"),
    path("roadmap-versions/<uuid:version_id>/", views.RoadmapVersionDetailView.as_view(), name="roadmap-version-detail"),
    path("roadmap-versions/<uuid:version_id>/approve/", views.RoadmapDecisionView.as_view(decision="approve"), name="roadmap-approve"),
    path("roadmap-versions/<uuid:version_id>/reject/", views.RoadmapDecisionView.as_view(decision="reject"), name="roadmap-reject"),
]
