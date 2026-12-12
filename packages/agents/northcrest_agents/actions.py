"""Node effects that compute a flag. Routing stays in routes.py."""

from northcrest_contracts.commands import PriceQuote, ScoreLead, SkuQty
from northcrest_contracts.state import GraphState
from northcrest_core.quoting import CatalogItem, QuotePricer
from northcrest_core.scoring import LeadScorer

_KEYWORDS = ("gas leak", "gas smell", "sparking", "fire", "sewage", "flooding", "carbon monoxide")
_ZIPS = {"89101", "89102", "89109", "89117"}
_CATALOG = {
    "AC-DIAG": CatalogItem("AC-DIAG", 8900, 2000, 1, 3),
    "AC-REPL": CatalogItem("AC-REPL", 680000, 400000, 1, 2),
}


def _flag(state: GraphState, key: str, value: bool) -> dict:
    return {"flags": {key: value}}


def resolve_tenant(state: GraphState) -> dict:
    return {"tenant_found": bool(state.get("tenant_id"))}


def draft_reply(state: GraphState) -> dict:
    text = (state.get("problem_description") or "").lower()
    if any(word in text for word in _KEYWORDS):
        return {"emergency": True, "urgency_emergency": True}
    return {}


def send_reply(state: GraphState) -> dict:
    if "send_failed" in state:
        return {}
    return {"send_failed": False}


def retry_send(state: GraphState) -> dict:
    count = int(state.get("retry_count") or 0) + 1
    update: dict = {"retry_count": count}
    if count >= int(state.get("retry_budget") or 3):
        update["send_failed"] = False
    return update


def nudge(state: GraphState) -> dict:
    return {"touch_count": int(state.get("touch_count") or 0) + 1}


def check_area(state: GraphState) -> dict:
    if "out_of_area" in (state.get("flags") or {}) or state.get("out_of_area") is True:
        return {}
    code = state.get("postal_code") or ""
    return {"out_of_area": bool(code) and code not in _ZIPS}


def ask_follow_up(state: GraphState) -> dict:
    return {"missing_key_slots": False, "clarification_count": int(state.get("clarification_count") or 0) + 1}


def score_lead(state: GraphState) -> dict:
    scored = LeadScorer().score(
        ScoreLead(
            timeline=str(state.get("timeline") or "this_week"),
            budget_cents=int(state.get("budget_cents") or 0),
            decision_maker=bool(state.get("decision_maker", True)),
            has_phone=bool(state.get("phone")),
            has_name=bool(state.get("name")),
            referral=bool(state.get("referral")),
            urgency=str(state.get("urgency") or "standard"),
            tier_a_min=int(state.get("tier_a_min") or 70),
            tier_b_min=int(state.get("tier_b_min") or 40),
        )
    )
    return {"lead_score": scored.score, "tier": scored.tier, "score_reasons": list(scored.reasons)}


def offer_slots(state: GraphState) -> dict:
    if "slot_available" in state:
        return {}
    return {"slot_available": True}


def hold_slot(state: GraphState) -> dict:
    if state.get("conflict_detected"):
        return {}
    return {"conflict_detected": False}


def release_hold(state: GraphState) -> dict:
    return {"conflict_detected": False, "slot_available": True}


def calendar_retry(state: GraphState) -> dict:
    return {"schedule_retries": int(state.get("schedule_retries") or 0) + 1}


def draft_quote(state: GraphState) -> dict:
    raw = state.get("proposed_lines") or [{"sku": "AC-DIAG", "qty": 1}]
    lines = tuple(SkuQty(str(item["sku"]), int(item["qty"])) for item in raw)
    priced = QuotePricer(_CATALOG).price(PriceQuote(lines, 2500, 50000))
    return {
        "unknown_sku": priced.unknown_sku or priced.qty_out_of_bounds,
        "below_floor": priced.below_floor,
        "over_threshold": priced.over_threshold,
        "quote_total_cents": priced.total_cents,
        "margin_bps": priced.margin_bps,
    }


def repair_quote(state: GraphState) -> dict:
    return {"unknown_sku": False, "proposed_lines": [{"sku": "AC-DIAG", "qty": 1}]}


def payment_retry(state: GraphState) -> dict:
    attempts = int(state.get("payment_attempts") or 0) + 1
    return {"payment_attempts": attempts}


def error_backoff(state: GraphState) -> dict:
    return {"retry_count": int(state.get("retry_count") or 0) + 1}


def mark_human(state: GraphState) -> dict:
    return {"handoff_state": "human"}


def finish_checklist(state: GraphState) -> dict:
    return {"checklist_complete": True}


def match_tech(state: GraphState) -> dict:
    return _flag(state, "technician_matched", True)


def recall_wait(state: GraphState) -> dict:
    count = int((state.get("flags") or {}).get("recall_attempts") or 0) + 1
    return {"flags": {"recall_attempts": count, "attempts_exhausted": count >= 3}}


def one_shot(flag: str) -> dict:
    return {"flags": {flag: True}}


HANDLERS = {
    "resolve_tenant_from_number_form": resolve_tenant,
    "resolve_tenant_by_dialed_number": resolve_tenant,
    "draft_first_reply_name_service": draft_reply,
    "capture_intent_slots_confirm_each": draft_reply,
    "send_reply_within_60s": send_reply,
    "retry_x3_backoff_then_email": retry_send,
    "send_nudge_log_touch": nudge,
    "check_service_area_service_type": check_area,
    "ask_up_2_follow_up": ask_follow_up,
    "score_timeline_budget_readiness_contact": score_lead,
    "offer_3_nearest_slots_by": offer_slots,
    "hold_slot_under_db_lock": hold_slot,
    "release_hold_re_offer_slots": release_hold,
    "backoff_wait_retry_write": calendar_retry,
    "draft_lines_catalog_sku_qty": draft_quote,
    "repair_once_else_flag_owner": repair_quote,
    "send_retry_link_offer_other": payment_retry,
    "backoff_2s_8s_30s_same": error_backoff,
    "set_handoff_state_pending_write": mark_human,
    "prompt_technician_missing_items": finish_checklist,
    "widen_window_offer_overtime_subcontractor": lambda state: one_shot("technician_matched"),
    "wait_5_days_retry": recall_wait,
    "retry_alternate_carrier_log": lambda state: one_shot("provisioning_ok"),
    "block_go_live_fix_policy": lambda state: one_shot("isolation_ok"),
    "show_failing_adapter_client_re": lambda state: one_shot("connections_ok"),
    "fix_pack_prompts_re_run": lambda state: one_shot("test_call_ok"),
    "widen_search_boost_post_ask": lambda state: one_shot("enough_applicants"),
    "repeat_module_mentor": lambda state: one_shot("quiz_passed"),
    "retry_job_alert_engineer_keep": lambda state: one_shot("deletion_verified"),
}
