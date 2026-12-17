"""Closed column lists. A tenant column cannot be mapped."""

LEAD_FIELDS = frozenset(
    {
        "full_name",
        "phone",
        "email",
        "source",
        "campaign",
        "problem",
        "postal_code",
        "budget_amount",
        "external_id",
        "stage",
        "lost_reason",
        "quote_total",
    }
)
APPOINTMENT_FIELDS = frozenset({"technician_name", "starts_at", "ends_at", "title", "phone", "email", "status"})
STAGES = frozenset({"new", "contacted", "quoted", "won", "lost"})
VISIT_STATUSES = frozenset({"held", "booked", "in_progress", "done", "cancelled", "no_show"})
CLAIM_HEADERS = frozenset({"consent", "opt_in", "opt-in", "sms", "email_opt_in"})
_ALIASES = {
    "full_name": "name full_name customer customer_name client client_name contact contact_name lead_name display_name",
    "phone": "phone phone_number mobile mobile_phone cell cell_phone cell_number telephone tel primary_phone main_phone contact_number",
    "email": "email email_address e_mail primary_email contact_email",
    "source": "source lead_source referral referral_source channel",
    "campaign": "campaign campaign_name",
    "problem": "problem notes note description issue service_requested service details comments message job_description",
    "postal_code": "postal_code zip zip_code zipcode postcode postal",
    "budget_amount": "budget budget_amount",
    "external_id": "external_id id customer_id client_id lead_id record_id crm_id",
    "stage": "stage lead_stage pipeline_stage deal_stage lead_status",
    "lost_reason": "lost_reason loss_reason closed_lost_reason",
    "quote_total": "quote_total amount deal_amount value deal_value total revenue",
    "technician_name": "technician technician_name tech assigned_to assigned_technician employee",
    "starts_at": "starts starts_at start start_time scheduled_start appointment_start",
    "ends_at": "ends ends_at end end_time scheduled_end appointment_end",
    "title": "title appointment visit job job_title",
    "status": "status",
}
SYNONYMS = {word: field for field, words in _ALIASES.items() for word in words.split()}
STAGE_WORDS = {
    "new": "new open lead new_lead",
    "contacted": (
        "contacted talked_to working qualified in_progress follow_up attempted_to_contact connected marketingqualifiedlead salesqualifiedlead subscriber"
    ),
    "quoted": "quoted quote_sent proposal proposal_sent estimate_sent opportunity open_deal",
    "won": "won closed_won customer booked sold",
    "lost": "lost closed_lost dead unqualified",
}
STAGE_LOOKUP = {word: stage for stage, words in STAGE_WORDS.items() for word in words.split()}

BYTE_CAP = 10_000_000
ROW_CAP = 5_000
PREVIEW_CAP = 20


def fields_for(target: str) -> frozenset[str]:
    if target == "leads":
        return LEAD_FIELDS
    if target == "appointments":
        return APPOINTMENT_FIELDS
    raise ValueError("unknown target")


def normalize_header(header: str) -> str:
    return "_".join("".join(ch if ch.isalnum() else " " for ch in header.lower()).split())


def suggest(headers: list[str], target: str) -> dict[str, str]:
    allowed = fields_for(target)
    mapping: dict[str, str] = {}
    for header in headers:
        field = SYNONYMS.get(normalize_header(header))
        if field in allowed and field not in mapping.values():
            mapping[header] = field
    return mapping


def guess_target(headers: list[str]) -> str:
    """Visits when the sheet names a technician and a start time; otherwise leads."""
    found = set(suggest(headers, "appointments").values())
    return "appointments" if {"technician_name", "starts_at"} <= found else "leads"


def stage_word(value: str) -> str:
    """A CRM's stage word in this app's five stages, or the text unchanged when it is not recognised."""
    key = normalize_header(value)
    return STAGE_LOOKUP.get(key, value)
