"""Phone push notifications. Apple is simulated; nothing is sent to a real phone."""

import base64
import hashlib
import hmac
import json
import os
from urllib.parse import urlencode

import httpx
import psycopg
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_adapters.apns import ApnsConfig, ApnsPush, MockPush, make_jwt  # noqa: E402
from northcrest_api import device_routes  # noqa: E402
from northcrest_api.main import app  # noqa: E402
from northcrest_core.push import PushError  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER, DISPATCHER, TECH = "jordan.hale@summitpeak.example", "casey.nguyen@summitpeak.example", "riley.brooks@summitpeak.example"
TOKENS = {"owner": "a" * 64, "dispatcher": "b" * 64, "tech": "c" * 64}
BASE, AUTH = "https://desk.example.test", "test-signalwire-key"


def _login(email: str) -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"}).status_code == 200
    return client


def _key() -> tuple[ec.EllipticCurvePrivateKey, str]:
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    return key, pem


def _config(pem: str, sandbox: bool = False) -> ApnsConfig:
    return ApnsConfig("KEY1234567", "TEAM123456", pem, "com.example.desk", sandbox)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", AUTH)
    monkeypatch.delenv("SIGNALWIRE_PROJECT_ID", raising=False)
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM device_tokens")
        conn.execute("UPDATE texting_settings SET from_number = ''")
        conn.execute("DELETE FROM sms_messages")
        conn.execute("DELETE FROM intake_events")
        conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name LIKE 'Push test%')")
        conn.execute("DELETE FROM consent_records WHERE phone LIKE '+1303555018%'")
        conn.execute("DELETE FROM contacts WHERE full_name LIKE 'Push test%'")
        conn.execute("DELETE FROM lead_sources WHERE label LIKE 'Push test%'")


@pytest.fixture()
def phone(monkeypatch) -> MockPush:
    mock = MockPush()
    monkeypatch.setattr(device_routes, "push_provider", lambda: mock)
    return mock


# Apple's side -------------------------------------------------------------------------------------


def test_the_sign_in_token_is_a_valid_es256_jwt() -> None:
    key, pem = _key()
    token = make_jwt(_config(pem), now=1_700_000_000)
    head, claims, sig = token.split(".")
    pad = lambda text: text + "=" * (-len(text) % 4)  # noqa: E731
    assert json.loads(base64.urlsafe_b64decode(pad(head))) == {"alg": "ES256", "kid": "KEY1234567"}
    assert json.loads(base64.urlsafe_b64decode(pad(claims))) == {"iss": "TEAM123456", "iat": 1_700_000_000}
    raw = base64.urlsafe_b64decode(pad(sig))
    assert len(raw) == 64
    der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
    key.public_key().verify(der, f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))


def test_config_comes_from_the_environment_and_accepts_escaped_newlines(monkeypatch) -> None:
    assert ApnsConfig.from_env() is None
    _, pem = _key()
    monkeypatch.setenv("APNS_KEY_ID", "K")
    monkeypatch.setenv("APNS_TEAM_ID", "T")
    monkeypatch.setenv("APNS_BUNDLE_ID", "com.example.desk")
    monkeypatch.setenv("APNS_KEY_P8", pem.replace("\n", "\\n"))
    monkeypatch.setenv("APNS_ENV", "sandbox")
    config = ApnsConfig.from_env()
    assert config and config.sandbox and "\n" in config.key_pem
    make_jwt(config)


def _push(status: int, body: dict | None = None, sandbox: bool = False) -> tuple[ApnsPush, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=body or {})

    _, pem = _key()
    return ApnsPush(_config(pem, sandbox), httpx.Client(transport=httpx.MockTransport(handler))), seen


def test_a_push_is_sent_to_apple_with_the_right_headers() -> None:
    push, seen = _push(200)
    assert push.send("ab" * 32, "New lead", "From web", {"href": "/sales"}) == "sent"
    assert push.send("ab" * 32, "New lead", "From web") == "sent"
    request = seen[0]
    assert str(request.url) == f"https://api.push.apple.com/3/device/{'ab' * 32}"
    assert request.headers["apns-topic"] == "com.example.desk" and request.headers["authorization"].startswith("bearer ")
    assert seen[0].headers["authorization"] == seen[1].headers["authorization"]
    body = json.loads(request.content)
    assert body["aps"]["alert"] == {"title": "New lead", "body": "From web"} and body["href"] == "/sales"
    sandboxed, seen2 = _push(200, sandbox=True)
    sandboxed.send("ab" * 32, "t", "b")
    assert seen2[0].url.host == "api.sandbox.push.apple.com"


def test_dead_tokens_are_reported_and_other_failures_raise() -> None:
    assert _push(410, {"reason": "Unregistered"})[0].send("t", "a", "b") == "dead"
    assert _push(400, {"reason": "BadDeviceToken"})[0].send("t", "a", "b") == "dead"
    with pytest.raises(PushError) as caught:
        _push(403, {"reason": "InvalidProviderToken"})[0].send("t", "a", "b")
    assert "InvalidProviderToken" in str(caught.value) and "BEGIN" not in str(caught.value)


# our side -----------------------------------------------------------------------------------------


