from __future__ import annotations

from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.analytics.events import track
from apps.common.envelope import envelope
from apps.common.exceptions import Conflict
from apps.common.scoping import WorkspaceScopedMixin, owned
from apps.integrations.connectors import ConnectorError, connector_for, to_rows
from apps.integrations.crypto import decrypt, encrypt
from apps.integrations.importer import ImportFileError, commit_batch, create_preview, normalise_rows, parse_csv, resolve_change
from apps.integrations.models import ImportBatch, ImportedTransaction, IntegrationConnection


class ConnectionSerializer(serializers.ModelSerializer):
    has_credentials = serializers.SerializerMethodField()
    source_key = serializers.CharField(read_only=True)

    class Meta:
        model = IntegrationConnection
        fields = [
            "id", "provider", "display_name", "status", "scopes", "account_label", "is_test_adapter", "connected_at",
            "disconnected_at", "last_synced_at", "last_error", "has_credentials", "source_key",
        ]

    def get_has_credentials(self, obj) -> bool:
        return bool(obj.credentials_encrypted)


class ConnectionCreateSerializer(serializers.Serializer):
    provider = serializers.ChoiceField(choices=IntegrationConnection.Provider.choices)
    display_name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    token = serializers.CharField(max_length=500, required=False, allow_blank=True, write_only=True)


class BatchSerializer(serializers.ModelSerializer):
    connection_name = serializers.CharField(source="connection.display_name", read_only=True)

    class Meta:
        model = ImportBatch
        fields = ["id", "connection", "connection_name", "status", "filename", "rows", "summary", "created_at", "committed_at"]


class PendingChangeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImportedTransaction
        fields = ["id", "source_key", "source_id", "last_values", "pending_change", "record", "last_seen_at"]


class ConnectionListView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=ConnectionSerializer(many=True), summary="Data sources (read-only)")
    def get(self, request, business_id):
        return envelope(
            {
                "connections": ConnectionSerializer(self.get_workspace().integrations.all(), many=True).data,
                "available_providers": [
                    {"provider": "csv_upload", "label": "CSV file import", "live": True, "scopes": ["read:file"]},
                    {
                        "provider": "sandbox_accounting",
                        "label": "Sandbox accounting connector (test adapter)",
                        "live": False,
                        "enabled": settings.GUIDAI["ENABLE_SANDBOX_CONNECTOR"],
                        "scopes": ["read:transactions"],
                        "note": "Test adapter with fixed sample data. A live accounting provider sandbox has not been selected; live verification is blocked.",
                    },
                ],
            }
        )

    @extend_schema(request=ConnectionCreateSerializer, responses=ConnectionSerializer, summary="Add a CSV source or connect the sandbox connector")
    def post(self, request, business_id):
        workspace = self.get_workspace()
        serializer = ConnectionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        provider = data["provider"]
        if provider == IntegrationConnection.Provider.CSV:
            connection = IntegrationConnection.objects.create(
                workspace=workspace, provider=provider, display_name=data.get("display_name") or "CSV import", scopes=["read:file"], created_by=request.user
            )
        else:
            if not settings.GUIDAI["ENABLE_SANDBOX_CONNECTOR"]:
                raise ValidationError({"provider": ["The sandbox connector is disabled in this environment."]})
            token = data.get("token") or ""
            connector = connector_for(provider, token)
            try:
                label = connector.verify()
            except ConnectorError as exc:
                raise ValidationError({"token": [str(exc)]})
            connection = IntegrationConnection.objects.create(
                workspace=workspace, provider=provider, display_name=data.get("display_name") or connector.display_name,
                scopes=list(connector.scopes), credentials_encrypted=encrypt(token), account_label=label,
                is_test_adapter=connector.is_test_adapter, created_by=request.user,
            )
        track("integration_connected", user=request.user, workspace=workspace, provider=provider)
        return envelope(ConnectionSerializer(connection).data, status=status.HTTP_201_CREATED)


class ConnectionDetailView(APIView):
    @extend_schema(responses=ConnectionSerializer, summary="One data source")
    def get(self, request, connection_id):
        return envelope(ConnectionSerializer(owned(IntegrationConnection, request, connection_id)).data)

    @extend_schema(summary="Disconnect: clears stored credentials and stops sync. Imported records are kept.")
    def delete(self, request, connection_id):
        connection = owned(IntegrationConnection, request, connection_id)
        connection.credentials_encrypted = ""
        connection.status = IntegrationConnection.Status.DISCONNECTED
        connection.disconnected_at = timezone.now()
        connection.save(update_fields=["credentials_encrypted", "status", "disconnected_at"])
        track("integration_disconnected", user=request.user, workspace=connection.workspace, provider=connection.provider)
        return envelope(ConnectionSerializer(connection).data)


