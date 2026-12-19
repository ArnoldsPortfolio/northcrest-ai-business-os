"""Text messages through SignalWire's SignalWire-compatible REST API, with the standard library only. Inert until the keys are set."""

import base64
import hashlib
import hmac
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid

from northcrest_core.sms import SmsSendError

_TIMEOUT_SECONDS = 15


class MockSms:
    """Used until a provider is connected. Nothing leaves the building."""

    name = "mock"

    def send(self, to: str, body: str, from_number: str) -> dict:
        return {"provider_id": f"mock-{uuid.uuid4()}", "status": "sent"}


class SignalWireSms:
    name = "signalwire"

    def __init__(self, project_id: str, api_token: str, space: str, status_url: str = "") -> None:
        self._project = project_id
        self._token = api_token
        self._host = space_host(space)
        self._status_url = status_url

    @classmethod
    def from_env(cls) -> "SignalWireSms | None":
        """No project, token or space means texting is not connected. Callers then use the mock and say so."""
        project = os.environ.get("SIGNALWIRE_PROJECT_ID", "").strip()
        token = os.environ.get("SIGNALWIRE_API_TOKEN", "").strip()
        space = os.environ.get("SIGNALWIRE_SPACE", "").strip()
        if not project or not token or not space:
            return None
        base = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
        status = f"{base}/v1/webhooks/signalwire/status" if base else ""
        return cls(project, token, space, status)

    def send(self, to: str, body: str, from_number: str) -> dict:
        if not from_number:
            raise SmsSendError("No sending number is set. Add the SignalWire number in the texting settings.")
        form = {"To": f"+{to.lstrip('+')}", "From": f"+{from_number.lstrip('+')}", "Body": body}
        if self._status_url:
            form["StatusCallback"] = self._status_url
        request = urllib.request.Request(  # noqa: S310
            f"https://{self._host}/api/laml/2010-04-01/Accounts/{self._project}/Messages.json",
            data=urllib.parse.urlencode(form).encode(),
            method="POST",
        )
        login = base64.b64encode(f"{self._project}:{self._token}".encode()).decode()
        request.add_header("Authorization", f"Basic {login}")
        try:
            with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:  # noqa: S310
                data = json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            raise SmsSendError(_provider_error(exc)) from None
        except (urllib.error.URLError, TimeoutError, ValueError):
            raise SmsSendError("SignalWire could not be reached. It will be tried again.") from None
        return {"provider_id": str(data.get("sid") or ""), "status": "sent"}


def space_host(space: str) -> str:
    """ "acme" and "acme.signalwire.com" both mean the same space. Anything outside signalwire.com is refused so keys never go elsewhere."""
    name = space.strip().lower().removeprefix("https://").split("/")[0]
    if not name.endswith(".signalwire.com"):
        name = f"{name}.signalwire.com"
    if not re.fullmatch(r"[a-z0-9-]+\.signalwire\.com", name):
        raise SmsSendError("The SignalWire space name looks wrong. Use the name in your SignalWire address, like acme.signalwire.com.")
    return name


def _provider_error(exc: urllib.error.HTTPError) -> str:
    try:
        data = json.loads(exc.read().decode())
        return f"SignalWire refused the message: {str(data.get('message') or exc.code)[:200]}"
    except (ValueError, OSError):
        return f"SignalWire refused the message ({exc.code})"


def valid_signalwire_signature(signing_key: str, url: str, params: dict[str, str], header: str) -> bool:
    """SignalWire signs the full public URL plus every form field, sorted by name, with the project's signing key (same scheme as SignalWire)."""
    if not signing_key or not header:
        return False
    data = url + "".join(f"{key}{params[key]}" for key in sorted(params))
    expected = base64.b64encode(hmac.new(signing_key.encode(), data.encode(), hashlib.sha1).digest()).decode()
    return hmac.compare_digest(expected, header.strip())
