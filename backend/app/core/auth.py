from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Literal

from fastapi import Depends, Header, HTTPException, status
from pydantic import BaseModel

from backend.app.core.config import Settings, get_settings

RoleName = Literal["demo", "analyst", "reviewer", "admin"]

ROLE_PERMISSIONS: dict[RoleName, set[str]] = {
    "demo": {"read_demo", "analyze"},
    "analyst": {"read_demo", "analyze", "read_analytics", "export_aggregate", "read_metrics"},
    "reviewer": {"read_demo", "analyze", "read_analytics", "read_metrics", "review", "blind_annotate"},
    "admin": {
        "read_demo",
        "analyze",
        "read_analytics",
        "export_aggregate",
        "export_raw_text",
        "read_metrics",
        "review",
        "blind_annotate",
        "adjudicate",
        "batch_jobs",
        "admin",
    },
}


class Actor(BaseModel):
    actor_id: str
    role: RoleName


def sign_session_token(actor_id: str, role: RoleName, secret: str, ttl_sec: int = 86400) -> str:
    payload = {"actor_id": actor_id, "role": role, "exp": int(time.time()) + ttl_sec}
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_session_token(token: str, secret: str) -> Actor:
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError("Invalid signature")
        padded = b64 + "=" * (-len(b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Expired token")
        return Actor(actor_id=payload["actor_id"], role=payload["role"])
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Invalid or expired session token."},
        ) from exc


def get_current_actor(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> Actor:
    # ponytail: prototype bearer token auth; upgrade path is OIDC/JWT issuer verification.
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTH_REQUIRED", "message": "Authorization Bearer token is required."},
        )
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_AUTH_HEADER", "message": "Expected 'Bearer <token>'."},
        )
    return verify_session_token(token.strip(), settings.medisense_auth_secret)


def require_permission(permission: str):
    def _dep(actor: Actor = Depends(get_current_actor)) -> Actor:
        if permission not in ROLE_PERMISSIONS.get(actor.role, set()):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "FORBIDDEN",
                    "message": f"Role '{actor.role}' lacks permission '{permission}'.",
                },
            )
        return actor

    return _dep
