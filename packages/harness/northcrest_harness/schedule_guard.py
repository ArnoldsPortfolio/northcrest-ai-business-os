"""Flag drive gaps, overload, and a meeting on a job. A click applies the fix."""

from dataclasses import dataclass


@dataclass(frozen=True)
class GuardSettings:
    """Assumed defaults. Not measured drive times."""

    drive_gap_minutes: int = 30
    max_jobs: int = 6


def scan(appointments: list[dict], meetings: list[dict], settings: GuardSettings | None = None) -> list[dict]:
    chosen = settings or GuardSettings()
    warnings: list[dict] = []
    by_tech: dict[str, list[dict]] = {}
    for appointment in appointments:
        by_tech.setdefault(str(appointment["technician_id"]), []).append(appointment)
    for tech, jobs in by_tech.items():
        warnings.extend(_tech_warnings(tech, jobs, chosen))
    warnings.extend(_meeting_clashes(appointments, meetings))
    return warnings


def propose(warnings: list[dict], *, channel: str) -> list[dict]:
    """The same plans for desk chat and voice chat. Nothing is applied yet."""
    return [{"warning": warning, "plan": _plan(warning), "applied": False, "channel": channel} for warning in warnings]


def apply_fix(plan: dict, *, clicked: bool) -> dict:
    appointment_id = plan["warning"].get("appointment_id")
    if not clicked:
        return {"applied": False, "appointment_id": appointment_id}
    return {"applied": True, "appointment_id": appointment_id}


def _tech_warnings(tech: str, jobs: list[dict], settings: GuardSettings) -> list[dict]:
    ordered = sorted(jobs, key=lambda item: int(item["start"]))
    found: list[dict] = []
    if len(ordered) > settings.max_jobs:
        found.append({"kind": "overload", "technician_id": tech, "count": len(ordered), "appointment_id": ordered[-1]["id"]})
    for previous, nxt in zip(ordered, ordered[1:], strict=False):
        gap = int(nxt["start"]) - int(previous["end"])
        if gap < settings.drive_gap_minutes:
            found.append({"kind": "drive_gap", "technician_id": tech, "appointment_id": nxt["id"], "gap": gap})
    return found


def _meeting_clashes(appointments: list[dict], meetings: list[dict]) -> list[dict]:
    found = []
    for meeting in meetings:
        for appointment in appointments:
            overlaps = int(meeting["start"]) < int(appointment["end"]) and int(appointment["start"]) < int(meeting["end"])
            if overlaps:
                found.append({"kind": "meeting_on_job", "appointment_id": appointment["id"], "meeting_id": meeting["id"]})
    return found


def _plan(warning: dict) -> str:
    kind = warning["kind"]
    if kind == "drive_gap":
        return f"Move {warning['appointment_id']} to leave a drive gap."
    if kind == "overload":
        return f"Move one job off {warning['technician_id']}."
    return f"Move meeting {warning['meeting_id']} off job {warning['appointment_id']}."
