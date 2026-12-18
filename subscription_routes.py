"""Subscription + Razorpay membership APIs."""

from __future__ import annotations

import json
import logging
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from razorpay_routes import RAZORPAY_KEY_ID, _razorpay_client, _require_razorpay
from subscription_auth import require_subscription_user
from subscription_config import get_plan, list_active_plans
from subscription_payment import (
    assert_payment_captured_for_order,
    fetch_payment_details,
    verify_checkout_signature,
    verify_webhook_signature,
)
from subscription_store import (
    activate_subscription_for_order,
    build_access_payload,
    cancel_future_renewal,
    get_order,
    list_transactions,
    load_user_entitlement,
    plan_to_public,
    record_webhook_event,
    save_pending_order,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])

UserId = Annotated[str, Depends(require_subscription_user)]


class CreateOrderBody(BaseModel):
    plan_id: str = Field(min_length=1, alias="planId")

    model_config = {"populate_by_name": True}


class CreateOrderResponse(BaseModel):
    order_id: str
    amount: int
    currency: str
    key_id: str
    plan_id: str
    plan_name: str
    amount_inr: int


class VerifyPaymentBody(BaseModel):
    razorpay_payment_id: str = Field(min_length=1)
    razorpay_order_id: str = Field(min_length=1)
    razorpay_signature: str = Field(min_length=1)


@router.get("/plans")
def get_plans(_user_id: UserId) -> dict[str, Any]:
    plans = [plan_to_public(p) for p in list_active_plans()]
    return {"plans": plans}


@router.get("/current")
def get_current_subscription(user_id: UserId) -> dict[str, Any]:
    ent = load_user_entitlement(user_id)
    access = build_access_payload(user_id)
    return {"entitlement": ent, "access": access}


@router.get("/access")
def get_subscription_access(user_id: UserId) -> dict[str, Any]:
    return build_access_payload(user_id)


@router.get("/history")
def get_payment_history(user_id: UserId) -> dict[str, Any]:
    return {"transactions": list_transactions(user_id)}


@router.post("/create-order", response_model=CreateOrderResponse)
def create_subscription_order(body: CreateOrderBody, user_id: UserId) -> CreateOrderResponse:
    plan = get_plan(body.plan_id)
    if plan is None or not plan.is_active:
        raise HTTPException(status_code=404, detail="Plan not found")
    if not plan.purchasable or plan.price_inr <= 0:
        raise HTTPException(status_code=400, detail="Plan is not purchasable")

    amount_paise = plan.price_inr * 100
    if amount_paise < 100:
        raise HTTPException(status_code=400, detail="Invalid plan amount")

    receipt = f"sub_{user_id[:8]}_{plan.plan_id}_{uuid.uuid4().hex[:8]}"
    try:
        _require_razorpay()
        client = _razorpay_client()
        order = client.order.create(
            {
                "amount": amount_paise,
                "currency": "INR",
                "receipt": receipt[:40],
                "notes": {
                    "user_id": user_id,
                    "plan_id": plan.plan_id,
                },
            }
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Razorpay order failed: {exc}") from exc

    order_id = order["id"]
    save_pending_order(
        order_id=order_id,
        user_id=user_id,
        plan_id=plan.plan_id,
        amount_paise=amount_paise,
        currency=order.get("currency", "INR"),
    )

    return CreateOrderResponse(
        order_id=order_id,
        amount=int(order["amount"]),
        currency=order["currency"],
        key_id=RAZORPAY_KEY_ID,
        plan_id=plan.plan_id,
        plan_name=plan.plan_name,
        amount_inr=plan.price_inr,
    )


def _complete_paid_order(
    *,
    order_id: str,
    payment_id: str,
    payment_method: str | None,
    source: str,
) -> dict[str, Any]:
    order = get_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")

    user_id = order.get("userId")
    plan_id = order.get("planId")
    amount_paise = int(order.get("amountPaise") or 0)
    if not user_id or not plan_id:
        raise HTTPException(status_code=400, detail="Incomplete order record")

    plan = get_plan(str(plan_id))
    if plan is None:
        raise HTTPException(status_code=400, detail="Unknown plan on order")

    payment = fetch_payment_details(payment_id)
    method = assert_payment_captured_for_order(
        payment, order_id=order_id, amount_paise=amount_paise
    )
    method = payment_method or method

    return activate_subscription_for_order(
        order_id=order_id,
        user_id=str(user_id),
        plan_id=plan.plan_id,
        amount_inr=plan.price_inr,
        payment_id=payment_id,
        payment_method=method,
        source=source,
    )


@router.post("/verify-payment")
def verify_subscription_payment(body: VerifyPaymentBody, user_id: UserId) -> dict[str, Any]:
    verify_checkout_signature(
        order_id=body.razorpay_order_id,
        payment_id=body.razorpay_payment_id,
        signature=body.razorpay_signature,
    )

    order = get_order(body.razorpay_order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.get("userId") != user_id:
        raise HTTPException(status_code=403, detail="Order does not belong to user")

    activation = _complete_paid_order(
        order_id=body.razorpay_order_id,
        payment_id=body.razorpay_payment_id,
        payment_method=None,
        source="verify_payment",
    )

    return {"success": True, "activation": activation}


@router.post("/webhook")
async def razorpay_webhook(request: Request) -> dict[str, Any]:
    body = await request.body()
    signature = request.headers.get("X-Razorpay-Signature")
    verify_webhook_signature(body, signature)

    try:
        payload = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON") from exc

    event_id = (
        payload.get("event_id")
        or payload.get("id")
        or payload.get("event")
        or f"evt_{hash(body) & 0xFFFFFFFF:08x}"
    )
    event_type = payload.get("event", "")

    entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
    if not entity:
        payment_container = payload.get("payload", {}).get("payment")
        if isinstance(payment_container, dict):
            entity = payment_container.get("entity") or payment_container

    payment_id = entity.get("id") if isinstance(entity, dict) else None
    order_id = entity.get("order_id") if isinstance(entity, dict) else None
    status = entity.get("status") if isinstance(entity, dict) else None

    summary = {
        "event": event_type,
        "paymentId": payment_id,
        "orderId": order_id,
        "status": status,
    }

    if not record_webhook_event(str(event_id), summary):
        return {"success": True, "duplicate": True}

    should_process = event_type in (
        "payment.captured",
        "payment.authorized",
    ) or status in ("captured", "authorized")
    if not should_process:
        return {"success": True, "ignored": True, "event": event_type}

    if not payment_id or not order_id:
        logger.info("Webhook ignored (no payment/order): %s", summary)
        return {"success": True, "ignored": True}

    try:
        activation = _complete_paid_order(
            order_id=str(order_id),
            payment_id=str(payment_id),
            payment_method=entity.get("method") if isinstance(entity, dict) else None,
            source="webhook",
        )
        return {"success": True, "activation": activation}
    except HTTPException as exc:
        logger.warning("Webhook activation failed: %s %s", summary, exc.detail)
        return {"success": False, "detail": exc.detail}
    except Exception as exc:
        logger.exception("Webhook processing error: %s", exc)
        raise HTTPException(status_code=500, detail="Webhook processing failed") from exc


@router.post("/cancel")
def cancel_subscription(user_id: UserId) -> dict[str, str]:
    return cancel_future_renewal(user_id)