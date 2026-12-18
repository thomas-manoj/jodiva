"""Firestore persistence for subscriptions and payments."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException

from firebase_admin_app import ensure_firebase_admin
from subscription_config import PlanDefinition, get_plan

logger = logging.getLogger(__name__)


def _db():
    if not ensure_firebase_admin():
        raise HTTPException(
            status_code=503,
            detail="Firebase Admin not configured (Firestore writes disabled)",
        )
    from firebase_admin import firestore

    return firestore.client()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _to_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def plan_to_public(plan: PlanDefinition) -> dict[str, Any]:
    return {
        "planId": plan.plan_id,
        "planName": plan.plan_name,
        "price": plan.price_inr,
        "validityDays": plan.validity_days,
        "features": list(plan.features),
        "isActive": plan.is_active,
        "purchasable": plan.purchasable,
    }


def save_pending_order(
    *,
    order_id: str,
    user_id: str,
    plan_id: str,
    amount_paise: int,
    currency: str,
) -> None:
    db = _db()
    from firebase_admin import firestore

    db.collection("subscription_orders").document(order_id).set(
        {
            "orderId": order_id,
            "userId": user_id,
            "planId": plan_id,
            "amountPaise": amount_paise,
            "currency": currency,
            "status": "created",
            "createdAt": firestore.SERVER_TIMESTAMP,
        }
    )


def get_order(order_id: str) -> dict[str, Any] | None:
    db = _db()
    snap = db.collection("subscription_orders").document(order_id).get()
    if not snap.exists:
        return None
    data = snap.to_dict() or {}
    data["_id"] = snap.id
    return data


def mark_order_paid(
    order_id: str,
    *,
    payment_id: str,
    payment_method: str | None,
) -> bool:
    """Returns False if already paid (idempotent)."""
    db = _db()
    from firebase_admin import firestore

    ref = db.collection("subscription_orders").document(order_id)

    @firestore.transactional
    def _tx(transaction):
        snap = ref.get(transaction=transaction)
        if not snap.exists:
            return None, False
        data = snap.to_dict() or {}
        if data.get("status") == "paid":
            return data, False
        transaction.update(
            ref,
            {
                "status": "paid",
                "paymentId": payment_id,
                "paymentMethod": payment_method,
                "paidAt": firestore.SERVER_TIMESTAMP,
            },
        )
        return data, True

    transaction = db.transaction()
    before, updated = _tx(transaction)
    return updated


def record_webhook_event(event_id: str, payload_summary: dict[str, Any]) -> bool:
    """Returns True if this is a new event (process it). False if duplicate."""
    db = _db()
    from firebase_admin import firestore

    ref = db.collection("payment_webhook_events").document(event_id)

    @firestore.transactional
    def _tx(transaction):
        snap = ref.get(transaction=transaction)
        if snap.exists:
            return False
        transaction.set(
            ref,
            {
                "eventId": event_id,
                "receivedAt": firestore.SERVER_TIMESTAMP,
                "summary": payload_summary,
            },
        )
        return True

    transaction = db.transaction()
    return _tx(transaction)


def load_user_entitlement(user_id: str) -> dict[str, Any]:
    db = _db()
    snap = db.collection("user_details").document(user_id).get()
    if not snap.exists:
        return {
            "userId": user_id,
            "planId": "none",
            "status": "none",
        }
    data = snap.to_dict() or {}
    return {
        "userId": user_id,
        "planId": data.get("membership_plan_id") or "none",
        "status": data.get("membership_status") or "none",
        "startAt": data.get("membership_start_at"),
        "expiryAt": data.get("membership_expiry_at"),
        "trialUsed": data.get("trial_used") is True,
        "cancellationRequested": data.get("subscription_cancel_requested") is True,
    }


def _parse_expiry(value: Any) -> datetime | None:
    if value is None:
        return None
    if hasattr(value, "timestamp"):
        return datetime.fromtimestamp(value.timestamp(), tz=timezone.utc)
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc)
    return None


def compute_new_expiry(
    current_expiry: datetime | None, validity_days: int
) -> datetime:
    now = _utc_now()
    base = now
    if current_expiry and current_expiry > now:
        base = current_expiry
    return base.replace(microsecond=0) + timedelta(days=validity_days)


def _subscription_response_from_record(
    record: dict[str, Any], plan: PlanDefinition, amount_inr: int, payment_id: str, order_id: str
) -> dict[str, Any]:
    return {
        "subscriptionId": record.get("subscriptionId"),
        "planId": plan.plan_id,
        "planName": plan.plan_name,
        "amountInr": amount_inr,
        "startDate": _to_iso(_parse_expiry(record.get("startDate")) or _utc_now()),
        "expiryDate": _to_iso(_parse_expiry(record.get("expiryDate"))),
        "paymentId": payment_id,
        "orderId": order_id,
    }


def activate_subscription_for_order(
    *,
    order_id: str,
    user_id: str,
    plan_id: str,
    amount_inr: int,
    payment_id: str,
    payment_method: str | None,
    source: str,
) -> dict[str, Any]:
    """
    Idempotent: if order already linked to subscription, returns existing record.
    """
    plan = get_plan(plan_id)
    if plan is None or not plan.purchasable:
        raise HTTPException(status_code=400, detail="Invalid plan")

    order_data = get_order(order_id)
    if order_data is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order_data.get("userId") != user_id:
        raise HTTPException(status_code=403, detail="Order does not belong to user")
    if order_data.get("planId") != plan_id:
        raise HTTPException(status_code=400, detail="Plan mismatch on order")

    expected_paise = int(order_data.get("amountPaise") or 0)
    if expected_paise != plan.price_inr * 100:
        raise HTTPException(status_code=400, detail="Order amount mismatch")

    existing_sub_id = order_data.get("subscriptionId")
    if existing_sub_id:
        db = _db()
        sub_snap = db.collection("user_subscriptions").document(existing_sub_id).get()
        if sub_snap.exists:
            return _subscription_response_from_record(
                sub_snap.to_dict() or {},
                plan,
                amount_inr,
                payment_id,
                order_id,
            )

    db = _db()
    from firebase_admin import firestore

    order_ref = db.collection("subscription_orders").document(order_id)
    user_ref = db.collection("user_details").document(user_id)
    subscription_id = f"sub_{uuid.uuid4().hex[:20]}"
    tx_id = f"txn_{uuid.uuid4().hex[:20]}"

    @firestore.transactional
    def _tx(transaction):
        order_snap = order_ref.get(transaction=transaction)
        if not order_snap.exists:
            return None

        od = order_snap.to_dict() or {}
        sub_id = od.get("subscriptionId")
        if sub_id:
            sub_snap = (
                db.collection("user_subscriptions")
                .document(sub_id)
                .get(transaction=transaction)
            )
            if sub_snap.exists:
                return sub_snap.to_dict() | {"subscriptionId": sub_id}

        user_snap = user_ref.get(transaction=transaction)
        user_data = user_snap.to_dict() if user_snap.exists else {}
        current_expiry = _parse_expiry(user_data.get("membership_expiry_at"))
        start = _utc_now()
        expiry = compute_new_expiry(current_expiry, plan.validity_days)

        sub_payload = {
            "subscriptionId": subscription_id,
            "userId": user_id,
            "planId": plan.plan_id,
            "planName": plan.plan_name,
            "amount": amount_inr,
            "startDate": start,
            "expiryDate": expiry,
            "status": "active",
            "paymentId": payment_id,
            "orderId": order_id,
            "activatedVia": source,
            "createdAt": firestore.SERVER_TIMESTAMP,
        }

        txn_payload = {
            "transactionId": tx_id,
            "userId": user_id,
            "subscriptionId": subscription_id,
            "orderId": order_id,
            "paymentId": payment_id,
            "amount": amount_inr,
            "paymentStatus": "paid",
            "paymentMethod": payment_method,
            "createdAt": firestore.SERVER_TIMESTAMP,
        }

        transaction.set(
            db.collection("user_subscriptions").document(subscription_id),
            sub_payload,
        )
        transaction.set(
            db.collection("payment_transactions").document(tx_id),
            txn_payload,
        )
        transaction.set(
            user_ref,
            {
                "membership_plan_id": plan.plan_id,
                "membership_status": "active",
                "membership_start_at": start,
                "membership_expiry_at": expiry,
                "membership_updated_at": firestore.SERVER_TIMESTAMP,
            },
            merge=True,
        )
        transaction.update(
            order_ref,
            {
                "status": "paid",
                "paymentId": payment_id,
                "subscriptionId": subscription_id,
                "paidAt": firestore.SERVER_TIMESTAMP,
            },
        )
        return sub_payload | {"subscriptionId": subscription_id}

    transaction = db.transaction()
    result = _tx(transaction)
    if result is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return _subscription_response_from_record(
        result, plan, amount_inr, payment_id, order_id
    )


def list_transactions(user_id: str, limit: int = 50) -> list[dict[str, Any]]:
    db = _db()
    from firebase_admin import firestore

    try:
        query = (
            db.collection("payment_transactions")
            .where("userId", "==", user_id)
            .order_by("createdAt", direction=firestore.Query.DESCENDING)
            .limit(limit)
        )
        docs = list(query.stream())
    except Exception as exc:
        logger.warning("payment_transactions query failed (index?): %s", exc)
        query = (
            db.collection("payment_transactions")
            .where("userId", "==", user_id)
            .limit(limit)
        )
        docs = list(query.stream())

    items = []
    for doc in docs:
        data = doc.to_dict() or {}
        data["transactionId"] = doc.id
        items.append(data)
    return items


def cancel_future_renewal(user_id: str) -> dict[str, str]:
    db = _db()
    from firebase_admin import firestore

    db.collection("user_details").document(user_id).set(
        {
            "subscription_cancel_requested": True,
            "subscription_cancel_requested_at": firestore.SERVER_TIMESTAMP,
        },
        merge=True,
    )
    return {
        "message": "Cancellation recorded. Your current paid access remains until expiry.",
    }


def build_access_payload(user_id: str) -> dict[str, Any]:
    ent = load_user_entitlement(user_id)
    plan_id = ent.get("planId") or "none"
    status = ent.get("status") or "none"
    expiry = _parse_expiry(ent.get("expiryAt"))

    now = _utc_now()
    active = status == "active" and (expiry is None or expiry > now)
    if status == "active" and expiry and expiry <= now:
        status = "expired"
        active = False

    is_trial = active and plan_id == "free_trial"
    is_basic = active and plan_id == "basic"
    is_premium = active and plan_id == "premium"

    remaining_days = 0
    if active and expiry:
        delta = expiry - now
        remaining_days = max(0, delta.days + (1 if delta.seconds > 0 else 0))

    return {
        "userId": user_id,
        "planId": plan_id if active else ("none" if not active else plan_id),
        "status": status if active else ("expired" if status == "active" else status),
        "active": active,
        "expiryAt": _to_iso(expiry),
        "remainingDays": remaining_days,
        "trialUsed": ent.get("trialUsed") is True,
        "canViewProfile": True,
        "canSendMessage": is_trial or is_basic or is_premium,
        "isLimitedChat": is_trial,
        "canMakeAudioCall": is_premium,
        "hasPriorityVisibility": is_premium,
        "cancellationRequested": ent.get("cancellationRequested") is True,
    }