def test_register_remove_and_a_phone_that_changes_hands(phone: MockPush) -> None:
    owner, dispatcher = _login(OWNER), _login(DISPATCHER)
    assert owner.get("/v1/devices/status").json() == {
        "provider": "mock",
        "live": False,
        "devices": 0,
        "note": "No push provider is connected yet, so notifications are only recorded.",
    }
    assert owner.post("/v1/devices", json={"token": "not-a-token"}).status_code == 400
    assert owner.post("/v1/devices", json={"token": TOKENS["owner"], "platform": "android"}).status_code == 400
    assert owner.post("/v1/devices", json={"token": TOKENS["owner"]}).json()["devices"] == 1
    assert owner.post("/v1/devices", json={"token": TOKENS["owner"]}).json()["devices"] == 1
    assert dispatcher.post("/v1/devices", json={"token": TOKENS["owner"]}).json()["devices"] == 1
    assert owner.get("/v1/devices/status").json()["devices"] == 0
    assert dispatcher.post("/v1/devices/remove", json={"token": TOKENS["owner"]}).json()["devices"] == 0


def test_the_test_button_sends_to_my_phones_only(phone: MockPush) -> None:
    owner = _login(OWNER)
    _login(DISPATCHER).post("/v1/devices", json={"token": TOKENS["dispatcher"]})
    owner.post("/v1/devices", json={"token": TOKENS["owner"]})
    result = owner.post("/v1/devices/test").json()
    assert result["sent"] == 1 and [item["token"] for item in phone.sent] == [TOKENS["owner"]]


def _lead_source(owner: TestClient) -> str:
    return owner.post("/v1/intake/sources", json={"kind": "webhook", "label": "Push test form"}).json()["key"]


def _new_lead(key: str, **extra):
    body = {"name": "Push test Pat", "phone": "(303) 555-0181", "email": "pat.push@example.test", "problem": "No heat", **extra}
    return TestClient(app).post("/v1/webhooks/leads", headers={"X-Intake-Key": key}, json=body)


def test_a_new_lead_pings_owner_and_dispatcher_phones_without_private_details(phone: MockPush) -> None:
    owner = _login(OWNER)
    for who, email in (("owner", OWNER), ("dispatcher", DISPATCHER), ("tech", TECH)):
        _login(email).post("/v1/devices", json={"token": TOKENS[who]})
    key = _lead_source(owner)
    assert _new_lead(key).status_code == 200
    assert sorted(item["token"] for item in phone.sent) == sorted([TOKENS["owner"], TOKENS["dispatcher"]])
    shown = json.dumps(phone.sent[0])
    assert phone.sent[0]["title"] == "New lead" and phone.sent[0]["data"] == {"href": "/sales"}
    assert "Pat" not in shown and "555" not in shown and "pat.push" not in shown
    phone.sent.clear()
    assert _new_lead(key).json()["outcome"] == "duplicate" and phone.sent == []
    assert _new_lead(key, name="Push test Nobody", phone="", email="").status_code == 422 and phone.sent == []


def test_a_push_problem_never_loses_the_lead(monkeypatch) -> None:
    class Broken:
        name = "apns"

        def send(self, *args, **kwargs):
            raise PushError("Apple could not be reached.")

    class Crashing(Broken):
        def send(self, *args, **kwargs):
            raise RuntimeError("boom")

    owner = _login(OWNER)
    key = _lead_source(owner)
    for provider, number in ((Broken(), "3035550182"), (Crashing(), "3035550183")):
        monkeypatch.setattr(device_routes, "push_provider", lambda provider=provider: provider)
        owner.post("/v1/devices", json={"token": TOKENS["owner"]})
        assert _new_lead(key, phone=number, email=f"{number}@example.test").json()["outcome"] == "created"


def test_a_dead_phone_is_forgotten(monkeypatch) -> None:
    class Gone:
        name = "apns"

        def send(self, *args, **kwargs):
            return "dead"

    monkeypatch.setattr(device_routes, "push_provider", lambda: Gone())
    owner = _login(OWNER)
    owner.post("/v1/devices", json={"token": TOKENS["owner"]})
    assert owner.post("/v1/devices/test").json()["devices"] == 0


def _signed(path: str, params: dict) -> dict:
    data = BASE + path + "".join(f"{k}{params[k]}" for k in sorted(params))
    sig = base64.b64encode(hmac.new(AUTH.encode(), data.encode(), hashlib.sha1).digest()).decode()
    return {"content": urlencode(params), "headers": {"X-SignalWire-Signature": sig, "Content-Type": "application/x-www-form-urlencoded"}}


def test_an_incoming_text_pings_but_stop_does_not(phone: MockPush) -> None:
    owner = _login(OWNER)
    owner.put("/v1/texting/settings", json={"from_number": "3035550100"})
    owner.post("/v1/devices", json={"token": TOKENS["owner"]})
    path = "/v1/webhooks/signalwire/sms"
    hello = {"From": "+13035550184", "To": "+13035550100", "Body": "Is anyone coming today?", "MessageSid": "SMpush1"}
    assert TestClient(app).post(path, **_signed(path, hello)).status_code == 200
    assert [(i["title"], i["body"]) for i in phone.sent] == [("New text", "Open the app to read it.")]
    assert "anyone coming" not in json.dumps(phone.sent)
    phone.sent.clear()
    stop = {**hello, "Body": "STOP", "MessageSid": "SMpush2"}
    TestClient(app).post(path, **_signed(path, stop))
    assert phone.sent == []


def test_setup_checklist_lists_the_apple_keys_by_name_only(monkeypatch) -> None:
    monkeypatch.setenv("APNS_KEY_ID", "SECRET-KEY-ID-VALUE")
    response = _login(OWNER).get("/v1/setup/status")
    assert "SECRET-KEY-ID-VALUE" not in response.text
    item = next(entry for entry in response.json()["items"] if entry["id"] == "push")
    state = {entry["name"]: entry["set"] for entry in item["env"]}
    assert state["APNS_KEY_ID"] is True and state["APNS_KEY_P8"] is False and item["ready"] is False
