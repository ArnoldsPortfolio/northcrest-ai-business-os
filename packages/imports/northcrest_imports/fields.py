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
APPOINTMENT_FIELDS = frozenset(
    {"technician_name", "starts_at", "ends_at", "title", "phone", "email", "status"}
)
STAGES = frozenset({"new", "contacted", "quoted", "won", "lost"})
VISIT_STATUSES = frozenset({"held", "booked", "in_progress", "done", "cancelled", "no_show"})
CLAIM_HEADERS = frozenset({"consent", "opt_in", "opt-in", "sms", "email_opt_in"})
SYNONYMS = {
    "name": "full_name",
    "full_name": "full_name",
    "customer": "full_name",
    "phone": "phone",
    "mobile": "phone",
    "email": "email",
    "source": "source",
    "campaign": "campaign",
    "problem": "problem",
    "notes": "problem",
    "postal_code": "postal_code",
    "zip": "postal_code",
    "budget": "budget_amount",
    "budget_amount": "budget_amount",
    "external_id": "external_id",
    "stage": "stage",
    "lost_reason": "lost_reason",
    "quote_total": "quote_total",
    "amount": "quote_total",
    "technician": "technician_name",
    "technician_name": "technician_name",
    "starts": "starts_at",
    "starts_at": "starts_at",
    "ends": "ends_at",
    "ends_at": "ends_at",
    "title": "title",
    "status": "status",
}

BYTE_CAP = 2_000_000
ROW_CAP = 1_000
PREVIEW_CAP = 20


def fields_for(target: str) -> frozenset[str]:
    if target == "leads":
        return LEAD_FIELDS
    if target == "appointments":
        return APPOINTMENT_FIELDS
    raise ValueError("unknown target")


def suggest(headers: list[str], target: str) -> dict[str, str]:
    allowed = fields_for(target)
    mapping: dict[str, str] = {}
    for header in headers:
        field = SYNONYMS.get(header.strip().lower())
        if field in allowed and field not in mapping.values():
            mapping[header] = field
    return mapping
