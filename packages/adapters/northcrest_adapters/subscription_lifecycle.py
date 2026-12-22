"""Apply one signed subscription event to the company it belongs to."""

import logging

from northcrest_core.subscription import PAID_TIERS, decide
from northcrest_db.entitlement_store import CustomerAlreadyAssigned, PlatformEntitlementStore

from northcrest_adapters.stripe_pay import tier_for_prices

log = logging.getLogger(__name__)


class SubscriptionLifecycle:
    def __init__(self, store: PlatformEntitlementStore) -> None:
        self._store = store

    def apply(self, change: dict) -> str:
        tenant_id = self._tenant(change)
        if not tenant_id:
            log.warning("stripe subscription for an unknown company")
            return "unknown"
        try:
            current = self._store.for_tenant(tenant_id)
            decision = decide(current, change, _resolved_tier(change))
            if not decision.write:
                if decision.result == "unmapped":
                    log.warning("stripe subscription price is not mapped to a plan")
                return decision.result
            self._store.apply_subscription(
                tenant_id,
                decision.plan_tier,
                decision.customer_id,
                None if decision.clear_subscription else decision.subscription_id,
                decision.status,
            )
            if decision.result == "unmapped":
                log.warning("stripe subscription price is not mapped to a plan")
            return decision.result
        except LookupError:
            log.warning("stripe subscription for a missing company")
            return "unknown"
        except CustomerAlreadyAssigned:
            log.warning("stripe customer already belongs to another company")
            return "conflict"

    def _tenant(self, change: dict) -> str:
        named = str(change.get("tenant_id") or "")
        if named:
            return named
        customer = str(change.get("customer_id") or "")
        if customer:
            found = self._store.tenant_for_customer(customer)
            if found:
                return found
        return self._store.tenant_for_subscription(str(change.get("subscription_id") or "")) or ""


def _resolved_tier(change: dict) -> str | None:
    priced = tier_for_prices(list(change.get("price_ids") or []))
    if priced:
        return priced
    explicit = str(change.get("plan_tier") or "")
    return explicit if explicit in PAID_TIERS else None
