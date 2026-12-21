"""HTTP calls to one SignalWire space. Keys stay in this object and never appear in raised errors."""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request

_TIMEOUT_SECONDS = 15


class SignalWireHttpError(Exception):
    """SignalWire refused the call or could not be reached. The message is safe to show."""


class SignalWireHttp:
    def __init__(self, project_id: str, api_token: str, host: str) -> None:
        self._project = project_id
        self._token = api_token
        self._host = host

    def get_json(self, path: str, query: dict[str, str] | None = None) -> dict:
        suffix = f"?{urllib.parse.urlencode(query)}" if query else ""
        return self._send("GET", f"{path}{suffix}", None, None)

    def post_form(self, path: str, form: dict[str, str]) -> dict:
        body = urllib.parse.urlencode(form).encode()
        return self._send("POST", path, body, "application/x-www-form-urlencoded")

    def post_json(self, path: str, payload: dict) -> dict:
        body = json.dumps(payload).encode()
        return self._send("POST", path, body, "application/json")

    def _send(self, method: str, path: str, body: bytes | None, content_type: str | None) -> dict:
        request = urllib.request.Request(  # noqa: S310
            f"https://{self._host}{path}",
            data=body,
            method=method,
        )
        login = base64.b64encode(f"{self._project}:{self._token}".encode()).decode()
        request.add_header("Authorization", f"Basic {login}")
        if content_type:
            request.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:  # noqa: S310
                raw = response.read().decode()
        except urllib.error.HTTPError as exc:
            raise SignalWireHttpError(_provider_error(exc)) from None
        except (urllib.error.URLError, TimeoutError, ValueError):
            raise SignalWireHttpError("SignalWire could not be reached. Try again in a moment.") from None
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except ValueError:
            raise SignalWireHttpError("SignalWire returned a response this app could not read.") from None
        return data if isinstance(data, dict) else {}


def _provider_error(exc: urllib.error.HTTPError) -> str:
    try:
        data = json.loads(exc.read().decode())
        message = str(data.get("message") or data.get("error") or exc.code)
        return f"SignalWire refused the request: {message[:200]}"
    except (ValueError, OSError):
        return f"SignalWire refused the request ({exc.code})"
