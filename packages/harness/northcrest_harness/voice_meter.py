"""Monthly voice minutes for one plan. Zero means the tier has no cap."""

from northcrest_core.pilot import MONTHLY_VOICE_MESSAGE, PilotLimits

_TIER_ALIASES = {
    "starter": "tier_1",
    "growth": "tier_2",
    "scale": "tier_3",
    "pro": "tier_3",
}


class VoiceMeter:
    def allow(self, tier: str, used_minutes: int) -> dict:
        cap = self.cap_for(tier)
        if cap and int(used_minutes) >= cap:
            return {"allowed": False, "cap": cap, "placeholder": False, "message": MONTHLY_VOICE_MESSAGE}
        return {"allowed": True, "cap": cap, "placeholder": False, "message": ""}

    def cap_for(self, tier: str) -> int:
        plan = _TIER_ALIASES.get(str(tier or "").strip(), str(tier or "").strip())
        return PilotLimits(plan_tier=plan).monthly_voice()
