"""Append-only AuditLog service with recursive secret sanitization and failure safety (R4)."""

from __future__ import annotations

import logging
from typing import Any

from django.db import connection

from apps.accounts.models import AuditLog

logger = logging.getLogger(__name__)

REDACTED = "[REDACTED]"
SENSITIVE_KEY_TOKENS = (
    "password",
    "passwd",
    "token",
    "authorization",
    "api_key",
    "apikey",
    "secret",
    "cookie",
    "session",
    "credential",
)


def _is_sensitive_key(key: Any) -> bool:
    lowered = str(key).lower()
    return any(tok in lowered for tok in SENSITIVE_KEY_TOKENS)


def sanitize_metadata(value: Any, *, _depth: int = 0) -> Any:
    """Recursively redact sensitive keys in dicts, lists, query params, and exception info."""
    if _depth > 12:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if _is_sensitive_key(key_str):
                cleaned[key_str] = REDACTED
            else:
                cleaned[key_str] = sanitize_metadata(v, _depth=_depth + 1)
        return cleaned
    if isinstance(value, (list, tuple, set)):
        return [sanitize_metadata(item, _depth=_depth + 1) for item in value]
    if isinstance(value, BaseException):
        return {"exception_type": type(value).__name__, "message": str(value)[:300]}
    if isinstance(value, str):
        return value[:1000]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:500]


def _client_ip(request) -> str | None:
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    return (request.META.get("REMOTE_ADDR") or "").strip()[:45] or None


def record_audit(
    action: str,
    *,
    outcome: str = AuditLog.Outcome.SUCCESS,
    actor=None,
    actor_identifier: str = "",
    target_type: str = "",
    target_id: Any = "",
    workspace=None,
    request=None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog | None:
    """Record an append-only audit event safely. Never raises or masks caller errors."""
    try:
        resolved_actor = actor if (actor is not None and getattr(actor, "is_authenticated", False)) else None
        if not actor_identifier and resolved_actor is not None:
            actor_identifier = getattr(resolved_actor, "email", "") or str(resolved_actor.pk)
        safe_meta = sanitize_metadata(metadata or {})
        if not isinstance(safe_meta, dict):
            safe_meta = {"detail": safe_meta}
        request_id = getattr(request, "request_id", "") if request is not None else ""
        return AuditLog.objects.create(
            actor=resolved_actor,
            actor_identifier=(actor_identifier or "")[:254],
            action=action[:80],
            outcome=outcome,
            target_type=(target_type or "")[:60],
            target_id=str(target_id or "")[:120],
            workspace=workspace,
            request_id=str(request_id or "")[:64],
            ip_address=_client_ip(request),
            metadata=safe_meta,
        )
    except Exception:
        # Never mask 400/401/403/404 responses if audit storage fails; log safely without secrets.
        logger.exception("AuditLog write failed for action=%s outcome=%s", action, outcome)
        return None


def audit_table_available() -> bool:
    """Verify that the accounts_auditlog table exists in the active database."""
    try:
        return AuditLog._meta.db_table in connection.introspection.table_names()
    except Exception:
        logger.exception("Failed to inspect accounts_auditlog table availability")
        return False
