"""Usage caps. Zero disables a cap. A tenant override wins over the plan default."""

import os

from northcrest_core.entitlements import DEFAULT_TIER, PlanCatalog

DAILY_TOKEN_MESSAGE = "This company's pilot daily AI usage limit was reached. Try again tomorrow."
MONTHLY_TOKEN_MESSAGE = "This company's pilot monthly AI usage limit was reached. Try again next month."
MONTHLY_EMAIL_MESSAGE = "This company's pilot monthly email limit was reached."
MONTHLY_SMS_MESSAGE = "This company's pilot monthly SMS limit was reached."
MONTHLY_VOICE_MESSAGE = "You've reached this tier's voice minutes. Voice chat is paused until the next period."

_DEFAULTS = {
    "daily_token_limit": ("PILOT_DAILY_TOKEN_LIMIT", 100_000),
    "monthly_token_limit": ("PILOT_MONTHLY_TOKEN_LIMIT", 1_000_000),
    "monthly_email_limit": ("PILOT_MONTHLY_EMAIL_LIMIT", 100),
    "monthly_sms_limit": ("PILOT_MONTHLY_SMS_LIMIT", 50),
    "monthly_voice_minute_limit": ("PILOT_MONTHLY_VOICE_MINUTE_LIMIT", 0),
}


class PilotCapExceeded(Exception):
    """The company has used its allowance for this period."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)


class PilotLimits:
    def __init__(self, overrides: dict | None = None, plan_tier: str = DEFAULT_TIER) -> None:
        self._overrides = overrides or {}
        self._plan_tier = plan_tier or DEFAULT_TIER

    def daily_tokens(self) -> int:
        return self._resolved("daily_token_limit")

    def monthly_tokens(self) -> int:
        return self._resolved("monthly_token_limit")

    def monthly_email(self) -> int:
        return self._resolved("monthly_email_limit")

    def monthly_sms(self) -> int:
        return self._resolved("monthly_sms_limit")

    def monthly_voice(self) -> int:
        return self._resolved("monthly_voice_minute_limit")

    def snapshot(self) -> dict:
        return {
            "daily_token_limit": self.daily_tokens(),
            "monthly_token_limit": self.monthly_tokens(),
            "monthly_email_limit": self.monthly_email(),
            "monthly_sms_limit": self.monthly_sms(),
            "monthly_voice_minute_limit": self.monthly_voice(),
        }

    def _resolved(self, key: str) -> int:
        override = self._overrides.get(key)
        if override is not None:
            return max(0, int(override))
        return self._plan_default(key)

    def _plan_default(self, key: str) -> int:
        plan = PlanCatalog().plan(self._plan_tier)
        if plan.limits is not None:
            return int(plan.limits[key])
        name, default = _DEFAULTS[key]
        return _env_limit(name, default)


def _env_limit(name: str, default: int) -> int:
    raw = os.environ.get(name, str(default)).strip()
    try:
        return max(0, int(raw or default))
    except ValueError:
        return default
