"""Trusted subscription plan configuration (never trust client prices)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PlanDefinition:
    plan_id: str
    plan_name: str
    price_inr: int
    validity_days: int
    features: tuple[str, ...]
    is_active: bool = True
    purchasable: bool = True


PLANS: dict[str, PlanDefinition] = {
    "free_trial": PlanDefinition(
        plan_id="free_trial",
        plan_name="Free Trial",
        price_inr=0,
        validity_days=7,
        purchasable=False,
        features=(
            "Browse profiles",
            "Limited profile interests",
            "Limited chat",
            "No audio calling",
        ),
    ),
    "basic": PlanDefinition(
        plan_id="basic",
        plan_name="Basic Membership",
        price_inr=199,
        validity_days=30,
        features=(
            "Browse unlimited profiles",
            "Send and receive interests",
            "Chat with accepted matches",
            "View profile details",
            "No audio calling",
        ),
    ),
    "premium": PlanDefinition(
        plan_id="premium",
        plan_name="Premium Membership",
        price_inr=399,
        validity_days=90,
        features=(
            "All Basic membership features",
            "Audio calling",
            "Priority profile visibility",
            "Enhanced match interaction",
            "Premium customer support",
        ),
    ),
}


def get_plan(plan_id: str) -> PlanDefinition | None:
    return PLANS.get(plan_id.strip())


def list_active_plans() -> list[PlanDefinition]:
    return [p for p in PLANS.values() if p.is_active]