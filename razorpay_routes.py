from __future__ import annotations

import hashlib
import hmac
import os
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(tags=["payments"])

RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "").strip()
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "").strip()


def _require_razorpay() -> None:
    if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET:
        raise HTTPException(
            status_code=500,
            detail="Razorpay environment variables are missing",
        )


def _razorpay_client():
    _require_razorpay()
    try:
        import razorpay
    except ImportError as exc:
        raise HTTPException(
            status_code=500,
            detail="razorpay package not installed on server",
        ) from exc
    return razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))


class CreateOrderBody(BaseModel):
    amount: int = Field(ge=100, description="Amount in paise (min 100)")
    currency: str = Field(default="INR", min_length=3, max_length=3)
    receipt: str | None = Field(default=None, max_length=40)


class CreateOrderResponse(BaseModel):
    order_id: str
    amount: int
    currency: str
    key_id: str


class VerifyPaymentBody(BaseModel):
    razorpay_payment_id: str = Field(min_length=1)
    razorpay_order_id: str = Field(min_length=1)
    razorpay_signature: str = Field(min_length=1)


@router.post("/api/create-order", response_model=CreateOrderResponse)
def create_order(body: CreateOrderBody) -> CreateOrderResponse:
    receipt = body.receipt or f"jodiva_{uuid.uuid4().hex[:12]}"
    try:
        client = _razorpay_client()
        order = client.order.create(
            {
                "amount": body.amount,
                "currency": body.currency.upper(),
                "receipt": receipt,
            }
        )
        return CreateOrderResponse(
            order_id=order["id"],
            amount=int(order["amount"]),
            currency=order["currency"],
            key_id=RAZORPAY_KEY_ID,
        )
    except HTTPException:
        raise
    except Exception as exc:
        message = str(exc)
        if "authentication" in message.lower() or "unauthorized" in message.lower():
            raise HTTPException(status_code=401, detail="Razorpay authentication failed") from exc
        raise HTTPException(status_code=500, detail=f"Razorpay order failed: {message}") from exc


@router.post("/api/verify-payment")
def verify_payment(body: VerifyPaymentBody) -> dict[str, object]:
    _require_razorpay()

    payload = f"{body.razorpay_order_id}|{body.razorpay_payment_id}"
    expected = hmac.new(
        RAZORPAY_KEY_SECRET.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected, body.razorpay_signature):
        raise HTTPException(status_code=400, detail="Invalid payment signature")

    return {
        "success": True,
        "message": "Payment verified",
        "payment_id": body.razorpay_payment_id,
        "order_id": body.razorpay_order_id,
    }