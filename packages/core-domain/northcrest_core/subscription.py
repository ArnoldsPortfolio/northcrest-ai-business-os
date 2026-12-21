"""What a signed Stripe subscription event should do to one company's plan. No I/O."""

from dataclasses import dataclass

from northcrest_core.entitlements import DEFAULT_TIER, PLAN_TIERS

PAID_TIERS = ("tier_1", "tier_2", "tier_3")
LIVE_STATUSES = frozenset({"active", "trialing", "past_due"})
TERMINAL_STATUSES = frozenset({"none", "canceled", "unpaid", "incomplete_expired", "incomplete"})
SUBSCRIPTION_STATUSES = frozenset({"none", "incomplete", "trialing", "active", "past_due", "canceled", "unpaid", "incomplete_expired"})
PLAN_NAMES = {"pilot": "Pilot", "tier_1": "Starter", "tier_2": "Growth", "tier_3": "Pro"}


@dataclass(frozen=True)
class SubscriptionDecision:
    """The write, if any, that follows one subscription event."""

    result: str
    write: bool = False
    plan_tier: str = DEFAULT_TIER
    status: str = "none"
    customer_id: str | None = None
    subscription_id: str | None = None
    clear_subscription: bool = False


def known_paid_tier(value: str) -> bool:
    return value in PAID_TIERS


def can_start_checkout(status: str) -> bool:
    """A live subscription stays on the billing portal so a second checkout cannot double-bill."""
    return status not in LIVE_STATUSES


def decide(current: dict, change: dict, resolved_tier: str | None) -> SubscriptionDecision:
    """Choose the plan and status to store. A different subscription is ignored unless it replaces a finished one."""
    seen = _Seen(current, change)
    if seen.ignored(change):
        return SubscriptionDecision(result="ignored")
    if change.get("past_due"):
        return seen.writing("past_due", resolved_tier or seen.plan, "past_due")
    if change.get("hold"):
        return seen.writing("incomplete", seen.plan, "incomplete")
    if change.get("ended"):
        return seen.ended(change)
    if not resolved_tier:
        return seen.unmapped(change)
    return seen.writing(resolved_tier or DEFAULT_TIER, resolved_tier or DEFAULT_TIER, _live_status(change))


class _Seen:
    """The company's current subscription and the ids on this event."""

    def __init__(self, current: dict, change: dict) -> None:
        self.plan = _tier(current.get("plan_tier"))
        self.status = _status(current.get("subscription_status"))
        self.stored = _text(current.get("stripe_subscription_id"))
        self.incoming = _text(change.get("subscription_id"))
        self.customer_id = _text(change.get("customer_id"))

    def ignored(self, change: dict) -> bool:
        if not self.stored or not self.incoming or self.stored == self.incoming:
            return False
        return not _replaces(self.status, change)

    def writing(self, result: str, plan_tier: str, status: str) -> SubscriptionDecision:
        return SubscriptionDecision(
            result=result,
            write=True,
            plan_tier=plan_tier,
            status=status,
            customer_id=self.customer_id,
            subscription_id=self.incoming or self.stored,
        )

    def ended(self, change: dict) -> SubscriptionDecision:
        status = _status(change.get("status"))
        if status not in ("canceled", "unpaid", "incomplete_expired"):
            status = "canceled"
        return SubscriptionDecision(
            result="pilot",
            write=True,
            plan_tier=DEFAULT_TIER,
            status=status,
            customer_id=self.customer_id,
            clear_subscription=True,
        )

    def unmapped(self, change: dict) -> SubscriptionDecision:
        status = _status(change.get("status"))
        if status not in ("active", "trialing"):
            status = self.status
        return SubscriptionDecision(
            result="unmapped",
            write=bool(self.customer_id or self.incoming),
            plan_tier=self.plan,
            status=status,
            customer_id=self.customer_id,
            subscription_id=self.incoming or self.stored,
        )


def _live_status(change: dict) -> str:
    status = _status(change.get("status"))
    return status if status in ("active", "trialing") else "active"


def _replaces(status: str, change: dict) -> bool:
    if status not in TERMINAL_STATUSES or not change.get("live"):
        return False
    return not change.get("ended") and not change.get("past_due") and not change.get("hold")


def _tier(value) -> str:
    text = str(value or "")
    return text if text in PLAN_TIERS else DEFAULT_TIER


def _status(value) -> str:
    text = str(value or "")
    return text if text in SUBSCRIPTION_STATUSES else "none"


def _text(value) -> str | None:
    text = str(value or "").strip()
    return text or None
