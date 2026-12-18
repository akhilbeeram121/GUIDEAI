"""Encryption for integration credentials at rest (Fernet / AES-128-CBC + HMAC).

Set ``GUIDAI_ENCRYPTION_KEY`` (a Fernet key) in production. Without it a key is
derived from ``DJANGO_SECRET_KEY`` so development works, but rotating the secret
key then makes stored credentials unreadable (connections must be re-connected).
"""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _fernet() -> Fernet:
    key = settings.GUIDAI.get("ENCRYPTION_KEY")
    if key:
        return Fernet(key.encode() if isinstance(key, str) else key)
    derived = base64.urlsafe_b64encode(hashlib.sha256(("guidai-credentials:" + settings.SECRET_KEY).encode()).digest())
    return Fernet(derived)


def encrypt(value: str) -> str:
    if not value:
        return ""
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str | None:
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None
