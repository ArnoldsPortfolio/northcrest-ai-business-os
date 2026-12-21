"""Voice minutes round up, and a capped line hangs up without opening a call."""

from northcrest_core.pilot import MONTHLY_VOICE_MESSAGE, PilotCapExceeded, PilotLimits
from northcrest_core.voice_minutes import VoiceMinutes
from northcrest_sales.voice import VoiceService


class _Calls:
    def __init__(self, outcome: str = "started", duration: int | None = None) -> None:
        self.outcome = outcome
        self.duration = duration
        self.opened = False

    def settings(self) -> dict:
        return {"enabled": True, "greeting": "", "after_hours_message": "", "open_days": "1,2,3,4,5,6,7", "open_start": None, "open_end": None}

    def tenant(self) -> dict:
        return {"name": "Summit Peak", "timezone": "America/Los_Angeles"}

    def open_call(self, sid: str, caller: str, to: str, after_hours: bool) -> dict:
        self.opened = True
        return {}

    def advance_duration(self, sid: str, seconds: int, *, abandon_if_started: bool) -> tuple[int, int]:
        previous = int(self.duration or 0)
        current = max(previous, max(0, int(seconds or 0)))
        self.duration = current
        if abandon_if_started and self.outcome == "started":
            self.outcome = "abandoned"
        return previous, current


class _Minutes:
    def __init__(self) -> None:
        self.added: list[int] = []
        self.block = False

    def require_voice(self) -> None:
        if self.block:
            raise PilotCapExceeded(MONTHLY_VOICE_MESSAGE)

    def record_voice_minutes(self, minutes: int) -> None:
        self.added.append(minutes)


def test_partial_minutes_round_up_and_zero_does_not_bill() -> None:
    billing = VoiceMinutes()
    assert billing.billed(0) == 0
    assert billing.billed(-4) == 0
    assert billing.billed(1) == 1
    assert billing.billed(60) == 1
    assert billing.billed(61) == 2


def test_paid_tiers_match_the_approved_caps() -> None:
    starter, growth, pro = (PilotLimits(plan_tier=tier) for tier in ("tier_1", "tier_2", "tier_3"))
    assert (starter.monthly_sms(), starter.monthly_email(), starter.monthly_tokens(), starter.daily_tokens(), starter.monthly_voice()) == (
        200,
        500,
        3_000_000,
        250_000,
        100,
    )
    assert (growth.monthly_sms(), growth.monthly_email(), growth.monthly_tokens(), growth.daily_tokens(), growth.monthly_voice()) == (
        500,
        2_000,
        8_000_000,
        500_000,
        400,
    )
    assert (pro.monthly_sms(), pro.monthly_email(), pro.monthly_tokens(), pro.daily_tokens(), pro.monthly_voice()) == (
        1_500,
        5_000,
        20_000_000,
        1_000_000,
        1_000,
    )


def test_a_capped_call_hangs_up_without_opening_a_log() -> None:
    calls = _Calls()
    minutes = _Minutes()
    minutes.block = True
    reply = VoiceService(calls, None, minutes=minutes).answer("CA1", "+13035550123", "+13035550177")
    assert "voice minutes" in reply
    assert "<Hangup/>" in reply
    assert "<Gather" not in reply
    assert calls.opened is False


def test_duration_is_billed_once_when_the_status_callback_repeats() -> None:
    calls = _Calls()
    minutes = _Minutes()
    service = VoiceService(calls, None, minutes=minutes)
    service.ended("CA1", 61)
    service.ended("CA1", 61)
    service.ended("CA1", 30)
    assert minutes.added == [2]
    assert calls.outcome == "abandoned"
    service.ended("CA1", 121)
    assert minutes.added == [2, 1]
