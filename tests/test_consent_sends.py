"""A send needs a consent_records grant for that channel. A flag is not a grant."""

from datetime import datetime, time, timezone

from northcrest_adapters.memory import MemoryConsent, MemoryWorld
from northcrest_core.consent import GrantBook
from northcrest_governance.documents import FileDocumentCatalog
from northcrest_governance.engine import PolicyEngine
from northcrest_governance.memory import MemoryGovernanceStore
from northcrest_governance.models import CandidateAction
from northcrest_governance.service import GovernanceService
from northcrest_harness.gates import _facts, delivery_channel
from northcrest_harness.registry import MockChannel

_PHONE = "7025550100"
_EMAIL = "casey@example.com"
_KINDS = (
    ("send_sms", "sms", _PHONE),
    ("send_nudge", "sms", _PHONE),
    ("send_email", "email", _EMAIL),
    ("outbound_call", "voice", _PHONE),
    ("queue_message", "sms", _PHONE),
    ("send_payment_link", "email", _EMAIL),
)


def _candidate(kind: str, **kwargs) -> CandidateAction:
    base = {
        "agent_key": "follow_up",
        "action_kind": kind,
        "role": "owner",
        "arguments": {},
        "schema": {},
        "session_tenant_id": "tenant-a",
        "text": "the visit is tomorrow",
    }
    base.update(kwargs)
    return CandidateAction(**base)


def _args(channel: str, address: str) -> dict:
    if channel == "email":
        return {"channel": channel, "email": address, "to": address}
    return {"channel": channel, "phone": address, "to": address}


def test_delivery_channel_blocks_when_the_flag_is_missing() -> None:
    assert delivery_channel({"phone": _PHONE, "email": _EMAIL}) == ("none", "")
    assert delivery_channel({"phone": _PHONE, "sms_consent": False, "email": _EMAIL}) == ("none", "")
    assert delivery_channel({"phone": _PHONE, "sms_consent": True}) == ("sms", "send_sms")


def test_facts_default_consent_to_false() -> None:
    facts = _facts({"phone": _PHONE})
    assert facts["sms_consent"] is False
    assert facts["email_consent"] is False
    assert facts["voice_consent"] is False


def test_each_send_kind_blocks_without_a_grant() -> None:
    engine = PolicyEngine()
    for kind, channel, address in _KINDS:
        verdict = engine.decide(_candidate(kind, arguments=_args(channel, address), facts={"sms_consent": True, "email_consent": True}))
        assert verdict.outcome == "deny", kind


def test_a_grant_allows_only_that_channel() -> None:
    book = GrantBook()
    book.record("sms", _PHONE)
    engine = PolicyEngine(book)
    sms = engine.decide(_candidate("send_sms", arguments=_args("sms", _PHONE), facts={"sms_consent": False}))
    email = engine.decide(_candidate("send_email", arguments=_args("email", _EMAIL), facts={"email_consent": True}))
    call = engine.decide(_candidate("outbound_call", arguments=_args("voice", _PHONE), facts={"voice_consent": True}))
    assert sms.outcome == "allow"
    assert email.outcome == "deny"
    assert call.outcome == "deny"


def test_owner_approval_and_override_do_not_grant_consent() -> None:
    book = GrantBook()
    book.record("sms", _PHONE)
    engine = PolicyEngine(book)
    approved = engine.decide(
        _candidate("send_email", arguments=_args("email", _EMAIL), facts={"owner_approves": True, "email_consent": True})
    )
    forced = engine.decide(_candidate("send_sms", arguments={**_args("sms", _PHONE), "override": True}))
    assert approved.outcome == "deny"
    assert forced.outcome == "deny"


def test_bulk_blocks_when_one_recipient_has_no_grant() -> None:
    book = GrantBook()
    book.record("sms", _PHONE)
    engine = PolicyEngine(book)
    denied = engine.decide(
        _candidate(
            "bulk_message",
            arguments={"recipients": [{"channel": "sms", "to": _PHONE}, {"channel": "email", "to": _EMAIL}]},
            facts={"owner_approves": True},
        )
    )
    assert denied.outcome == "deny"
    book.record("email", _EMAIL)
    held = engine.decide(
        _candidate(
            "bulk_message",
            arguments={"recipients": [{"channel": "sms", "to": _PHONE}, {"channel": "email", "to": _EMAIL}]},
        )
    )
    assert held.outcome == "require_approval"


def test_service_ignores_a_true_flag() -> None:
    service = GovernanceService(MemoryGovernanceStore(), FileDocumentCatalog())
    verdict = service.verify(_candidate("send_sms", arguments=_args("sms", _PHONE), facts={"sms_consent": True}))
    assert verdict.verdict == "block"
    assert verdict.policy_outcome == "deny"


def test_mock_channel_asks_the_consent_port() -> None:
    bare = MockChannel("sms")
    assert bare.send({"to": _PHONE, "body": "hi"})["sent"] is False
    assert bare.sent == []
    book = GrantBook()
    book.record("voice", _PHONE)
    call = MockChannel("voice", records=book)
    assert call.send({"to": _PHONE, "body": "hi"})["sent"] is True
    assert call.sent[0]["channel"] == "voice"
    mail = MockChannel("email", records=book)
    assert mail.send({"to": _EMAIL, "body": "hi"})["reason"] == "no_consent"
    assert mail.sent == []


def test_memory_consent_respects_the_channel() -> None:
    world = MemoryWorld(tenant_id="t", zips=set(), now=datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc))
    world.quiet_start = time(21, 0)
    world.quiet_end = time(8, 0)
    world.sms_consent[_PHONE] = True
    consent = MemoryConsent(world)
    assert consent.allows("sms", _PHONE)["allowed"] is True
    assert consent.allows("email", _PHONE)["reason"] == "no_consent"
    assert consent.allows("voice", _PHONE)["reason"] == "no_consent"
    world.email_consent[_EMAIL] = True
    assert consent.allows("email", _EMAIL)["allowed"] is True