class CsvPreviewView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "import"

    @extend_schema(summary="Upload a CSV and preview valid rows and line errors (nothing is written yet)")
    def post(self, request, connection_id):
        connection = owned(IntegrationConnection, request, connection_id)
        if connection.provider != IntegrationConnection.Provider.CSV:
            raise ValidationError({"connection": ["This source is not a CSV source."]})
        if connection.status != IntegrationConnection.Status.CONNECTED:
            raise Conflict("This source is disconnected.")
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": ["Attach a CSV file."]})
        if not upload.name.lower().endswith(".csv"):
            raise ValidationError({"file": ["The file must have a .csv extension."]})
        try:
            rows = parse_csv(upload.read(), connection.workspace.currency)
        except ImportFileError as exc:
            raise ValidationError({"file": [str(exc)]})
        batch = create_preview(connection, rows, user=request.user, filename=upload.name)
        track("import_previewed", user=request.user, workspace=connection.workspace, rows=len(rows))
        return envelope(BatchSerializer(batch).data, status=status.HTTP_201_CREATED)


class ConnectorSyncView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "import"

    @extend_schema(summary="Read transactions from the connector into an import preview (read-only)")
    def post(self, request, connection_id):
        connection = owned(IntegrationConnection, request, connection_id)
        if connection.provider == IntegrationConnection.Provider.CSV:
            raise ValidationError({"connection": ["Upload a file for CSV sources."]})
        if connection.status != IntegrationConnection.Status.CONNECTED or not connection.credentials_encrypted:
            raise Conflict("This connection is disconnected. Reconnect it to sync.")
        token = decrypt(connection.credentials_encrypted)
        if token is None:
            raise Conflict("Stored credentials could not be read. Disconnect and connect again.")
        try:
            transactions = connector_for(connection.provider, token).list_transactions()
        except ConnectorError as exc:
            connection.last_error = str(exc)[:500]
            connection.status = IntegrationConnection.Status.ERROR
            connection.save(update_fields=["last_error", "status"])
            raise ValidationError({"connection": [str(exc)]})
        rows = normalise_rows(to_rows(transactions), connection.workspace.currency)
        batch = create_preview(connection, rows, user=request.user, filename=f"{connection.display_name} sync")
        connection.last_synced_at = timezone.now()
        connection.last_error = ""
        connection.save(update_fields=["last_synced_at", "last_error"])
        track("import_previewed", user=request.user, workspace=connection.workspace, rows=len(rows))
        return envelope(BatchSerializer(batch).data, status=status.HTTP_201_CREATED)


class BatchDetailView(APIView):
    @extend_schema(responses=BatchSerializer, summary="Import preview or result")
    def get(self, request, batch_id):
        return envelope(BatchSerializer(owned(ImportBatch, request, batch_id)).data)


class BatchCommitView(APIView):
    @extend_schema(responses=BatchSerializer, summary="Write the confirmed valid new rows")
    def post(self, request, batch_id):
        batch = owned(ImportBatch, request, batch_id)
        if batch.connection.status != IntegrationConnection.Status.CONNECTED:
            raise Conflict("The source is disconnected; this preview can no longer be committed.")
        try:
            commit_batch(batch, request.user)
        except ValueError as exc:
            raise Conflict(str(exc))
        batch.refresh_from_db()
        track("import_committed", user=request.user, workspace=batch.workspace, rows=batch.summary.get("written", 0))
        return envelope(BatchSerializer(batch).data)


class BatchDiscardView(APIView):
    @extend_schema(summary="Discard an import preview")
    def post(self, request, batch_id):
        batch = owned(ImportBatch, request, batch_id)
        if batch.status != ImportBatch.Status.PREVIEW:
            raise Conflict("Only previews can be discarded.")
        batch.status = ImportBatch.Status.DISCARDED
        batch.save(update_fields=["status"])
        return envelope(BatchSerializer(batch).data)


class BatchListView(WorkspaceScopedMixin, APIView):
    @extend_schema(summary="Import history")
    def get(self, request, business_id):
        batches = ImportBatch.objects.filter(workspace=self.get_workspace()).select_related("connection")[:50]
        data = [
            {"id": str(b.id), "connection": b.connection.display_name, "status": b.status, "filename": b.filename, "summary": b.summary, "created_at": b.created_at, "committed_at": b.committed_at}
            for b in batches
        ]
        return envelope(data)


class PendingChangesView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=PendingChangeSerializer(many=True), summary="Imported transactions whose source values changed (flagged for review)")
    def get(self, request, business_id):
        qs = ImportedTransaction.objects.filter(workspace=self.get_workspace(), pending_change__isnull=False)
        return envelope(PendingChangeSerializer(qs, many=True).data)


class ResolveChangeView(APIView):
    @extend_schema(summary="Accept or dismiss a flagged change")
    def post(self, request, item_id):
        item = owned(ImportedTransaction, request, item_id)
        accept = bool(request.data.get("accept"))
        try:
            resolve_change(item, accept)
        except ValueError as exc:
            raise Conflict(str(exc))
        return envelope(PendingChangeSerializer(item).data)
