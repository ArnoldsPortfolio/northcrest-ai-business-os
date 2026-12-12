"""Pure routers. They read state and do not call a port or a model."""

from collections.abc import Callable

from northcrest_contracts.state import GraphState

# Decision flag, default when the flag is absent.
YES_NO: dict[str, tuple[str, bool]] = {
    "route_f1_tenant_found": ("tenant_found", False),
    "route_f1_duplicate_open_lead": ("duplicate_open_lead", False),
    "route_f1_live_call_progress": ("live_call", False),
    "route_f1_sms_consent_file": ("sms_consent", False),
    "route_f2_after_hours": ("after_hours", False),
    "route_f2_emergency_keywords": ("emergency", False),
    "route_f2_send_failed": ("send_failed", False),
    "route_f2_lead_replied": ("lead_replied", False),
    "route_f2_no_reply_24h": ("no_reply", False),
    "route_f3_tenant_found": ("tenant_found", False),
    "route_f3_after_hours": ("after_hours", False),
    "route_f3_human_requested": ("human_requested", False),
    "route_f3_urgency_emergency": ("urgency_emergency", False),
    "route_f3_out_service_area": ("out_of_area", False),
    "route_f3_existing_booking_change": ("existing_booking", False),
    "route_f3_caller_verified": ("caller_verified", False),
    "route_f3_verified_within_2_tries": ("verified", False),
    "route_f4_out_service_area": ("out_of_area", False),
    "route_f4_missing_key_slots": ("missing_key_slots", False),
    "route_f5_slot_available": ("slot_available", True),
    "route_f5_double_booking_conflict": ("conflict_detected", False),
    "route_f5_calendar_write_failed": ("calendar_write_failed", False),
    "route_f6_reply_received": ("reply_received", False),
    "route_f6_reply_confirm": ("reply_confirm", False),
    "route_f6_reply_reschedule": ("reply_reschedule", False),
    "route_f6_reply_received_2": ("reply_received_2", False),
    "route_f6_customer_site": ("customer_on_site", False),
    "route_f7_notes_complete_scope_clear": ("notes_complete", True),
    "route_f7_unknown_sku_qty_out_bounds": ("unknown_sku", False),
    "route_f7_margin_below_floor": ("below_floor", False),
    "route_f7_total_approval_threshold": ("over_threshold", False),
    "route_f7_owner_approves": ("owner_approves", False),
    "route_f8_opened_replied_48h": ("opened_or_replied", False),
    "route_f8_reply_after_chases": ("reply_after_chases", False),
    "route_f8_customer_accepts": ("customer_accepts", False),
    "route_f8_negotiable_within_floor": ("negotiable", False),
    "route_f8_deposit_required": ("deposit_required", False),
    "route_f8_payment_failed": ("payment_failed", False),
    "route_f9_materials_stock": ("materials_in_stock", True),
    "route_f9_technician_matched": ("technician_matched", True),
    "route_f9_emergency_job": ("emergency_job", False),
    "route_f9_technician_late_by_15_min": ("technician_late", False),
    "route_f9_customer_accepts_new_time": ("customer_accepts_new_time", False),
    "route_f10_checklist_complete": ("checklist_complete", True),
    "route_f10_extra_work_found": ("extra_work", False),
    "route_f10_customer_approves_change": ("change_approved", False),
    "route_f10_balance_due_after_deposit": ("balance_due", False),
    "route_f11_payment_received": ("payment_received", False),
    "route_f11_card_declined_error": ("card_declined", False),
    "route_f11_recovered": ("recovered", False),
    "route_f11_paid": ("paid", False),
    "route_f11_paid_2": ("paid_2", False),
    "route_f11_customer_disputes_charge": ("disputes_charge", False),
    "route_f11_balance_write_off_limit": ("over_writeoff", False),
    "route_f12_customer_opted_messages": ("sms_consent", False),
    "route_f12_rating_received_3_days": ("rating_received", False),
    "route_f12_rating_4": ("rating_high", False),
    "route_f12_review_posted": ("review_posted", False),
    "route_f12_issue_resolved": ("issue_resolved", False),
    "route_f13_plan_eligible_service": ("plan_eligible", False),
    "route_f13_customer_accepts_plan": ("plan_accepted", False),
    "route_f13_consent_revoked_opted_out": ("consent_revoked", False),
    "route_f13_customer_books": ("customer_books", False),
    "route_f14_referral_program_active_tenant": ("referral_program", False),
    "route_f14_customer_shares_referral": ("referral_shared", False),
    "route_f14_referrer_eligible_not_self_no": ("referrer_eligible", False),
    "route_f15_owner_approves_assets": ("assets_approved", False),
    "route_f15_budget_cap_hit_cpl_over": ("budget_cap_hit", False),
    "route_f15_roi_target": ("roi_ok", False),
    "route_f15_data_30_leads": ("enough_leads", False),
    "route_f16_matches_ledger": ("ledger_match", False),
    "route_f16_resolved_within_3_days": ("resolved_in_time", False),
    "route_f16_all_timesheets_approved": ("timesheets_approved", False),
    "route_f16_variance_10_vs_last_run": ("variance_high", False),
    "route_f16_submission_error": ("submission_error", False),
    "route_f16_tax_filing_due_14_days": ("tax_due", False),
    "route_f16_filed_paid_by_due_3d": ("filed_on_time", False),
    "route_f17_5_qualified_applicants_7_days": ("enough_applicants", False),
    "route_f17_passes_screen": ("screen_passed", False),
    "route_f17_hire_decision": ("hire", False),
    "route_f17_accepted_check_clear": ("check_clear", False),
    "route_f17_quiz_80": ("quiz_passed", False),
    "route_f17_30_day_review_passed": ("review_passed", False),
    "route_f18_isolation_test_passes": ("isolation_ok", False),
    "route_f18_new_number_needed": ("new_number", False),
    "route_f18_provisioning_ok": ("provisioning_ok", False),
    "route_f18_all_connection_tests_pass": ("connections_ok", False),
    "route_f18_test_call_test_text_pass": ("test_call_ok", False),
    "route_f19_consent_file_this_channel": ("channel_consent", False),
    "route_f19_inside_quiet_hours_tenant_local": ("inside_quiet_hours", False),
    "route_f19_contact_dnc_opted_out": ("suppressed", False),
    "route_f19_channel_is_voice": ("channel_is_voice", False),
    "route_f19_caller_objects_recording": ("objects_recording", False),
    "route_f19_also_asks_delete_data": ("asks_delete", False),
    "route_f20_requester_identity_verified": ("identity_verified", False),
    "route_f20_verified_within_2_tries": ("verified", False),
    "route_f20_legal_hold_tax_retention_duty": ("legal_hold", False),
    "route_f20_request_type_export": ("export_request", False),
    "route_f20_deletion_verified_all_stores": ("deletion_verified", False),
    "route_f21_urgent_exception_found": ("urgent_exception", False),
    "route_f21_owner_acknowledges_30_min": ("owner_acked", False),
    "route_f21_owner_channel_verified_not_muted": ("owner_channel_ok", False),
    "route_f21_owner_replies_approve_decline": ("owner_replied", False),
    "route_f22_emergency_safety_risk": ("emergency", False),
    "route_f22_live_call": ("live_call", False),
    "route_f22_within_hours_call_set": ("within_hours", False),
    "route_f22_human_answers_within_20s": ("human_answered", False),
    "route_f22_contacts_left_rota": ("rota_remaining", False),
    "route_f23_retryable_timeout_5xx_rate_limit": ("retryable", False),
    "route_f23_auth_config_error": ("auth_error", False),
    "route_f23_succeeded": ("retry_succeeded", False),
    "route_f23_customer_impacting_booking_payment_emergency": ("customer_impacting", False),
    "route_f13_attempts_3": ("attempts_exhausted", False),
}


