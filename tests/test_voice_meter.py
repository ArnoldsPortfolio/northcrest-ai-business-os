"""Voice chat stops at the approved tier cap."""

from northcrest_core.pilot import MONTHLY_VOICE_MESSAGE
from northcrest_harness.voice_meter import VoiceMeter


def test_use_inside_the_tier_is_allowed() -> None:
    result = VoiceMeter().allow("growth", 399)
    assert result["allowed"] is True
    assert result["placeholder"] is False
    assert result["cap"] == 400
    assert result["message"] == ""


def test_the_cap_returns_a_graceful_message() -> None:
    result = VoiceMeter().allow("starter", 100)
    assert result["allowed"] is False
    assert result["message"] == MONTHLY_VOICE_MESSAGE
    assert result["cap"] == 100


def test_pro_uses_the_approved_thousand_minutes() -> None:
    meter = VoiceMeter()
    assert meter.allow("tier_3", 999)["allowed"] is True
    blocked = meter.allow("pro", 1000)
    assert blocked["allowed"] is False
    assert blocked["cap"] == 1000
    assert meter.cap_for("scale") == 1000


def test_an_uncapped_pilot_stays_open(monkeypatch) -> None:
    monkeypatch.setenv("PILOT_MONTHLY_VOICE_MINUTE_LIMIT", "0")
    result = VoiceMeter().allow("pilot", 50_000)
    assert result["allowed"] is True
    assert result["cap"] == 0
