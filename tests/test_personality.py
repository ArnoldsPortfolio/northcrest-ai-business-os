"""Personality presets stay inside the scales and never claim to override a rule."""

import pytest
from northcrest_assistant.errors import AssistantRejected
from northcrest_assistant.personality import PersonalityService, apply_choice, product_default, prompt_note


class _EmptyStore:
    def read(self, agent_key: str) -> dict | None:
        return None

    def save(self, agent_key: str, profile: dict) -> dict:
        return profile


def test_warmer_raises_energy_and_formal_moves_formality() -> None:
    base = product_default("personal-assistant")
    warmer = apply_choice(base, "warmer", None)
    assert warmer["energy"] == base["energy"] + 1
    assert warmer["formality"] == base["formality"]
    formal = apply_choice(base, "more_formal", None)
    casual = apply_choice(base, "more_casual", None)
    assert formal["formality"] == base["formality"] + 1
    assert casual["formality"] == base["formality"] - 1


def test_warmer_stops_at_five() -> None:
    profile = product_default("personal-assistant")
    profile["energy"] = 5
    assert apply_choice(profile, "warmer", None)["energy"] == 5


def test_the_phone_receptionist_is_not_a_desk_personality() -> None:
    assert PersonalityService(_EmptyStore()).effective("cs-voice-receptionist") is None
    with pytest.raises(KeyError):
        product_default("cs-voice-receptionist")


def test_descriptor_is_the_role_summary() -> None:
    profile = product_default("sales-lead-follow-up")
    updated = apply_choice(profile, None, "  steady follow-up  ")
    assert updated["role_summary"] == "steady follow-up"
    assert updated["formality"] == profile["formality"]


def test_preset_and_descriptor_together_are_rejected() -> None:
    profile = product_default("personal-assistant")
    try:
        apply_choice(profile, "warmer", "chief of staff")
    except AssistantRejected as exc:
        assert "preset" in str(exc)
    else:
        raise AssertionError("expected a rejection")


def test_prompt_quotes_the_summary_and_keeps_the_consent_rule() -> None:
    note = prompt_note(product_default("personal-assistant"))
    assert "sharp chief of staff" in note
    assert "never overrides" in note
    assert "grant" in note
    assert prompt_note(None) == ""
