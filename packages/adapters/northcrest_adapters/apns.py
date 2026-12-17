"""Apple push notifications over HTTP/2 with a .p8 key. Needs APNS_KEY_ID, APNS_TEAM_ID, APNS_KEY_P8 and APNS_BUNDLE_ID."""

import base64
import json
import os
import time
import uuid
from dataclasses import dataclass

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from northcrest_core.push import PushError

PRODUCTION = "https://api.push.apple.com"
SANDBOX = "https://api.sandbox.push.apple.com"
# Apple wants a fresh token at least every hour and not more than every 20 minutes.
TOKEN_SECONDS = 40 * 60
DEAD_REASONS = frozenset({"BadDeviceToken", "Unregistered", "DeviceTokenNotForTopic"})


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@dataclass(frozen=True)
class ApnsConfig:
    key_id: str
    team_id: str
    key_pem: str
    bundle_id: str
    sandbox: bool

    @classmethod
    def from_env(cls) -> "ApnsConfig | None":
        key_id = os.environ.get("APNS_KEY_ID", "").strip()
        team = os.environ.get("APNS_TEAM_ID", "").strip()
        pem = os.environ.get("APNS_KEY_P8", "").strip().replace("\\n", "\n")
        bundle = os.environ.get("APNS_BUNDLE_ID", "").strip()
        if not (key_id and team and pem and bundle):
            return None
        return cls(key_id, team, pem, bundle, os.environ.get("APNS_ENV", "production").strip().lower() == "sandbox")


def make_jwt(config: ApnsConfig, now: int | None = None) -> str:
    """The signed sign-in token Apple asks for: ES256, header with the key id, claims with the team id."""
    header = _b64(json.dumps({"alg": "ES256", "kid": config.key_id}, separators=(",", ":")).encode())
    claims = _b64(json.dumps({"iss": config.team_id, "iat": int(now or time.time())}, separators=(",", ":")).encode())
    key = serialization.load_pem_private_key(config.key_pem.encode(), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey):
        raise PushError("The APNs key is not an Apple .p8 key.")
    r, s = decode_dss_signature(key.sign(f"{header}.{claims}".encode(), ec.ECDSA(hashes.SHA256())))
    return f"{header}.{claims}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def payload(title: str, body: str, data: dict | None = None) -> dict:
    return {"aps": {"alert": {"title": title, "body": body}, "sound": "default"}, **(data or {})}


class MockPush:
    """Records what would be sent. Used until Apple keys are set, so nothing leaves the system."""

    name = "mock"

    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send(self, token: str, title: str, body: str, data: dict | None = None) -> str:
        self.sent.append({"token": token, "title": title, "body": body, "data": data or {}})
        return "sent"


class ApnsPush:
    name = "apns"

    def __init__(self, config: ApnsConfig, client: httpx.Client | None = None) -> None:
        self._config = config
        self._client = client or httpx.Client(http2=True, timeout=8)
        self._jwt = ""
        self._jwt_at = 0

    @classmethod
    def from_env(cls) -> "ApnsPush | None":
        config = ApnsConfig.from_env()
        return cls(config) if config else None

    def _auth(self) -> str:
        if not self._jwt or time.time() - self._jwt_at > TOKEN_SECONDS:
            self._jwt, self._jwt_at = make_jwt(self._config), int(time.time())
        return self._jwt

    def send(self, token: str, title: str, body: str, data: dict | None = None) -> str:
        """Returns "sent" or "dead" (the phone no longer wants pushes; forget the token). Other failures raise PushError."""
        base = SANDBOX if self._config.sandbox else PRODUCTION
        headers = {
            "authorization": f"bearer {self._auth()}",
            "apns-topic": self._config.bundle_id,
            "apns-push-type": "alert",
            "apns-priority": "10",
            "apns-id": str(uuid.uuid4()),
        }
        try:
            response = self._client.post(f"{base}/3/device/{token}", headers=headers, content=json.dumps(payload(title, body, data)))
        except httpx.HTTPError as exc:
            raise PushError("Apple could not be reached.") from exc
        if response.status_code == 200:
            return "sent"
        reason = _reason(response)
        if response.status_code == 410 or reason in DEAD_REASONS:
            return "dead"
        raise PushError(f"Apple refused the push: {reason or response.status_code}")


def _reason(response: httpx.Response) -> str:
    try:
        return str(response.json().get("reason", ""))
    except ValueError:
        return ""
