"""Verify Firebase ID tokens (Google sign-in) using the Admin service account."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from firebase_admin_app import ensure_firebase_admin

router = APIRouter(prefix="/api/auth", tags=["auth"])


class VerifyGoogleRequest(BaseModel):
    id_token: str = Field(min_length=10)


@router.post("/verify-google")
def verify_google_token(body: VerifyGoogleRequest) -> dict:
    """
    Confirms the ID token was issued by project jodivamatrimony-93330 and the
    user signed in with Google (not anonymous / password-only).
    """
    if not ensure_firebase_admin():
        raise HTTPException(
            status_code=503,
            detail="Firebase Admin not configured. Set FIREBASE_SERVICE_ACCOUNT.",
        )

    try:
        from firebase_admin import auth
    except ImportError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        decoded = auth.verify_id_token(body.id_token)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc

    firebase_meta = decoded.get("firebase") or {}
    provider = firebase_meta.get("sign_in_provider")
    if provider != "google.com":
        raise HTTPException(
            status_code=403,
            detail="Sign-in must use a Google account",
        )

    email = (decoded.get("email") or "").strip()
    if not email:
        raise HTTPException(status_code=403, detail="Google account must include email")

    return {
        "uid": decoded.get("uid"),
        "email": email,
        "email_verified": bool(decoded.get("email_verified")),
        "name": decoded.get("name") or "",
        "picture": decoded.get("picture") or "",
    }