"""Checkout and billing portal for the signed-in company's own plan."""

from northcrest_core.subscription import PAID_TIERS, can_start_checkout
from northcrest_db.entitlement_store import CustomerAlreadyAssigned, PlatformEntitlementStore
from northcrest_db.subscription_checkout_store import SubscriptionCheckoutStore

from northcrest_adapters.stripe_billing import PlanNotConfigured, ProductSubscriptionBilling
from northcrest_adapters.subscription_checkout import SubscriptionAlreadyPaid, SubscriptionCheckout


class SubscriptionRejected(Exception):
    """The owner cannot start this billing action."""

    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


class SaasSubscription:
    """Creates the Stripe customer when needed, then a Checkout or portal session."""

    def __init__(
        self,
        store: PlatformEntitlementStore,
        billing: ProductSubscriptionBilling,
        checkouts: SubscriptionCheckoutStore | None = None,
    ) -> None:
        self._store = store
        self._billing = billing
        self._checkouts = checkouts

    def view(self, tenant_id: str) -> dict:
        row = self._store.for_tenant(tenant_id)
        status = str(row["subscription_status"] or "none")
        return {
            "plan_tier": row["plan_tier"],
            "subscription_status": status,
            "stripe_customer": bool(row["stripe_customer_id"]),
            "can_checkout": can_start_checkout(status),
            "stripe_configured": True,
            "prices_configured": self._billing.configured_prices(),
        }

    def checkout(self, tenant_id: str, tier: str, email: str, name: str, success_url: str, cancel_url: str) -> str:
        if tier not in PAID_TIERS:
            raise SubscriptionRejected("Choose Starter, Growth, or Pro.", 400)
        if not self._billing.configured_prices().get(tier):
            raise PlanNotConfigured("This plan is not available for checkout yet.")
        current = self._store.for_tenant(tenant_id)
        if not can_start_checkout(str(current["subscription_status"] or "none")):
            raise SubscriptionRejected("This company already has a subscription. Open billing to change the plan.")
        customer_id = current["stripe_customer_id"]
        if not customer_id:
            created = self._billing.create_customer(tenant_id=tenant_id, email=email, name=name)
            try:
                customer_id = self._store.remember_customer(tenant_id, created)
            except CustomerAlreadyAssigned as exc:
                raise SubscriptionRejected(str(exc), 409) from exc
        if self._checkouts is None:
            return self._billing.checkout_url(
                tier=tier,
                tenant_id=tenant_id,
                customer_id=customer_id,
                success_url=success_url,
                cancel_url=cancel_url,
            )
        try:
            return SubscriptionCheckout(self._checkouts, self._billing).page_url(tenant_id, tier, customer_id, success_url, cancel_url)
        except SubscriptionAlreadyPaid as exc:
            raise SubscriptionRejected("This checkout was already paid. Wait for the plan to update, or open billing.") from exc

    def portal(self, tenant_id: str, return_url: str) -> str:
        current = self._store.for_tenant(tenant_id)
        customer_id = current["stripe_customer_id"]
        if not customer_id:
            raise SubscriptionRejected("Start a plan before opening billing.")
        return self._billing.portal_url(customer_id=customer_id, return_url=return_url)
