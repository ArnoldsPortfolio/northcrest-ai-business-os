"""Plan catalog and resolved feature flags. Overrides win over the company's tier."""

from __future__ import annotations

import os
from dataclasses import dataclass

PLAN_TIERS = ("pilot", "tier_1", "tier_2", "tier_3")
DEFAULT_TIER = "pilot"
FEATURE_OFF = "This feature is not included in your plan."

FEATURE_KEYS = (
    "assistant",
    "command_center",
    "email",
    "calendar",
    "sales",
    "customers",
    "feedback",
    "finance",
    "marketing",
    "agents",
    "teammates",
    "prototype_features",
)

_CORE_ON = (
    "assistant",
    "command_center",
    "email",
    "calendar",
    "sales",
    "customers",
    "feedback",
)

# Zero means no cap. Paid tiers set hard caps. Pilot limits come from PILOT_* env vars.
_TIER_LIMITS = {
    "tier_1": {
        "daily_token_limit": 250_000,
        "monthly_token_limit": 3_000_000,
        "monthly_email_limit": 500,
        "monthly_sms_limit": 200,
        "monthly_voice_minute_limit": 100,
    },
    "tier_2": {
        "daily_token_limit": 500_000,
        "monthly_token_limit": 8_000_000,
        "monthly_email_limit": 2_000,
        "monthly_sms_limit": 500,
        "monthly_voice_minute_limit": 400,
    },
    "tier_3": {
        "daily_token_limit": 1_000_000,
        "monthly_token_limit": 20_000_000,
        "monthly_email_limit": 5_000,
        "monthly_sms_limit": 1_500,
        "monthly_voice_minute_limit": 1_000,
    },
}


@dataclass(frozen=True)
class Plan:
    key: str
    features: dict[str, bool]
    limits: dict[str, int] | None


class PlanCatalog:
    """The four product tiers. Edit defaults here."""

    def plan(self, tier: str) -> Plan:
        key = tier if tier in PLAN_TIERS else DEFAULT_TIER
        return Plan(key, self._features(key), _TIER_LIMITS.get(key))

    def known(self, tier: str) -> bool:
        return tier in PLAN_TIERS

    def _features(self, tier: str) -> dict[str, bool]:
        flags = {key: False for key in FEATURE_KEYS}
        for key in _CORE_ON:
            flags[key] = True
        flags["finance"] = _pilot_finance() if tier == "pilot" else True
        if tier in ("tier_2", "tier_3"):
            flags["marketing"] = True
            flags["teammates"] = True
        if tier == "tier_3":
            flags["agents"] = True
        return flags


class Entitlements:
    """Resolved flags and caps for one company."""

    def __init__(self, plan_tier: str = DEFAULT_TIER, feature_overrides: dict | None = None, quota_overrides: dict | None = None) -> None:
        self.plan_tier = plan_tier if plan_tier in PLAN_TIERS else DEFAULT_TIER
        self.feature_overrides = _clean_flags(feature_overrides)
        self.quota_overrides = quota_overrides or {}
        self._plan = PlanCatalog().plan(self.plan_tier)

    def allows(self, feature: str) -> bool:
        if feature in self.feature_overrides:
            return self.feature_overrides[feature]
        return bool(self._plan.features.get(feature))

    def features(self) -> dict[str, bool]:
        return {key: self.allows(key) for key in FEATURE_KEYS}

    def snapshot(self) -> dict:
        from northcrest_core.pilot import PilotLimits

        return {
            "plan_tier": self.plan_tier,
            "features": self.features(),
            "feature_overrides": dict(self.feature_overrides),
            "limits": PilotLimits(self.quota_overrides, self.plan_tier).snapshot(),
        }


def feature_for_path(path: str) -> str | None:
    """The feature a staff route needs, or None when the path is not gated."""
    for prefix, feature in _PATH_FEATURES:
        if path == prefix or path.startswith(prefix + "/"):
            return feature
    return None


def page_feature(pathname: str) -> str | None:
    for prefix, feature in _PAGE_FEATURES:
        if pathname == prefix or (prefix != "/" and pathname.startswith(prefix + "/")):
            return feature
    return None


def _clean_flags(raw: dict | None) -> dict[str, bool]:
    if not raw:
        return {}
    cleaned: dict[str, bool] = {}
    for key, value in raw.items():
        if key in FEATURE_KEYS and isinstance(value, bool):
            cleaned[key] = value
    return cleaned


def _pilot_finance() -> bool:
    raw = os.environ.get("PILOT_FINANCE", "1").strip().lower()
    return raw not in ("0", "false", "off", "no")


# Longer prefixes first so /v1/sales/customers is customers, not sales.
_PATH_FEATURES = (
    ("/v1/sales/customers", "customers"),
    ("/v1/assistant/agents", "agents"),
    ("/v1/assistant", "assistant"),
    ("/v1/home", "assistant"),
    ("/v1/dashboard", "command_center"),
    ("/v1/mail", "email"),
    ("/v1/dispatch", "calendar"),
    ("/v1/appointments", "calendar"),
    ("/v1/sales", "sales"),
    ("/v1/leads", "sales"),
    ("/v1/imports", "customers"),
    ("/v1/feedback", "feedback"),
    ("/v1/billing", "finance"),
    ("/v1/invoices", "finance"),
    ("/v1/bank-feed", "finance"),
    ("/v1/spend", "finance"),
    ("/v1/marketing", "marketing"),
    ("/v1/forms", "marketing"),
    ("/v1/ads", "marketing"),
    ("/v1/studio", "agents"),
    ("/v1/workflows", "agents"),
    ("/v1/governance", "agents"),
    ("/v1/harness", "agents"),
    ("/v1/team", "teammates"),
)

_PAGE_FEATURES = (
    ("/", "assistant"),
    ("/assistant", "assistant"),
    ("/dashboard", "command_center"),
    ("/agents", "agents"),
    ("/approvals", "agents"),
    ("/teammates", "teammates"),
    ("/mail", "email"),
    ("/inbox", "email"),
    ("/sales", "sales"),
    ("/customers", "customers"),
    ("/import", "customers"),
    ("/marketing", "marketing"),
    ("/dispatch", "calendar"),
    ("/invoices", "finance"),
    ("/vendors", "finance"),
    ("/feedback", "feedback"),
    ("/insights", "prototype_features"),
)
