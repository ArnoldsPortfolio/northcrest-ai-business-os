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
    "The outdoor condenser is smoking.",
    "Smoke is drifting through the ceiling.",
    "The smoke alarm is going and I smell burning.",
    "The carbon monoxide alarm is sounding.",
    "My outdoor air conditioner started smoking a minute ago.",
    "The heat pump began smoking a few minutes ago.",
)
SMOKE_NEGATIONS = (
    "There is no smoke.",
    "The furnace is not smoking.",
    "I am not seeing smoke.",
    "The smoke detector is chirping.",
    "We smoked the fish outside.",
    "I don't see any smoke coming from the heater.",
    "No smoke or fire, the furnace just won't start.",
    "The smoke detectors are going off for no reason.",
    "There was smoke last winter.",
    "We had smoke two years ago.",
    "The heater smoked last month.",
    "That is smoke from the neighbor's barbecue.",
    "The outdoor grill is smoking.",
    "Wildfire smoke is in the valley.",
    "The backyard smoker is going.",
    "The backyard smoker is smoking.",
    "Wildfire smoke outside is bothering my allergies.",
    "There was smoke from the ceiling last year after a fire.",
    "I need a quote for a sewer smoke test.",
    "That is cigarette smoke from next door.",
    "The fireplace gets smoky when the wind blows.",
    "Please clean the smoke damage from the vents.",
    "Do you sell smoke-free air purifiers?",
)
SMOKE_NEAR_MISSES = (
    "the fireplace is fine",
    "I like the smell of a campfire story",
    "The heater is loud.",
    "Can you check the furnace filter?",
)


@pytest.mark.parametrize("line", SMOKE_HITS)
def test_reported_smoke_is_an_emergency(line: str) -> None:
    if "carbon monoxide" not in line:
        assert smoke_emergency(line) is True
    assert EmergencyGate().triggered(line) is True
    session = CallSession(TENANT)
    decision = session.hear(line)
    assert decision.emergency is True
    assert decision.state is CallState.TRANSFER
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
    assert gate.triggered("the carbon monoxide alarm is sounding") is True


def test_unclear_present_smoke_is_treated_as_an_emergency() -> None:
    assert smoke_emergency("There is smoke somewhere.") is True
    assert EmergencyGate().triggered("There is smoke somewhere.") is True
