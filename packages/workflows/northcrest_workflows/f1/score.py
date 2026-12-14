"""Placeholder score on create. F4 owns qualification. This is not a model call."""

from northcrest_contracts.commands import ScoreLead
from northcrest_core.scoring import LeadScore, LeadScorer

from northcrest_workflows.f1.schemas import SCORE_BASIS


def preliminary_score(raw: dict) -> LeadScore:
    contact = raw.get("contact") or {}
    config = raw.get("config") or {}
    referral = raw.get("source") == "referral" or bool(raw.get("referral_code"))
    timeline = "this_week" if raw.get("message") else "later"
    return LeadScorer().score(
        ScoreLead(
            timeline=timeline,
            budget_cents=0,
            decision_maker=True,
            has_phone=bool(contact.get("phone")),
            has_name=bool(raw.get("name")),
            referral=referral,
            urgency="standard",
            tier_a_min=int(config.get("tier_a_min") or 70),
            tier_b_min=int(config.get("tier_b_min") or 40),
        )
    )


def scored_lead(lead_id: str, contact_id: str, score: LeadScore, owner_id: str | None, external_id: str) -> dict:
    return {
        "lead_id": str(lead_id),
        "contact_id": str(contact_id),
        "score": score.score,
        "tier": score.tier,
        "pipeline_stage": "open",
        "assigned_owner_id": owner_id,
        "score_basis": SCORE_BASIS,
        "external_id": external_id,
    }
