"""Submit A2P 10DLC through SignalWire Campaign Registry. Toll-free verification has no public API, so the payload is recorded as submitted."""

from __future__ import annotations

from northcrest_core.sms_onboarding import OnboardingRejected

from northcrest_adapters.signalwire_http import SignalWireHttp, SignalWireHttpError

_BRAND_STATE = {
    "pending": "in_review",
    "in_review": "in_review",
    "verified": "approved",
    "approved": "approved",
    "failed": "rejected",
    "rejected": "rejected",
}


class SignalWireComplianceRegistration:
    live = True

    def __init__(self, http: SignalWireHttp, project_id: str) -> None:
        self._http = http
        self._project = project_id

    def submit(self, payload: dict) -> dict:
        if payload.get("kind") == "toll_free_verification":
            return _recorded(payload)
        return self._submit_a2p(payload)

    def refresh(self, brand_id: str, campaign_id: str, number_sid: str, number_type: str) -> dict:
        if number_type == "toll_free":
            return self._refresh_toll_free(brand_id, campaign_id, number_sid)
        return self._refresh_a2p(brand_id, campaign_id)

    def _submit_a2p(self, payload: dict) -> dict:
        brand = self._post("/api/relay/rest/registry/beta/brands", payload["brand"])
        brand_id = str(brand.get("id") or "")
        if not brand_id:
            raise OnboardingRejected("SignalWire did not return a brand id")
        campaign_body = {**payload["campaign"], "brand_id": brand_id}
        campaign = self._post(f"/api/relay/rest/registry/beta/brands/{brand_id}/campaigns", campaign_body)
        campaign_id = str(campaign.get("id") or "")
        if not campaign_id:
            raise OnboardingRejected("SignalWire did not return a campaign id")
        return {
            "provider_brand_id": brand_id,
            "provider_campaign_id": campaign_id,
            "registration_status": "submitted",
            "rejection_reason": "",
        }

    def _refresh_a2p(self, brand_id: str, campaign_id: str) -> dict:
        if not brand_id:
            return _status("submitted", brand_id, campaign_id)
        brand = self._get(f"/api/relay/rest/registry/beta/brands/{brand_id}")
        campaign = self._get(f"/api/relay/rest/registry/beta/campaigns/{campaign_id}") if campaign_id else {}
        state = str(campaign.get("state") or brand.get("state") or "pending").lower()
        mapped = _BRAND_STATE.get(state, "in_review")
        reason = str(campaign.get("failure_reason") or brand.get("failure_reason") or "")
        return {
            "provider_brand_id": brand_id,
            "provider_campaign_id": campaign_id,
            "registration_status": mapped,
            "rejection_reason": reason[:500],
        }

    def _refresh_toll_free(self, brand_id: str, campaign_id: str, number_sid: str) -> dict:
        if not number_sid or number_sid.startswith("dry-"):
            return _status("in_review", brand_id, campaign_id)
        path = f"/api/laml/2010-04-01/Accounts/{self._project}/IncomingPhoneNumbers/{number_sid}.json"
        data = self._get(path)
        raw = str(data.get("verification_status") or "Unverified").lower()
        mapped = "approved" if raw == "verified" else "rejected" if "reject" in raw else "in_review"
        return {
            "provider_brand_id": brand_id,
            "provider_campaign_id": campaign_id,
            "registration_status": mapped,
            "rejection_reason": "" if mapped != "rejected" else "The carrier rejected toll-free verification.",
        }

    def _post(self, path: str, payload: dict) -> dict:
        try:
            return self._http.post_json(path, payload)
        except SignalWireHttpError as exc:
            raise OnboardingRejected(str(exc)) from exc

    def _get(self, path: str) -> dict:
        try:
            return self._http.get_json(path)
        except SignalWireHttpError as exc:
            raise OnboardingRejected(str(exc)) from exc


def _recorded(payload: dict) -> dict:
    return {
        "provider_brand_id": "",
        "provider_campaign_id": str(payload.get("phone_number") or ""),
        "registration_status": "submitted",
        "rejection_reason": "",
    }


def _status(status: str, brand_id: str, campaign_id: str) -> dict:
    return {
        "provider_brand_id": brand_id,
        "provider_campaign_id": campaign_id,
        "registration_status": status,
        "rejection_reason": "",
    }
