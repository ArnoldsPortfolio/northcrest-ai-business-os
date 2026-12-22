"""Smoke emergency detection. Negations and near-misses stay ordinary turns."""

from __future__ import annotations

import pytest
from northcrest_sales.receptionist.guards import EmergencyGate, smoke_emergency
from northcrest_sales.receptionist.session import SAFETY_LINE, CallSession
from northcrest_sales.receptionist.state_machine import CallState

TENANT = "tenant-desert-peak"

SMOKE_HITS = (
    "smoke coming from the furnace",
    "There is smoke coming out of the heater.",
    "I see smoke in the kitchen.",
    "The outlet is smoking.",
    "Smoky air is coming from the attic.",
)
SMOKE_NEGATIONS = (
    "There is no smoke.",
    "The furnace is not smoking.",
    "I am not seeing smoke.",
    "The smoke detector is chirping.",
    "We smoked the fish outside.",
)
SMOKE_NEAR_MISSES = (
    "the fireplace is fine",
    "I like the smell of a campfire story",
    "The heater is loud.",
    "Can you check the furnace filter?",
)


@pytest.mark.parametrize("line", SMOKE_HITS)
def test_reported_smoke_is_an_emergency(line: str) -> None:
    assert smoke_emergency(line) is True
    assert EmergencyGate().triggered(line) is True
    session = CallSession(TENANT)
    decision = session.hear(line)
    assert decision.emergency is True
    assert decision.state is CallState.EMERGENCY
    assert decision.speak == SAFETY_LINE


@pytest.mark.parametrize("line", SMOKE_NEGATIONS + SMOKE_NEAR_MISSES)
def test_negated_or_near_miss_smoke_is_not_an_emergency(line: str) -> None:
    assert smoke_emergency(line) is False
    assert EmergencyGate().triggered(line) is False
    session = CallSession(TENANT)
    decision = session.hear(line)
    assert decision.emergency is False
    assert decision.state is not CallState.EMERGENCY


def test_existing_gas_and_spark_emergencies_still_trigger() -> None:
    gate = EmergencyGate()
    assert gate.triggered("I smell gas in the kitchen") is True
    assert gate.triggered("the outlet is sparking") is True
