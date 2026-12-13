"""Graph state. The supervisor overwrites tenant_id from the trusted session."""

from typing import Annotated, Any, TypedDict

from northcrest_contracts.reducers import append_list, merge_dict


class GraphState(TypedDict, total=False):
    tenant_id: str
    thread_id: str
    channel: str
    source: str
    campaign: str
    external_id: str
    raw_payload: dict[str, Any]
    dialed_number: str
    form_key: str
    webhook_key: str
    contact_id: str
    lead_id: str
    phone: str
    email: str
    name: str
    problem_description: str
    service_type: str
    postal_code: str
    urgency: str
    timeline: str
    budget_cents: int
    decision_maker: bool
    referral: bool
    live_call: bool
    tenant_found: bool
    duplicate_open_lead: bool
    sms_consent: bool
    email_consent: bool
    after_hours: bool
    emergency: bool
    send_failed: bool
    lead_replied: bool
    no_reply: bool
    touch_count: int
    max_touches: int
    out_of_area: bool
    missing_key_slots: bool
    lead_score: int
    tier: str
    score_reasons: list[str]
    tier_a_min: int
    tier_b_min: int
    slot_available: bool
    conflict_detected: bool
    calendar_write_failed: bool
    schedule_retries: int
    retry_budget: int
    accept_first_slot: bool
    appointment_id: str
    proposed_lines: list[dict[str, Any]]
    quote_total_cents: int
    margin_bps: int
    unknown_sku: bool
    below_floor: bool
    over_threshold: bool
    owner_approves: bool
    approval_status: str
    handoff_flow: str | None
    handoff_reason: str
    active_agent: str
    active_flow: str
    handoff_state: str
    workflow_status: str
    step_count: int
    tool_call_count: int
    mutation_count: int
    clarification_count: int
    retry_count: int
    payment_attempts: int
    max_steps: int
    error_code: str
    retryable: bool
    scripted_replies: list[str]
    customer_utterance: str
    flags: Annotated[dict[str, Any], merge_dict]
    messages: Annotated[list[dict[str, str]], append_list]
    trace: Annotated[list[str], append_list]
    decision_history: Annotated[list[str], append_list]
    verifier_trace: Annotated[list[str], append_list]
    policy_trace: Annotated[list[str], append_list]
    policy_version: int
    governance_run_id: str
    policy_blocked: bool
