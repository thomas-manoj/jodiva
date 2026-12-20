"""
Jodiva call API — LiveKit tokens + call signaling.

  uvicorn main:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import datetime
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from livekit import api
from pydantic import BaseModel, ConfigDict, Field, field_validator

from include_zovya_routes import include_zovya_routes

_ROOT = Path(__file__).resolve().parent
load_dotenv(_ROOT / ".env")

app = FastAPI(title="Jodiva")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

LIVEKIT_URL = os.getenv("LIVEKIT_URL")
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET")

include_zovya_routes(app)


class TokenRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    user_id: str = Field(min_length=1)
    call_id: str | None = None
    camera_id: int | None = Field(default=None, ge=1)

    @field_validator("user_id", mode="before")
    @classmethod
    def strip_user_id(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                raise ValueError("user_id cannot be empty")
            return stripped
        return value

    @field_validator("call_id", mode="before")
    @classmethod
    def normalize_call_id(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


def _room_name(call_id: str | None, camera_id: int | None) -> str:
    if call_id and call_id.strip():
        return f"call_{call_id.strip()}"
    if camera_id is not None and camera_id >= 1:
        return f"camera_{camera_id}"
    raise HTTPException(
        status_code=400,
        detail="Provide call_id (1:1 calls) or camera_id",
    )


@app.get("/")
def home():
    return {
        "message": "Jodiva call API",
        "routes": [
            "POST /api/stream/token",
            "POST /api/calls/invite",
            "GET /api/calls/incoming/{callee_id}",
            "POST /api/devices/fcm-token",
            "POST /api/create-order",
            "POST /api/verify-payment",
        ],
    }


@app.get("/health")
def health():
    from firebase_admin_app import firebase_admin_configured

    missing = []
    if not LIVEKIT_URL:
        missing.append("LIVEKIT_URL")
    if not LIVEKIT_API_KEY:
        missing.append("LIVEKIT_API_KEY")
    if not LIVEKIT_API_SECRET:
        missing.append("LIVEKIT_API_SECRET")
    firebase_ok = firebase_admin_configured()
    razorpay_ok = bool(
        os.getenv("RAZORPAY_KEY_ID", "").strip()
        and os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    )
    return {
        "ok": len(missing) == 0,
        "livekit_configured": len(missing) == 0,
        "firebase_admin_configured": firebase_ok,
        "razorpay_configured": razorpay_ok,
        "subscriptions_ready": firebase_ok and razorpay_ok,
        "missing_env": missing,
        "cwd": str(_ROOT),
    }


@app.post("/api/stream/token")
def generate_token(request: TokenRequest):
    if not all([LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET]):
        raise HTTPException(
            status_code=500,
            detail="LiveKit environment variables are missing",
        )

    identity = request.user_id
    room_name = _room_name(request.call_id, request.camera_id)

    token = (
        api.AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET)
        .with_identity(identity)
        .with_name(identity)
        .with_ttl(datetime.timedelta(minutes=10))
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room_name,
                can_publish=True,
                can_subscribe=True,
            )
        )
        .to_jwt()
    )

    return {
        "server_url": LIVEKIT_URL,
        "token": token,
        "room_name": room_name,
        "user_id": identity,
    }