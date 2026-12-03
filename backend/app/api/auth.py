from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app.core.auth import Actor, get_current_actor, sign_session_token
from backend.app.core.config import Settings, get_settings
from backend.app.schemas.review import AuthSessionRequest

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/session")
def create_session(req: AuthSessionRequest, settings: Settings = Depends(get_settings)):
    """Issue a prototype HMAC-signed session token for a role (demo/analyst/reviewer/admin)."""
    token = sign_session_token(req.actor_id, req.role, settings.medisense_auth_secret)
    return {
        "access_token": token,
        "token_type": "bearer",
        "actor_id": req.actor_id,
        "role": req.role,
        "notice": "Prototype role-based session token for research showcase.",
    }


@router.get("/me")
def get_me(actor: Actor = Depends(get_current_actor)):
    return actor
