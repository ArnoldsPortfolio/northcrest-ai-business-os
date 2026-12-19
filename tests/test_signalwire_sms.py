import pytest
from northcrest_adapters.signalwire_sms import SignalWireSms, space_host
from northcrest_core.sms import SmsSendError


def test_space_names_are_normalised_and_locked_to_signalwire():
    assert space_host("acme") == "acme.signalwire.com"
    assert space_host("Acme.SignalWire.com") == "acme.signalwire.com"
    assert space_host("https://acme.signalwire.com/") == "acme.signalwire.com"
    with pytest.raises(SmsSendError):
        space_host("evil.example.com/x")
    with pytest.raises(SmsSendError):
        space_host("a b")


def test_not_connected_until_all_three_account_values_are_set(monkeypatch):
    for name in ("SIGNALWIRE_PROJECT_ID", "SIGNALWIRE_API_TOKEN", "SIGNALWIRE_SPACE"):
        monkeypatch.delenv(name, raising=False)
    assert SignalWireSms.from_env() is None
    monkeypatch.setenv("SIGNALWIRE_PROJECT_ID", "proj")
    monkeypatch.setenv("SIGNALWIRE_API_TOKEN", "tok")
    assert SignalWireSms.from_env() is None
    monkeypatch.setenv("SIGNALWIRE_SPACE", "acme")
    assert SignalWireSms.from_env() is not None


def test_sending_needs_a_number():
    with pytest.raises(SmsSendError):
        SignalWireSms("proj", "tok", "acme").send("15555550100", "hi", "")
