"""A denial covers only its own clause. A fire or smoke reported after "but" still counts."""

import pytest
from northcrest_sales.receptionist.guards import EmergencyGate

GATE = EmergencyGate()


@pytest.mark.parametrize(
    "heard",
    [
        "There's no smoke, but my attic is on fire",
        "No smoke but the garage is on fire right now",
        "There is no fire in the house, however the wall is on fire",
        "no smoke yesterday but now there is smoke",
        "I didn't see smoke earlier, but now smoke is coming from the furnace",
    ],
)
def test_a_report_after_but_is_still_an_emergency(heard):
    assert GATE.triggered(heard) is True


@pytest.mark.parametrize(
    "heard",
    [
        "no fire, no smoke, just wanted a quote",
        "There's no smoke or fire, the furnace just won't start",
        "I don't smell smoke, the furnace just won't start",
        "no smoke, but I need a quote for a new unit",
        "it smoked last winter but today it's fine",
    ],
)
def test_real_denials_stay_ordinary(heard):
    assert GATE.triggered(heard) is False
