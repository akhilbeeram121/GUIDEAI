"""Request ID tracing, request timing logs and an opt-in CORS middleware."""

from __future__ import annotations

import contextvars
import logging
import re
import time
import uuid

from django.conf import settings
from django.http import HttpResponse

logger = logging.getLogger("guidai.request")

_request_id: contextvars.ContextVar[str] = contextvars.ContextVar("guidai_request_id", default="-")
_VALID_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def current_request_id() -> str:
    return _request_id.get()


class RequestIDLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = _request_id.get()
        return True


class RequestIDMiddleware:
    """Attach a request ID to every request/response and log durations (PRD §22 observability)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if _VALID_ID.match(incoming or "") else uuid.uuid4().hex
        request.request_id = request_id
        token = _request_id.set(request_id)
        started = time.perf_counter()
        try:
            response = self.get_response(request)
        finally:
            _request_id.reset(token)
        duration_ms = (time.perf_counter() - started) * 1000
        response["X-Request-ID"] = request_id
        if request.path.startswith("/api/"):
            logger.info(
                "%s %s -> %s in %.1fms",
                request.method,
                request.path,
                response.status_code,
                duration_ms,
                extra={"request_id": request_id},
            )
        return response


class SimpleCorsMiddleware:
    """Allow credentialed cross-origin calls only from explicitly configured origins.

    Local development uses the Vite proxy (same origin), so this is inactive unless
    ``GUIDAI_CORS_ALLOWED_ORIGINS`` is set for a split frontend/backend deployment.
    """

    allow_methods = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
    allow_headers = "Content-Type, X-CSRFToken, X-Request-ID, Idempotency-Key"

    def __init__(self, get_response):
        self.get_response = get_response
        self.allowed = set(getattr(settings, "CORS_ALLOWED_ORIGINS", []) or [])

    def __call__(self, request):
        origin = request.headers.get("Origin")
        allowed = bool(origin) and origin in self.allowed and request.path.startswith("/api/")
        if allowed and request.method == "OPTIONS" and "Access-Control-Request-Method" in request.headers:
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)
        if allowed:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Credentials"] = "true"
            response["Access-Control-Allow-Methods"] = self.allow_methods
            response["Access-Control-Allow-Headers"] = self.allow_headers
            response["Access-Control-Expose-Headers"] = "X-Request-ID, Content-Disposition"
            vary = response.get("Vary")
            response["Vary"] = f"{vary}, Origin" if vary else "Origin"
        return response
