"""Built-in danger phrases, natural wording, and false alarms. No database."""

from northcrest_sales.immediate_danger import (
    ELECTRIC_SAFETY_LINE,
    GAS_SAFETY_LINE,
    GENERAL_SAFETY_LINE,
    ImmediateDanger,
    company_urgent,
)
from northcrest_sales.voice import is_urgent

DANGER = ImmediateDanger()
DEFAULT_WORDS = "gas leak,smell gas,smoke,fire,flood,flooding,burst pipe,carbon monoxide,no heat,sparking"


def test_each_danger_type_is_recognized() -> None:
    assert DANGER.kind("I smell gas") == "gas"
    assert DANGER.kind("there is a gas leak in the basement") == "gas"
    assert DANGER.kind("my carbon monoxide detector is going off") == "carbon_monoxide"
    assert DANGER.kind("the CO alarm is sounding") == "carbon_monoxide"
    assert DANGER.kind("the kitchen is on fire") == "fire"
    assert DANGER.kind("I see smoke in the hallway") == "smoke"
    assert DANGER.kind("the outlet is sparking") == "sparking"
    assert DANGER.kind("sparks coming from the outlet") == "sparking"
    assert DANGER.kind("there is water near the electrical panel") == "water_electric"
    assert DANGER.kind("water is dripping into the outlet") == "water_electric"


def test_natural_phrasing_still_counts() -> None:
    assert DANGER.found("it smells like gas")
    assert DANGER.found("I think I smell propane")
    assert DANGER.found("the carbon monoxide alarm keeps going off")
    assert DANGER.found("sparks coming from the outlet by the sink")
    assert DANGER.report("it smells like gas").line == GAS_SAFETY_LINE
    assert DANGER.report("sparks coming from the outlet").line == ELECTRIC_SAFETY_LINE
    assert DANGER.report("I see smoke").line == GENERAL_SAFETY_LINE


def test_obvious_false_alarms_are_not_danger() -> None:
    assert not DANGER.found("the fireplace is not drawing")
    assert not DANGER.found("I need a smoke detector battery")
    assert not DANGER.found("gas water heater quote")
    assert not DANGER.found("looking for a quote for a gas water heater")
    assert not DANGER.found("can you clean the fire pit")
    assert not is_urgent("the fireplace is not drawing", DEFAULT_WORDS)
    assert not is_urgent("I need a smoke detector battery", DEFAULT_WORDS)
    assert not is_urgent("gas water heater quote", DEFAULT_WORDS)
    assert not is_urgent("can you clean the fire pit", DEFAULT_WORDS)


def test_a_real_danger_still_wins_beside_a_false_alarm() -> None:
    assert DANGER.found("the fireplace is fine but I smell gas")
    assert DANGER.found("smoke detector battery and I see smoke in the hall")


def test_company_words_cannot_remove_built_in_danger() -> None:
    assert is_urgent("I smell gas", "")
    assert is_urgent("I smell gas", "no heat, flood")
    assert is_urgent("sparks coming from the outlet", "flood")


def test_urgent_jobs_that_are_not_life_threatening_stay_company_words() -> None:
    assert not DANGER.found("we have no heat")
    assert not DANGER.found("a pipe burst in the laundry")
    assert not DANGER.found("the basement is flooding")
    assert is_urgent("we have no heat", DEFAULT_WORDS)
    assert is_urgent("the basement is flooding", DEFAULT_WORDS)
    assert company_urgent("burst pipe in the kitchen", DEFAULT_WORDS)
    assert not is_urgent("we have no heat", "flood")
