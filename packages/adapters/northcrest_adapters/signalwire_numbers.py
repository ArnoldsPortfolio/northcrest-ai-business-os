"""Search and buy SignalWire numbers, then set SmsUrl, VoiceUrl, and StatusCallback."""

from __future__ import annotations

from northcrest_core.sms_onboarding import OnboardingRejected

from northcrest_adapters.signalwire_http import SignalWireHttp, SignalWireHttpError

_SEARCH = {"local": "Local", "toll_free": "TollFree"}


class SignalWireNumberProvisioning:
    live = True

    def __init__(self, http: SignalWireHttp, project_id: str) -> None:
        self._http = http
        self._project = project_id

    def search(self, number_type: str, area_code: str) -> list[dict]:
        kind = _SEARCH.get(number_type)
        if kind is None:
            raise OnboardingRejected("Choose a local number or a toll-free number")
        query = {"AreaCode": area_code} if area_code else {}
        path = f"/api/laml/2010-04-01/Accounts/{self._project}/AvailablePhoneNumbers/US/{kind}.json"
        try:
            data = self._http.get_json(path, query)
        except SignalWireHttpError as exc:
            raise OnboardingRejected(str(exc)) from exc
        return [_available(row, number_type) for row in data.get("available_phone_numbers") or [] if row.get("phone_number")]

    def purchase(self, phone_number: str, webhooks: dict[str, str]) -> dict:
        form = {
            "PhoneNumber": phone_number,
            "SmsUrl": webhooks["sms_url"],
            "SmsMethod": "POST",
            "VoiceUrl": webhooks["voice_url"],
            "VoiceMethod": "POST",
            "StatusCallback": webhooks["status_url"],
            "StatusCallbackMethod": "POST",
        }
        path = f"/api/laml/2010-04-01/Accounts/{self._project}/IncomingPhoneNumbers.json"
        try:
            data = self._http.post_form(path, form)
        except SignalWireHttpError as exc:
            raise OnboardingRejected(str(exc)) from exc
        sid = str(data.get("sid") or "")
        if not sid:
            raise OnboardingRejected("SignalWire did not return a number id")
        return {
            "phone_number": str(data.get("phone_number") or phone_number),
            "sid": sid,
            "sms_url": webhooks["sms_url"],
            "voice_url": webhooks["voice_url"],
            "status_url": webhooks["status_url"],
            "dry_run": False,
        }


def _available(row: dict, number_type: str) -> dict:
    return {
        "phone_number": str(row.get("phone_number") or ""),
        "friendly_name": str(row.get("friendly_name") or row.get("phone_number") or ""),
        "number_type": number_type,
        "region": str(row.get("region") or ""),
    }
