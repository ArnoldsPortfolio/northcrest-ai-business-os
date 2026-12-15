"""Owner voice use is unlimited inside the paid tier, up to a placeholder cap."""

# PLACEHOLDER minutes. Not a price and not a signed plan.
PLACEHOLDER_TIER_MINUTES = {
    "starter": 100,
    "growth": 400,
    "scale": 1000,
}

_CAP_MESSAGE = "You've reached this tier's voice minutes. Voice chat is paused until the next period."


class VoiceMeter:
    def allow(self, tier: str, used_minutes: int) -> dict:
        cap = PLACEHOLDER_TIER_MINUTES.get(tier, PLACEHOLDER_TIER_MINUTES["starter"])
        if used_minutes >= cap:
            return {"allowed": False, "cap": cap, "placeholder": True, "message": _CAP_MESSAGE}
        return {"allowed": True, "cap": cap, "placeholder": True, "message": ""}
