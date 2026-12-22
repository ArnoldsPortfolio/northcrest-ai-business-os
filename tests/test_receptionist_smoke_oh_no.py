"""An exclamation is not a smoke denial."""

from northcrest_sales.receptionist.guards import smoke_emergency


def test_oh_no_smoke_is_an_emergency_and_a_real_denial_is_not() -> None:
    assert smoke_emergency("Oh no, now there's smoke coming from the water heater.") is True
    assert smoke_emergency("There's no smoke coming from the water heater.") is False
