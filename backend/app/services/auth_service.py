from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid

from backend.app.core.config import Settings


def authenticate(settings: Settings, username: str, password: str) -> bool:
    expected_user = settings.web_username.encode("utf-8")
    expected_password = settings.web_password.encode("utf-8")
    return hmac.compare_digest(username.encode("utf-8"), expected_user) and hmac.compare_digest(
        password.encode("utf-8"),
        expected_password,
    )


def create_access_token(settings: Settings, username: str) -> tuple[str, int]:
    ttl_seconds = settings.web_token_ttl_minutes * 60
    payload = {
        "sub": username,
        "exp": int(time.time()) + ttl_seconds,
        "nonce": uuid.uuid4().hex,
    }
    payload_bytes = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    payload_part = _base64url(payload_bytes)
    signature_part = _sign(settings, payload_part)
    return f"{payload_part}.{signature_part}", ttl_seconds


def verify_access_token(settings: Settings, token: str) -> str | None:
    try:
        payload_part, signature_part = token.split(".", 1)
        expected_signature = _sign(settings, payload_part)
        if not hmac.compare_digest(signature_part, expected_signature):
            return None
        payload = json.loads(_base64url_decode(payload_part).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        username = str(payload.get("sub", ""))
        return username if username == settings.web_username else None
    except Exception:
        return None


def _sign(settings: Settings, payload_part: str) -> str:
    digest = hmac.new(
        settings.web_token_secret.encode("utf-8"),
        payload_part.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return _base64url(digest)


def _base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _base64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode((value + padding).encode("ascii"))
