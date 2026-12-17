"""Text messages through Twilio's REST API, with the standard library only. Inert until the keys are set."""

import base64
import hashlib
import hmac
import json
import os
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


class TwilioSms:
    name = "twilio"

    def __init__(self, account_sid: str, auth_token: str, messaging_service: str = "", status_url: str = "") -> None:
        self._sid = account_sid
        self._token = auth_token
        self._service = messaging_service
        self._status_url = status_url

    @classmethod
    def from_env(cls) -> "TwilioSms | None":
        """No account or no token means texting is not connected. Callers then use the mock and say so."""
        sid = os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
        token = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
        if not sid or not token:
            return None
        base = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
        status = f"{base}/v1/webhooks/twilio/status" if base else ""
        return cls(sid, token, os.environ.get("TWILIO_MESSAGING_SERVICE_SID", "").strip(), status)

    def send(self, to: str, body: str, from_number: str) -> dict:
        form = {"To": f"+{to.lstrip('+')}", "Body": body}
        if self._service:
            form["MessagingServiceSid"] = self._service
        elif from_number:
            form["From"] = f"+{from_number.lstrip('+')}"
        else:
            raise SmsSendError("No sending number is set. Add the Twilio number in the texting settings.")
        if self._status_url:
            form["StatusCallback"] = self._status_url
        request = urllib.request.Request(  # noqa: S310
            f"https://api.twilio.com/2010-04-01/Accounts/{self._sid}/Messages.json",
            data=urllib.parse.urlencode(form).encode(),
            method="POST",
        )
        login = base64.b64encode(f"{self._sid}:{self._token}".encode()).decode()
        request.add_header("Authorization", f"Basic {login}")
        try:
            with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:  # noqa: S310
                data = json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            raise SmsSendError(_twilio_error(exc)) from None
        except (urllib.error.URLError, TimeoutError, ValueError):
            raise SmsSendError("Twilio could not be reached. It will be tried again.") from None
        return {"provider_id": str(data.get("sid") or ""), "status": "sent"}


def _twilio_error(exc: urllib.error.HTTPError) -> str:
    try:
        data = json.loads(exc.read().decode())
        return f"Twilio refused the message: {str(data.get('message') or exc.code)[:200]}"
    except (ValueError, OSError):
        return f"Twilio refused the message ({exc.code})"


def valid_twilio_signature(auth_token: str, url: str, params: dict[str, str], header: str) -> bool:
    """Twilio signs the full public URL plus every form field, sorted by name, with the account's auth token."""
    if not auth_token or not header:
        return False
    data = url + "".join(f"{key}{params[key]}" for key in sorted(params))
    expected = base64.b64encode(hmac.new(auth_token.encode(), data.encode(), hashlib.sha1).digest()).decode()
    return hmac.compare_digest(expected, header.strip())
