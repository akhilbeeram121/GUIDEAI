"""Ownership scoping helpers. Every business record is reachable only through its owner (PRD §17.1, §21).

Objects owned by someone else are reported as 404 — the same as missing objects —
so IDs cannot be probed.
"""

from __future__ import annotations

from django.shortcuts import get_object_or_404

from apps.businesses.models import Workspace


def owned_workspace(request, workspace_id) -> Workspace:
    return get_object_or_404(Workspace.objects.select_related("profile"), id=workspace_id, owner=request.user)


class WorkspaceScopedMixin:
    workspace_url_kwarg = "business_id"

    def get_workspace(self) -> Workspace:
        if not hasattr(self, "_workspace"):
            self._workspace = owned_workspace(self.request, self.kwargs[self.workspace_url_kwarg])
        return self._workspace


def owned(model, request, pk, **extra):
    return get_object_or_404(model, pk=pk, workspace__owner=request.user, **extra)
