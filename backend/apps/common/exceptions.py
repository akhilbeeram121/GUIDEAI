"""Exception handling that maps errors to the response envelope.

Status codes follow PRD §18.3: 400 invalid fields, 401 unauthenticated,
404 missing or inaccessible objects, 409 idempotency conflicts, 429 rate limits.
"""

from __future__ import annotations

import logging
from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from apps.common.envelope import error_payload

logger = logging.getLogger(__name__)


class Conflict(exceptions.APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "The request conflicts with the current state of the resource."
    default_code = "conflict"


class ServiceUnavailable(exceptions.APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "A required service is unavailable."
    default_code = "service_unavailable"


def _flatten(detail: Any, field: str | None = None) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    if isinstance(detail, dict):
        for key, value in detail.items():
            child = key if field is None else f"{field}.{key}"
            if key in {"non_field_errors", "__all__"}:
                child = field
            errors.extend(_flatten(value, child))
    elif isinstance(detail, list):
        for index, item in enumerate(detail):
            if isinstance(item, (dict, list)) and not isinstance(item, exceptions.ErrorDetail):
                child = f"{field}[{index}]" if field else f"[{index}]"
                errors.extend(_flatten(item, child))
            else:
                errors.extend(_flatten(item, field))
    else:
        code = getattr(detail, "code", "invalid")
        entry: dict[str, Any] = {"code": str(code), "message": str(detail)}
        if field:
            entry["field"] = field
        errors.append(entry)
    return errors


def envelope_exception_handler(exc, context):
    if isinstance(exc, Http404):
        exc = exceptions.NotFound("Not found.")
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()
    elif isinstance(exc, DjangoValidationError):
        exc = exceptions.ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)

    response = drf_exception_handler(exc, context)
    if response is None:
        request = context.get("request")
        logger.exception(
            "Unhandled API error", extra={"request_id": getattr(request, "request_id", "-")}, exc_info=exc
        )
        return Response(
            error_payload([{"code": "server_error", "message": "An unexpected error occurred. Please retry."}]),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if isinstance(exc, exceptions.ValidationError):
        errors = _flatten(exc.detail)
    elif isinstance(exc, exceptions.Throttled):
        errors = [
            {
                "code": "rate_limited",
                "message": "Too many requests. Please wait before trying again.",
                "retry_after_seconds": exc.wait,
            }
        ]
    else:
        detail = getattr(exc, "detail", str(exc))
        code = getattr(detail, "code", None) or getattr(exc, "default_code", "error")
        errors = [{"code": str(code), "message": str(detail)}]

    response.data = error_payload(errors)
    return response
