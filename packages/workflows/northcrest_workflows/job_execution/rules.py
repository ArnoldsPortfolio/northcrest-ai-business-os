"""Pure rules for job execution: checklists by trade and job type, likely parts from a symptom, what blocks closing a job, and the customer report.

Nothing here decides a diagnosis, a safety verdict, a red tag or a code sign-off. Those stay with people.
"""

CHANGE_ORDER_THRESHOLD = 250
CALLBACK_DAYS = 30
CHECKLISTS = {
    ("hvac", "tune_up"): ("filter checked", "coils inspected", "drain line clear", "electrical connections tight", "thermostat tested"),
    ("hvac", "repair"): ("symptom reproduced", "cause recorded by technician", "repair completed", "system tested running"),
    ("plumbing", "drain_cleaning"): ("drain cleared", "flow tested", "area cleaned"),
    ("plumbing", "repair"): ("leak source recorded by technician", "repair completed", "pressure tested"),
}
DEFAULT_CHECKLIST = ("work completed", "area cleaned", "customer walked through the work")
SYMPTOM_PARTS = {
    "no heat": ("igniter", "flame sensor", "control board"),
    "no cool": ("capacitor", "contactor", "refrigerant"),
    "not cooling": ("capacitor", "contactor", "refrigerant"),
    "leak": ("supply line", "shutoff valve", "washer kit"),
    "clog": ("drain snake bit",),
    "noise": ("blower motor", "belt"),
}
BASE_PHOTOS = ("before", "after")
INTERNAL_MARK = "[internal]"
REFRIGERANT_CERT = "epa608"


def checklist_for(trade: str, job_type: str) -> tuple[str, ...]:
    return CHECKLISTS.get((trade, job_type), DEFAULT_CHECKLIST)


def likely_parts(symptom: str) -> list[str]:
    low = (symptom or "").lower()
    found: list[str] = []
    for words, parts in SYMPTOM_PARTS.items():
        if words in low:
            found += [p for p in parts if p not in found]
    return found


def missing_for_close(job: dict) -> list[str]:
    """Everything that stops a job from being closed. Empty means it may close."""
    checklist = job.get("checklist", {})
    required = checklist_for(job.get("trade", ""), job.get("job_type", ""))
    photos = job.get("photos", {})
    needed = BASE_PHOTOS + (("data_plate",) if job.get("equipment") else ())
    missing = [f"photo:{kind}" for kind in needed if not photos.get(kind)]
    missing += [f"checklist:{item}" for item in required if not checklist.get(item)]
    missing += ["signature:completion"] if not job.get("signatures", {}).get("completion") else []
    missing += ["hazard_open"] if job.get("hazard_open") else []
    missing += ["permit_not_approved"] if job.get("permit_required") and not job.get("permit_ok") else []
    missing += ["refrigerant_log"] if job.get("refrigerant_work") and not job.get("refrigerant_logged") else []
    missing += ["parts_not_recorded"] if job.get("parts_expected") and not job.get("parts_used") else []
    return missing


def summarize_notes(notes: list[dict]) -> str:
    """A customer-readable draft from the technician's notes. Internal notes and anything marked internal are left out. A person confirms it."""
    lines = [n["text"].strip() for n in notes if n.get("text") and not n.get("internal") and INTERNAL_MARK not in n["text"].lower()]
    if not lines:
        return "The visit is complete. Your technician will review the details with you."
    return "Here is what we did today: " + " ".join(line if line.endswith((".", "!", "?")) else line + "." for line in lines)
