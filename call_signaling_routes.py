from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from fcm_push import (
    register_fcm_token,
    send_call_declined_push,
    send_call_ended_push,
    send_incoming_call_push,
)

router = APIRouter(prefix="/api/calls", tags=["calls"])
device_router = APIRouter(prefix="/api/devices", tags=["devices"])

_calls: dict[str, dict[str, Any]] = {}
_callee_ringing: dict[str, str] = {}
_users_in_call: dict[str, str] = {}


class InviteBody(BaseModel):
    caller_id: str
    callee_id: str
    camera_id: int = Field(default=1, ge=1)
    caller_name: str = ""
    callee_name: str = ""
    caller_profile: str = ""
    video_call: bool = False


class UserActionBody(BaseModel):
    user_id: str


class FcmTokenBody(BaseModel):
    user_id: str
    fcm_token: str
    platform: str = "android"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _serialize(call: dict[str, Any]) -> dict[str, Any]:
    return {
        "call_id": call["call_id"],
        "caller_id": call["caller_id"],
        "callee_id": call["callee_id"],
        "camera_id": call["camera_id"],
        "room_name": call["room_name"],
        "caller_name": call.get("caller_name", ""),
        "callee_name": call.get("callee_name", ""),
        "caller_profile": call.get("caller_profile", ""),
        "video_call": call.get("video_call", False),
        "status": call["status"],
        "updated_at": call["updated_at"],
    }


def _user_on_call(user_id: str) -> bool:
    return user_id in _users_in_call


@router.post("/invite")
def invite_call(body: InviteBody) -> dict[str, Any]:
    if body.callee_id in _callee_ringing:
        raise HTTPException(status_code=409, detail="Callee already has a ringing call")
    if _user_on_call(body.callee_id):
        raise HTTPException(
            status_code=409,
            detail="User is already on another call",
        )
    if _user_on_call(body.caller_id):
        raise HTTPException(
            status_code=409,
            detail="You are already on another call",
        )

    call_id = str(uuid.uuid4())
    call = {
        "call_id": call_id,
        "caller_id": body.caller_id,
        "callee_id": body.callee_id,
        "camera_id": body.camera_id,
        "room_name": f"call_{call_id}",
        "caller_name": body.caller_name,
        "callee_name": body.callee_name,
        "caller_profile": body.caller_profile,
        "video_call": body.video_call,
        "status": "ringing",
        "updated_at": _now(),
    }
    _calls[call_id] = call
    _callee_ringing[body.callee_id] = call_id

    try:
        send_incoming_call_push(
            callee_id=body.callee_id,
            caller_id=body.caller_id,
            call_id=call_id,
            camera_id=body.camera_id,
            room_name=call["room_name"],
            caller_name=body.caller_name or body.caller_id,
            callee_name=body.callee_name,
            caller_profile=body.caller_profile,
            video_call=body.video_call,
        )
    except Exception:
        # Call invite still works if FCM is not configured.
        pass

    return _serialize(call)


@device_router.post("/fcm-token")
def save_fcm_token(body: FcmTokenBody) -> dict[str, str]:
    register_fcm_token(body.user_id, body.fcm_token)
    return {"status": "ok"}


@router.get("/incoming/{callee_id}")
def incoming_call(callee_id: str) -> dict[str, Any]:
    call_id = _callee_ringing.get(callee_id)
    if not call_id:
        return {"call": None}

    call = _calls.get(call_id)
    if not call or call["status"] != "ringing":
        return {"call": None}

    return {"call": _serialize(call)}


@router.get("/{call_id}")
def get_call(call_id: str) -> dict[str, Any]:
    call = _calls.get(call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    return _serialize(call)


def _set_status(call_id: str, status: str) -> dict[str, Any]:
    call = _calls.get(call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")

    call["status"] = status
    call["updated_at"] = _now()

    if status != "ringing":
        _callee_ringing.pop(call["callee_id"], None)

    if status == "accepted":
        _users_in_call[call["caller_id"]] = call_id
        _users_in_call[call["callee_id"]] = call_id

    if status in ("ended", "cancelled", "rejected"):
        for uid in (call["caller_id"], call["callee_id"]):
            if _users_in_call.get(uid) == call_id:
                _users_in_call.pop(uid, None)

    return _serialize(call)


@router.post("/{call_id}/accept")
def accept_call(call_id: str, body: UserActionBody) -> dict[str, Any]:
    call = _calls.get(call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    if body.user_id != call["callee_id"]:
        raise HTTPException(status_code=403, detail="Only callee can accept")
    if call["status"] != "ringing":
        raise HTTPException(status_code=400, detail="Call is not ringing")
    return _set_status(call_id, "accepted")


@router.post("/{call_id}/reject")
def reject_call(call_id: str, body: UserActionBody) -> dict[str, Any]:
    call = _calls.get(call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    if body.user_id != call["callee_id"]:
        raise HTTPException(status_code=403, detail="Only callee can reject")
    if call["status"] != "ringing":
        raise HTTPException(status_code=400, detail="Call is not ringing")
    result = _set_status(call_id, "rejected")
    try:
        send_call_declined_push(caller_id=call["caller_id"], call_id=call_id)
        send_call_ended_push(user_id=call["callee_id"], call_id=call_id)
    except Exception:
        pass
    return result


@router.post("/{call_id}/cancel")
def cancel_call(call_id: str, body: UserActionBody) -> dict[str, Any]:
    call = _calls.get(call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    if body.user_id != call["caller_id"]:
        raise HTTPException(status_code=403, detail="Only caller can cancel")
    if call["status"] != "ringing":
        raise HTTPException(status_code=400, detail="Call is not ringing")
    return _set_status(call_id, "cancelled")


@router.post("/{call_id}/hangup")
def hangup_call(call_id: str, body: UserActionBody) -> dict[str, Any]:
    """Either party can end the call (ringing or connected)."""
    call = _calls.get(call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    if body.user_id not in (call["caller_id"], call["callee_id"]):
        raise HTTPException(status_code=403, detail="Not a participant")
    if call["status"] in ("ended", "cancelled", "rejected"):
        return _serialize(call)
    terminal = "cancelled" if call["status"] == "ringing" else "ended"
    other_id = (
        call["callee_id"]
        if body.user_id == call["caller_id"]
        else call["caller_id"]
    )
    result = _set_status(call_id, terminal)
    try:
        send_call_ended_push(user_id=other_id, call_id=call_id)
        send_call_ended_push(user_id=body.user_id, call_id=call_id)
    except Exception:
        pass
    return result