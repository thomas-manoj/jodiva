from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

from firebase_admin_app import ensure_firebase_admin

import os

logger = logging.getLogger(__name__)

_firebase_app = None
_fcm_tokens: dict[str, str] = {}


def register_fcm_token(user_id: str, token: str) -> None:
    _fcm_tokens[user_id] = token


def resolve_fcm_token(user_id: str) -> str | None:
    token = _fcm_tokens.get(user_id)
    if token:
        return token
    if not ensure_firebase_admin():
        if not _ensure_firebase():
            return None
    try:
        from firebase_admin import firestore

        doc = firestore.client().collection("user_details").document(user_id).get()
        if doc.exists:
            data = doc.to_dict() or {}
            stored = data.get("fcm_token")
            if isinstance(stored, str) and stored.strip():
                _fcm_tokens[user_id] = stored.strip()
                return stored.strip()
    except Exception as exc:
        logger.error("FCM token Firestore lookup failed: %s", exc)
    return None

def _ensure_firebase() -> bool:
    global _firebase_app
    if _firebase_app is not None:
        return True

    path = os.environ.get("FIREBASE_SERVICE_ACCOUNT", "").strip().strip('"')
    if not path or not os.path.isfile(path):
        logger.warning(
            "FIREBASE_SERVICE_ACCOUNT not set or file missing; skipping FCM push"
        )
        return False

    try:
        import firebase_admin
        from firebase_admin import credentials

        cred = credentials.Certificate(path)
        _firebase_app = firebase_admin.initialize_app(cred)
        return True
    except Exception as exc:
        logger.error("Firebase Admin init failed: %s", exc)
        return False

def send_incoming_call_push(
    *,
    callee_id: str,
    caller_id: str,
    call_id: str,
    camera_id: int,
    room_name: str = "",
    caller_name: str = "",
    callee_name: str = "",
    caller_profile: str = "",
    video_call: bool = False,
) -> bool:
    token = resolve_fcm_token(callee_id)
    if not token:
        logger.info("No FCM token for %s", callee_id)
        return False

    if not ensure_firebase_admin():
        if not _ensure_firebase():
            return False

    try:
        from firebase_admin import messaging

        message = messaging.Message(
            notification=messaging.Notification(
                title="Incoming call",
                body=f"{caller_name or caller_id} is calling you",
            ),
            data={
                "type": "incoming_call",
                "call_id": call_id,
                "caller_id": caller_id,
                "callee_id": callee_id,
                "camera_id": str(camera_id),
                "room_name": room_name or f"call_{call_id}",
                "caller_name": caller_name or caller_id,
                "callee_name": callee_name,
                "caller_profile": caller_profile,
                "video_call": "true" if video_call else "false",
            },
            token=token,
            android=messaging.AndroidConfig(
                priority="high",
                notification=messaging.AndroidNotification(
                    channel_id="jodiva_incoming_calls",
                    priority="high",
                ),
            ),
        )
        messaging.send(message)
        return True
    except Exception as exc:
        logger.error("FCM send failed: %s", exc)
        return False


def send_call_ended_push(*, user_id: str, call_id: str) -> bool:
    token = resolve_fcm_token(user_id)
    if not token:
        return False

    if not ensure_firebase_admin():
        if not _ensure_firebase():
            return False

    try:
        from firebase_admin import messaging

        message = messaging.Message(
            data={
                "type": "call_ended",
                "call_id": call_id,
            },
            token=token,
            android=messaging.AndroidConfig(priority="high"),
        )
        messaging.send(message)
        return True
    except Exception as exc:
        logger.error("FCM call_ended send failed: %s", exc)
        return False


def send_call_declined_push(*, caller_id: str, call_id: str) -> bool:
    token = resolve_fcm_token(caller_id)
    if not token:
        return False

    if not ensure_firebase_admin():
        if not _ensure_firebase():
            return False

    try:
        from firebase_admin import messaging

        message = messaging.Message(
            data={
                "type": "call_declined",
                "call_id": call_id,
            },
            token=token,
            android=messaging.AndroidConfig(priority="high"),
        )
        messaging.send(message)
        return True
    except Exception as exc:
        logger.error("FCM call_declined send failed: %s", exc)
        return False


def send_chat_message_push(
    *,
    recipient_id: str,
    sender_id: str,
    sender_name: str,
    sender_profile: str,
    message_text: str,
    chat_id: str,
) -> bool:
    token = resolve_fcm_token(recipient_id)
    if not token:
        logger.info("No FCM token for chat recipient %s", recipient_id)
        return False

    if not ensure_firebase_admin():
        if not _ensure_firebase():
            return False

    preview = (message_text or "").strip()
    if len(preview) > 160:
        preview = preview[:157] + "..."
    title = (sender_name or "").strip() or "New message"

    try:
        from firebase_admin import messaging

        message = messaging.Message(
            notification=messaging.Notification(title=title, body=preview),
            data={
                "type": "chat_message",
                "sender_id": sender_id,
                "recipient_id": recipient_id,
                "sender_name": sender_name or sender_id,
                "sender_profile": sender_profile or "",
                "message_text": preview,
                "chat_id": chat_id or "",
            },
            token=token,
            android=messaging.AndroidConfig(
                priority="high",
                notification=messaging.AndroidNotification(
                    channel_id="jodiva_messages",
                    priority="high",
                ),
            ),
        )
        messaging.send(message)
        return True
    except Exception as exc:
        logger.error("FCM chat_message send failed: %s", exc)
        return False