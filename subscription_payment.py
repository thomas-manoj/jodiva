"""Razorpay signature verification and payment status checks."""

from __future__ import annotations

import hashlib
import hmac
import os

from fastapi import HTTPException

from razorpay_routes import RAZORPAY_KEY_SECRET, _razorpay_client, _require_razorpay


def verify_checkout_signature(
    *, order_id: str, payment_id: str, signature: str
) -> None:
    _require_razorpay()
    payload = f"{order_id}|{payment_id}"
    expected = hmac.new(
        RAZORPAY_KEY_SECRET.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(status_code=400, detail="Invalid payment signature")


def verify_webhook_signature(body: bytes, signature: str | None) -> None:
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
    if not secret:
        raise HTTPException(status_code=500, detail="RAZORPAY_WEBHOOK_SECRET not set")
    if not signature:
        raise HTTPException(status_code=400, detail="Missing X-Razorpay-Signature")

    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(status_code=400, detail="Invalid webhook signature")


def fetch_payment_details(payment_id: str) -> dict:
    client = _razorpay_client()
    try:
        payment = client.payment.fetch(payment_id)
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Could not fetch payment: {exc}"
        ) from exc
    return payment


def assert_payment_captured_for_order(
    payment: dict, *, order_id: str, amount_paise: int
) -> str | None:
    status = (payment.get("status") or "").lower()
    if status not in ("captured", "authorized"):
        raise HTTPException(
            status_code=400,
            detail=f"Payment not successful (status={status})",
        )

    if payment.get("order_id") != order_id:
        raise HTTPException(status_code=400, detail="Payment order mismatch")

    paid_amount = int(payment.get("amount") or 0)
    if paid_amount != amount_paise:
        raise HTTPException(status_code=400, detail="Payment amount mismatch")

    method = payment.get("method")
    return str(method) if method else None