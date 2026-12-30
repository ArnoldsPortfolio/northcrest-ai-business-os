"""Priority, skills and automation rules for booking. Pure functions, no I/O.

P1 is a safety hazard, P2 is same-day loss of heating, cooling or water, P3 is routine repair, P4 is maintenance. Only P3 and P4 jobs on the
whitelist, with no flags, are ever booked without a person approving.
"""

from northcrest_governance.threats import has_emergency

from northcrest_workflows.lead_response.rules import emergency_reason

AUTO_WHITELIST = ("tune_up", "filter_change", "thermostat_swap", "drain_cleaning", "water_heater_flush")
SKILLS = {
    "tune_up": "hvac",
    "filter_change": "hvac",
    "thermostat_swap": "hvac",
    "furnace_repair": "hvac",
    "ac_repair": "hvac",
    "drain_cleaning": "plumbing",
    "water_heater_flush": "plumbing",
    "leak_repair": "plumbing",
    "gas_line": "plumbing",
    "panel_upgrade": "electrical",
}
LICENSES = {"gas_line": "gas", "panel_upgrade": "electrical", "water_heater_install": "plumbing"}
PERMIT_JOBS = ("gas_line", "panel_upgrade", "water_heater_install", "furnace_install")
PREP = {
    "tune_up": "Please clear 3 feet around the unit and secure pets.",
    "filter_change": "Have the old filter size handy if you know it.",
    "drain_cleaning": "Clear the area under the sink or around the drain.",
    "default": "Make sure an adult 18 or older can let us in.",
}
MAX_ATTEMPTS = 3
HOLD_SECONDS = 24 * 3600
_SAME_DAY_WORDS = ("no heat", "no cool", "no ac", "no hot water", "not cooling", "heat is out", "today", "asap")


def priority(job: str, text: str, same_day_ok: bool = True) -> str:
    """P1 to P4. Safety words always win; a person is paged for P1 and nothing is advised."""
    if emergency_reason(text) or has_emergency((text or "").lower()):
        return "P1"
    low = (text or "").lower()
    if any(word in low for word in _SAME_DAY_WORDS) and same_day_ok:
        return "P2"
    return "P4" if job in ("tune_up", "filter_change", "water_heater_flush") else "P3"


def skill_for(job: str) -> str:
    return SKILLS.get(job, "")


def license_for(job: str) -> str:
    return LICENSES.get(job, "")


def flags(p: dict, prio: str) -> list[str]:
    """Anything on this list means a person looks before the booking is final."""
    checks = (
        ("authorization_needed", p.get("requester_role") in ("tenant", "landlord", "property_manager")),
        ("commercial", bool(p.get("commercial"))),
        ("multi_unit", int(p.get("units") or 1) > 1),
        ("permit", bool(p.get("permit_required")) or p.get("service") in PERMIT_JOBS),
        ("minor_on_site", bool(p.get("minor_only_on_site"))),
        ("not_whitelisted", p.get("service") not in AUTO_WHITELIST),
        ("specific_tech", bool(p.get("preferred_tech"))),
        ("needs_review_priority", prio in ("P1", "P2")),
    )
    return [name for name, on in checks if on]


def needs_access_notes(p: dict) -> bool:
    return bool(p.get("gated_community") or p.get("ambiguous_address")) and not str(p.get("access_notes") or "").strip()
