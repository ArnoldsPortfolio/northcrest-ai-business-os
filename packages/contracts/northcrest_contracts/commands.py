"""One command object per operation. Callers do not pass a tenant id."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CreateLead:
    name: str
    phone: str
    email: str
    external_id: str
    source: str
    campaign: str
    problem: str
    postal_code: str


@dataclass(frozen=True)
class ScoreLead:
    timeline: str
    budget_cents: int
    decision_maker: bool
    has_phone: bool
    has_name: bool
    referral: bool
    urgency: str
    tier_a_min: int
    tier_b_min: int


@dataclass(frozen=True)
class SkuQty:
    sku: str
    qty: int


@dataclass(frozen=True)
class PriceQuote:
    lines: tuple[SkuQty, ...]
    margin_floor_bps: int
    approval_threshold_cents: int


@dataclass(frozen=True)
class HoldSlot:
    technician_id: str
    starts_at: str
    ends_at: str
    contact_id: str


@dataclass(frozen=True)
class SendMessage:
    channel: str
    to: str
    body: str


@dataclass(frozen=True)
class DraftRequest:
    template: str
    purpose: str
