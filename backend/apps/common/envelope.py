"""Consistent JSON response envelope (PRD §18.1).

Every JSON API response has the shape::

    {"request_id": "...", "status": "success" | "error", "data": ..., "warnings": [...], "errors": [...]}

Views return plain data (``Response(data)``) or use :func:`envelope` to attach
warnings. Errors are produced by :mod:`apps.common.exceptions`.
"""

from __future__ import annotations

from typing import Any

from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

ENVELOPE_MARKER = "__guidai_envelope__"


def envelope(data: Any = None, *, warnings: list[Any] | None = None, status: int = 200, headers=None) -> Response:
    payload = {ENVELOPE_MARKER: True, "data": data, "warnings": list(warnings or []), "errors": []}
    return Response(payload, status=status, headers=headers)


def error_payload(errors: list[dict[str, Any]], *, warnings: list[Any] | None = None) -> dict[str, Any]:
    return {ENVELOPE_MARKER: True, "data": None, "warnings": list(warnings or []), "errors": errors, "is_error": True}


class EnvelopeJSONRenderer(JSONRenderer):
    """Wrap payloads in the GuidAI envelope with the request ID."""

    def render(self, data, accepted_media_type=None, renderer_context=None):
        renderer_context = renderer_context or {}
        request = renderer_context.get("request")
        response = renderer_context.get("response")
        request_id = getattr(request, "request_id", None) if request is not None else None
        if request_id is None and request is not None:
            request_id = getattr(getattr(request, "_request", None), "request_id", None)

        status_code = getattr(response, "status_code", 200) if response is not None else 200
        if isinstance(data, dict) and data.get(ENVELOPE_MARKER):
            is_error = bool(data.get("is_error")) or status_code >= 400
            wrapped = {
                "request_id": request_id,
                "status": "error" if is_error else "success",
                "data": data.get("data"),
                "warnings": data.get("warnings", []),
                "errors": data.get("errors", []),
            }
        else:
            is_error = status_code >= 400
            wrapped = {
                "request_id": request_id,
                "status": "error" if is_error else "success",
                "data": None if is_error else data,
                "warnings": [],
                "errors": [] if not is_error else [{"code": "error", "message": str(data)}],
            }
        return super().render(wrapped, accepted_media_type, renderer_context)
