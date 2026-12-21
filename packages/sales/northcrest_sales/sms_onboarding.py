"""Self-serve texting number onboarding. The owner picks a number, stores the compliance profile, and submits carrier registration."""

from __future__ import annotations

from northcrest_core.sms_onboarding import (
    OnboardingRejected,
    clean_area_code,
    clean_number_type,
    clean_profile,
    e164,
    hosted_policy_url,
    make_slug,
    matches_type,
    registration_payload,
    seal_ein,
    status_label,
    webhook_urls,
)

from northcrest_sales.access import SalesAccess
from northcrest_sales.errors import SalesForbidden, SalesRejected

_LOCKED = frozenset({"submitted", "in_review", "approved"})


class SmsOnboardingService:
    def __init__(self, store, numbers, compliance, base_url: str = "", live_provisioning: bool = False) -> None:
        self._store = store
        self._numbers = numbers
        self._compliance = compliance
        self._base = base_url.rstrip("/")
        self._live = live_provisioning
        self._access = SalesAccess()

    def state(self, role: str) -> dict:
        self._allow(role)
        return self._public(self._store.current())

    def available(self, role: str, number_type: str, area_code: str) -> dict:
        self._allow(role)
        kind = self._kind(number_type)
        area = self._area(area_code, kind)
        if kind == "local" and not area:
            raise SalesRejected("Enter a 3-digit area code")
        items = self._numbers.search(kind, area)
        return {"items": items, "live": self._numbers.live, "number_type": kind, "area_code": area}

    def submit(self, role: str, raw: dict) -> dict:
        self._allow(role, owner_only=True)
        current = self._store.current() or {}
        if current.get("registration_status") in _LOCKED:
            raise SalesRejected("This registration is already with the carrier. Refresh the status, or wait for a decision.")
        kind = self._kind(raw.get("number_type"))
        area = self._area(raw.get("preferred_area_code"), kind)
        profile = self._profile(raw)
        phone = self._phone(raw.get("phone_number"), kind, area)
        slug = current.get("opt_in_slug") or self._fresh_slug(profile["legal_business_name"])
        self._store.save_profile(
            {**profile, "number_type": kind, "preferred_area_code": area or None, "ein_sealed": seal_ein(profile["ein"]), "opt_in_slug": slug}
        )
        bought = self._ensure_number(current, phone)
        policy = hosted_policy_url(self._base, slug)
        payload = registration_payload(profile, profile["ein"], kind, bought["phone_number"], policy)
        result = self._compliance.submit(payload)
        self._store.mark_submitted(result)
        return {**self._public(self._store.current()), "message": "Number saved and carrier registration submitted."}

    def refresh(self, role: str) -> dict:
        self._allow(role, owner_only=True)
        current = self._store.current()
        if not current or current["registration_status"] in ("not_started", "draft", "number_provisioned"):
            raise SalesRejected("Submit carrier registration before refreshing its status")
        result = self._compliance.refresh(
            current["provider_brand_id"],
            current["provider_campaign_id"],
            current["signalwire_number_sid"],
            current["number_type"] or "",
        )
        self._store.mark_status(result)
        return {**self._public(self._store.current()), "message": "Registration status refreshed."}

    def _ensure_number(self, current: dict, phone: str) -> dict:
        existing = current.get("provisioned_phone_number") or ""
        hooks = webhook_urls(self._base)
        if existing:
            return {"phone_number": existing, "sid": current.get("signalwire_number_sid") or ""}
        bought = self._numbers.purchase(phone, hooks)
        digits = bought["phone_number"].lstrip("+")
        self._store.save_number(
            {
                "provisioned_phone_number": bought["phone_number"],
                "signalwire_number_sid": bought["sid"],
                "webhook_sms_url": hooks["sms_url"],
                "webhook_voice_url": hooks["voice_url"],
                "webhook_status_url": hooks["status_url"],
            }
        )
        self._store.save_texting_number(digits)
        return bought

    def _public(self, row: dict | None) -> dict:
        data = row or {}
        slug = data.get("opt_in_slug") or ""
        status = data.get("registration_status") or "not_started"
        return {
            "number_type": data.get("number_type"),
            "preferred_area_code": data.get("preferred_area_code") or "",
            "provisioned_phone_number": data.get("provisioned_phone_number") or "",
            "legal_business_name": data.get("legal_business_name") or "",
            "ein_last4": data.get("ein_last4") or "",
            "business_address": data.get("business_address") or "",
            "website_url": data.get("website_url") or "",
            "contact_name": data.get("contact_name") or "",
            "contact_email": data.get("contact_email") or "",
            "contact_phone": data.get("contact_phone") or "",
            "opt_in_slug": slug,
            "hosted_policy_url": hosted_policy_url(self._base, slug),
            "registration_status": status,
            "registration_label": status_label(status),
            "rejection_reason": data.get("rejection_reason") or "",
            "provider_brand_id": data.get("provider_brand_id") or "",
            "provider_campaign_id": data.get("provider_campaign_id") or "",
            "webhooks": {
                "sms_url": data.get("webhook_sms_url") or webhook_urls(self._base)["sms_url"],
                "voice_url": data.get("webhook_voice_url") or webhook_urls(self._base)["voice_url"],
                "status_url": data.get("webhook_status_url") or webhook_urls(self._base)["status_url"],
            },
            "live_provisioning": self._live,
            "provisioner_live": self._numbers.live,
        }

    def _allow(self, role: str, owner_only: bool = False) -> None:
        reason = self._access.refusal(role)
        if reason:
            raise SalesForbidden(reason)
        if owner_only and role != "owner":
            raise SalesForbidden("Only an owner can provision a texting number")

    def _kind(self, value: object) -> str:
        try:
            return clean_number_type(value)
        except OnboardingRejected as exc:
            raise SalesRejected(str(exc)) from exc

    def _area(self, value: object, kind: str) -> str:
        try:
            return clean_area_code(value, kind)
        except OnboardingRejected as exc:
            raise SalesRejected(str(exc)) from exc

    def _profile(self, raw: dict) -> dict:
        try:
            return clean_profile(raw)
        except OnboardingRejected as exc:
            raise SalesRejected(str(exc)) from exc

    def _phone(self, value: object, kind: str, area: str) -> str:
        try:
            phone = e164(value)
            matches_type(phone, kind, area)
            return phone
        except OnboardingRejected as exc:
            raise SalesRejected(str(exc)) from exc

    def _fresh_slug(self, legal_name: str) -> str:
        for _ in range(8):
            slug = make_slug(legal_name)
            if not self._store.slug_taken(slug):
                return slug
        raise SalesRejected("Could not create a public policy link. Try again.")
