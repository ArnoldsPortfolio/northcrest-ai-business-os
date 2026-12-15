"""Voice chat stops gracefully at the placeholder tier cap."""

from northcrest_harness.voice_meter import PLACEHOLDER_TIER_MINUTES, VoiceMeter


def test_use_inside_the_tier_is_allowed() -> None:
    result = VoiceMeter().allow("growth", PLACEHOLDER_TIER_MINUTES["growth"] - 1)
    assert result["allowed"] is True
    assert result["placeholder"] is True
    assert result["message"] == ""


def test_the_cap_returns_a_graceful_message() -> None:
    result = VoiceMeter().allow("starter", PLACEHOLDER_TIER_MINUTES["starter"])
    assert result["allowed"] is False
    assert "paused" in result["message"].lower()
    assert result["cap"] == 100
