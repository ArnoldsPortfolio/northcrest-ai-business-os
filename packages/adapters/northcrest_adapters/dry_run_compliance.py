"""Simulated carrier registration. Builds no network call; the payload is stored by the service."""

from __future__ import annotations

import uuid


class DryRunComplianceRegistration:
    live = False

    def submit(self, payload: dict) -> dict:
        kind = str(payload.get("kind") or "")
        brand = f"dry-brand-{uuid.uuid4()}"
        campaign = f"dry-campaign-{uuid.uuid4()}" if kind == "a2p_10dlc" else f"dry-tfv-{uuid.uuid4()}"
        return {
            "provider_brand_id": brand,
            "provider_campaign_id": campaign,
            "registration_status": "submitted",
            "rejection_reason": "",
        }

    def refresh(self, brand_id: str, campaign_id: str, number_sid: str, number_type: str) -> dict:
        return {
            "provider_brand_id": brand_id,
            "provider_campaign_id": campaign_id,
            "registration_status": "in_review",
            "rejection_reason": "",
        }
