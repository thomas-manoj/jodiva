"""Authenticate Jodiva subscription API callers."""

from __future__ import annotations

import logging
import os

from fastapi import Header, HTTPException

from firebase_admin_app import ensure_firebase_admin

logger = logging.getLogger(__name__)


def _verify_bearer_uid(authorization: str) -> str:
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Empty bearer token")

    if not ensure_firebase_admin():
        raise HTTPException(
            status_code=503,
            detail="Firebase Admin not configured on server",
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


def _firebase_auth_user_exists(user_id: str) -> bool:
    if not ensure_firebase_admin():
        return False
    try:
        from firebase_admin import auth
    except ImportError:
        return False
    try:
        auth.get_user(user_id)
        return True
    except Exception:
        return False


def _user_allowed_for_payments(user_id: str) -> bool:
    if not ensure_firebase_admin():
        return False
    if _user_doc_exists(user_id):
        return True
    return _firebase_auth_user_exists(user_id)


def _require_firebase_for_subscriptions() -> None:
    if ensure_firebase_admin():
        return
    raise HTTPException(
        status_code=503,
        detail=(
            "Payments need Firebase Admin on the server. "
            "Set FIREBASE_SERVICE_ACCOUNT_JSON (service account JSON) "
            "in Render environment variables."
        ),
    )


async def require_subscription_user(
    x_jodiva_user_id: str = Header(..., alias="X-Jodiva-User-Id"),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> str:
    """
    Resolves the authenticated Firestore user id.

    - Optional ``Authorization: Bearer <id_token>`` when Firebase Admin is configured.
    - Always requires ``X-Jodiva-User-Id`` (Firebase Auth UID from the app).
    """
    user_id = x_jodiva_user_id.strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="X-Jodiva-User-Id required")

    _require_firebase_for_subscriptions()

    require_bearer = os.getenv("SUBSCRIPTION_REQUIRE_BEARER", "").strip() in (
        "1",
        "true",
        "yes",
    )

    if (
        authorization
        and authorization.lower().startswith("bearer ")
        and ensure_firebase_admin()
    ):
        token_uid = _verify_bearer_uid(authorization)
        if token_uid != user_id:
            raise HTTPException(status_code=403, detail="User id does not match token")
        return user_id

    if require_bearer:
        raise HTTPException(
            status_code=401,
            detail="Authorization Bearer token required",
        )

    if authorization and authorization.lower().startswith("bearer "):
        logger.info(
            "Bearer token present but skipped (verify only when Admin configured)"
        )

    if not _user_allowed_for_payments(user_id):
        raise HTTPException(
            status_code=401,
            detail="User not found. Sign in and ensure user_details/{your Auth UID} exists.",
        )

    return user_id