from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from fcm_push import send_chat_message_push

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatMessageNotifyBody(BaseModel):
    sender_id: str = Field(min_length=1)
    recipient_id: str = Field(min_length=1)
    message_text: str = Field(min_length=1)
    sender_name: str = ""
    sender_profile: str = ""
    chat_id: str = ""


@router.post("/notify")
def notify_chat_message(body: ChatMessageNotifyBody) -> dict[str, Any]:
    sent = send_chat_message_push(
        recipient_id=body.recipient_id,
        sender_id=body.sender_id,
        sender_name=body.sender_name,
        sender_profile=body.sender_profile,
        message_text=body.message_text,
        chat_id=body.chat_id,
    )
    return {"ok": sent}