from django.urls import path

from apps.integrations import views

urlpatterns = [
    path("businesses/<uuid:business_id>/integrations/", views.ConnectionListView.as_view(), name="integration-list"),
    path("businesses/<uuid:business_id>/import-batches/", views.BatchListView.as_view(), name="import-batch-list"),
    path("businesses/<uuid:business_id>/import-changes/", views.PendingChangesView.as_view(), name="import-changes"),
    path("integrations/<uuid:connection_id>/", views.ConnectionDetailView.as_view(), name="integration-detail"),
    path("integrations/<uuid:connection_id>/csv-preview/", views.CsvPreviewView.as_view(), name="integration-csv-preview"),
    path("integrations/<uuid:connection_id>/sync/", views.ConnectorSyncView.as_view(), name="integration-sync"),
    path("import-batches/<uuid:batch_id>/", views.BatchDetailView.as_view(), name="import-batch-detail"),
    path("import-batches/<uuid:batch_id>/commit/", views.BatchCommitView.as_view(), name="import-batch-commit"),
    path("import-batches/<uuid:batch_id>/discard/", views.BatchDiscardView.as_view(), name="import-batch-discard"),
    path("import-changes/<uuid:item_id>/resolve/", views.ResolveChangeView.as_view(), name="import-change-resolve"),
]
