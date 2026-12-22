"""Move a live SignalWire call. Keys stay in the HTTP adapter and never appear in raised errors."""

from __future__ import annotations

import os
import re
from xml.sax.saxutils import escape

from northcrest_adapters.signalwire_http import SignalWireHttp, SignalWireHttpError
from northcrest_adapters.signalwire_sms import SmsSendError, space_host

_SID = re.compile(r"^CA[A-Za-z0-9]{8,64}$")


class SignalWireCallError(Exception):
    """The call could not be updated. The message is safe to show."""


class SignalWireCallControl:
    def __init__(self, http: SignalWireHttp, project_id: str) -> None:
        self._http = http
        self._project = project_id

    @classmethod
    def from_env(cls) -> SignalWireCallControl | None:
        project = os.environ.get("SIGNALWIRE_PROJECT_ID", "").strip()
        token = os.environ.get("SIGNALWIRE_API_TOKEN", "").strip()
        space = os.environ.get("SIGNALWIRE_SPACE", "").strip()
        if not project or not token or not space:
            return None
        try:
            host = space_host(space)
        except SmsSendError:
            return None
        return cls(SignalWireHttp(project, token, host), project)

    def transfer(self, call_sid: str, number: str) -> None:
        twiml = f"<Response><Say>Connecting you now.</Say><Dial>{escape(number)}</Dial></Response>"
        self._update(call_sid, twiml)

    def redirect(self, call_sid: str, twiml: str) -> None:
        self._update(call_sid, twiml)

    def _update(self, call_sid: str, twiml: str) -> None:
        if not _SID.match(call_sid):
            raise SignalWireCallError("That call id is not valid")
        path = f"/api/laml/2010-04-01/Accounts/{self._project}/Calls/{call_sid}.json"
        try:
            self._http.post_form(path, {"Twiml": twiml})
        except SignalWireHttpError as exc:
            raise SignalWireCallError(str(exc)) from None
