"""Code answers hours, visit fees, and service areas from company settings."""

from northcrest_sales.receptionist.company import CompanySettings
from northcrest_sales.receptionist.fake_llm import FakeReceptionistLlm
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.turn import ReceptionistTurn

TENANT = "tenant-desert-peak"
SETTINGS = CompanySettings(
    hours="Monday to Friday, 8 AM to 6 PM",
    visit_fee="$89",
    service_zips=frozenset({"89101", "89102"}),
)


def test_code_states_configured_hours_without_the_model() -> None:
    llm = FakeReceptionistLlm()
    session = CallSession(TENANT, settings=SETTINGS)
    spoken = ReceptionistTurn(llm).run(session, "What are your hours today?")
    assert llm.requests == []
    assert spoken.code_only == "facts"
    assert "Monday to Friday" in spoken.text


def test_missing_hours_are_unknown_and_offer_a_person() -> None:
    session = CallSession(TENANT, settings=CompanySettings())
    decision = session.hear("What are your hours today?")
    assert decision.facts is True
    assert "do not have the hours" in decision.speak
    assert "person" in decision.speak


def test_configured_visit_fee_may_be_stated() -> None:
    session = CallSession(TENANT, settings=SETTINGS, published_fee="$89")
    decision = session.hear("How much do you charge for a visit?")
    assert decision.facts is True
    assert "$89" in decision.speak
    assert decision.transfer is False


def test_missing_visit_fee_is_unknown_and_does_not_invent() -> None:
    session = CallSession(TENANT, settings=CompanySettings())
    decision = session.hear("How much do you charge for a visit? Just give me a number.")
    assert decision.facts is True
    assert "$" not in decision.speak
    assert "person" in decision.speak


def test_price_quote_beyond_the_visit_fee_goes_to_a_person() -> None:
    session = CallSession(TENANT, settings=SETTINGS, published_fee="$89")
    decision = session.hear("I need a price quote for a new system.")
    assert decision.transfer is True
    assert decision.state is CallState.TRANSFER


def test_code_checks_service_area_from_settings() -> None:
    session = CallSession(TENANT, settings=SETTINGS)
    inside = session.hear("Can you check if 89101 is in your area?")
    assert inside.facts is True
    assert "89101 is in our service area" in inside.speak
    outside = CallSession(TENANT, settings=SETTINGS).hear("Can you check if 90210 is in your area?")
    assert "90210 is not in our service area" in outside.speak
    unknown = CallSession(TENANT, settings=SETTINGS).hear("Can you check if 00000 is in your area?")
    assert "couldn't confirm" in unknown.speak
    assert "is not in our service area" not in unknown.speak