def read_flag(state: GraphState, key: str, default: bool = False) -> bool:
    if key in state and state.get(key) is not None:
        return bool(state.get(key))
    bag = state.get("flags") or {}
    if key in bag:
        return bool(bag[key])
    return default


def _yes_no(key: str, default: bool) -> Callable[[GraphState], str]:
    def route(state: GraphState) -> str:
        if read_flag(state, key, default):
            return "yes"
        return "no"

    return route


def route_f2_touches_3(state: GraphState) -> str:
    limit = int(state.get("max_touches") or 3)
    if int(state.get("touch_count") or 0) >= limit:
        return "yes"
    return "no"


def route_f4_lead_score_70(state: GraphState) -> str:
    if int(state.get("lead_score") or 0) >= int(state.get("tier_a_min") or 70):
        return "yes"
    return "no"


def route_f4_lead_score_40(state: GraphState) -> str:
    if int(state.get("lead_score") or 0) >= int(state.get("tier_b_min") or 40):
        return "yes"
    return "no"


def route_f5_retries_3(state: GraphState) -> str:
    if int(state.get("schedule_retries") or 0) < int(state.get("retry_budget") or 3):
        return "yes"
    return "no"


def route_f23_retries_3(state: GraphState) -> str:
    if int(state.get("retry_count") or 0) < int(state.get("retry_budget") or 3):
        return "yes"
    return "no"


ROUTES: dict[str, Callable[[GraphState], str]] = {
    name: _yes_no(key, default) for name, (key, default) in YES_NO.items()
}
ROUTES["route_f2_touches_3"] = route_f2_touches_3
ROUTES["route_f4_lead_score_70"] = route_f4_lead_score_70
ROUTES["route_f4_lead_score_40"] = route_f4_lead_score_40
ROUTES["route_f5_retries_3"] = route_f5_retries_3
ROUTES["route_f23_retries_3"] = route_f23_retries_3


def route_f8_retry_or_escalate(state: GraphState) -> str:
    if int(state.get("payment_attempts") or 0) >= 3:
        return "exhausted"
    return "retry"


ROUTES["route_f8_retry_or_escalate"] = route_f8_retry_or_escalate

ROUTE_CASES: dict[str, list[tuple[str, dict]]] = {
    name: [("yes", {"flags": {key: True}}), ("no", {"flags": {key: False}})] for name, (key, _default) in YES_NO.items()
}
ROUTE_CASES["route_f2_touches_3"] = [("yes", {"touch_count": 3}), ("no", {"touch_count": 1})]
ROUTE_CASES["route_f4_lead_score_70"] = [("yes", {"lead_score": 80, "tier_a_min": 70}), ("no", {"lead_score": 50, "tier_a_min": 70})]
ROUTE_CASES["route_f4_lead_score_40"] = [("yes", {"lead_score": 40, "tier_b_min": 40}), ("no", {"lead_score": 10, "tier_b_min": 40})]
ROUTE_CASES["route_f5_retries_3"] = [("yes", {"schedule_retries": 0, "retry_budget": 3}), ("no", {"schedule_retries": 3, "retry_budget": 3})]
ROUTE_CASES["route_f23_retries_3"] = [("yes", {"retry_count": 1, "retry_budget": 3}), ("no", {"retry_count": 3, "retry_budget": 3})]
ROUTE_CASES["route_f8_retry_or_escalate"] = [("retry", {"payment_attempts": 1}), ("exhausted", {"payment_attempts": 3})]
