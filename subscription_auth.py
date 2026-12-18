"""Authenticate Jodiva subscription API callers."""

from __future__ import annotations

import os

from fastapi import Header, HTTPException

from firebase_admin_app import ensure_firebase_admin


def _verify_bearer_uid(authorization: str) -> str:
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Empty bearer token")

    if not ensure_firebase_admin():
        raise HTTPException(
            status_code=503,
            detail="Firebase Admin not configured for token verification",
        )

    try:
        from firebase_admin import auth
    except ImportError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        decoded = auth.verify_id_token(token)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc

    uid = (decoded.get("uid") or "").strip()
    if not uid:
        raise HTTPException(status_code=401, detail="Token missing uid")
    return uid


def _user_doc_exists(user_id: str) -> bool:
    if not ensure_firebase_admin():
        return False
    try:
        from firebase_admin import firestore
    except ImportError:
        return False
    db = firestore.client()
    snap = db.collection("user_details").document(user_id).get()
    return snap.exists


async def require_subscription_user(
    x_jodiva_user_id: str = Header(..., alias="X-Jodiva-User-Id"),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> str:
    """
    Resolves the authenticated Firestore user id.

    - Google / Firebase Auth: send ``Authorization: Bearer <id_token>`` and matching
      ``X-Jodiva-User-Id`` (must equal token uid).
    - Email/password sessions: send ``X-Jodiva-User-Id`` only (user must exist in
      Firestore). Set ``SUBSCRIPTION_REQUIRE_BEARER=1`` to disable this path.
    """
    user_id = x_jodiva_user_id.strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="X-Jodiva-User-Id required")

    require_bearer = os.getenv("SUBSCRIPTION_REQUIRE_BEARER", "").strip() in (
        "1",
        "true",
        "yes",
    )

    if authorization and authorization.lower().startswith("bearer "):
        token_uid = _verify_bearer_uid(authorization)
        if token_uid != user_id:
            raise HTTPException(status_code=403, detail="User id does not match token")
        return user_id

    if require_bearer:
        raise HTTPException(
            status_code=401,
            detail="Authorization Bearer token required",
        )

    if not _user_doc_exists(user_id):
        raise HTTPException(status_code=401, detail="Unknown user")

    return user_id