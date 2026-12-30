"""Technician scoring and the batch planner. Pure and deterministic: the same inputs always give the same answer, ties break on technician id.

Hard rules first (shift, skill, license, zone, equipment, declined, trainee supervision, double-booking), then a score:
nearer is better, a lighter day is better, a technician who knows the customer gets a bonus, senior levels get a small bonus, weak GPS is penalized.
"""

from datetime import datetime

LEVEL_BONUS = {"lead": 6, "tech": 3, "trainee": 0}
PRIORITY_ORDER = {"P1": 0, "P2": 1, "P3": 2, "P4": 3}
GPS_MIN_CONFIDENCE = 0.5
GPS_MAX_AGE_SECONDS = 600


def _t(value: str) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def low_gps(tech: dict) -> bool:
    gps = tech.get("gps") or {}
    return gps.get("confidence", 1) < GPS_MIN_CONFIDENCE or gps.get("age_seconds", 0) > GPS_MAX_AGE_SECONDS


def drive_minutes(a: str, b: str, matrix: dict | None = None) -> int:
    if a == b:
        return 10
    return int((matrix or {}).get(f"{a}>{b}", (matrix or {}).get(f"{b}>{a}", 30)))


def overlaps(job: dict, other: dict) -> bool:
    return _t(job["start"]) < _t(other["end"]) and _t(other["start"]) < _t(job["end"])


def conflicts(job: dict, tech: dict) -> list[dict]:
    return [j for j in tech.get("jobs", []) if j["id"] != job["id"] and overlaps(job, j)]


def _supervised(tech: dict, job: dict, by_id: dict) -> bool:
    boss = by_id.get(tech.get("supervisor", ""))
    return bool(job.get("trainee_ok") and boss and boss.get("on_shift") and not boss.get("off") and not conflicts(job, boss))


def reject_reason(job: dict, tech: dict, by_id: dict, exclude: tuple | list = ()) -> str:
    """Why this technician cannot take this job, or an empty string. `busy` is the one reason emergency displacement may override."""
    checks = (
        ("off_shift", not tech.get("on_shift") or tech.get("off")),
        ("declined", tech["id"] in exclude),
        ("skill", job.get("skill") not in tech.get("skills", [])),
        ("license", bool(job.get("license")) and job["license"] not in tech.get("licenses", [])),
        ("zone", job.get("zone") not in tech.get("zones", [])),
        ("equipment", bool(job.get("requires_equipment")) and job["requires_equipment"] not in tech.get("equipment", [])),
        ("trainee_unsupervised", tech.get("level") == "trainee" and not _supervised(tech, job, by_id)),
        ("busy", bool(conflicts(job, tech))),
    )
    return next((name for name, bad in checks if bad), "")


def score(job: dict, tech: dict, matrix: dict | None = None) -> float:
    where = (tech.get("gps") or {}).get("zone") or tech.get("zone", "")
    value = 100 - drive_minutes(where, job["zone"], matrix) - 4 * len(tech.get("jobs", []))
    value += 10 if job.get("customer_id") and job["customer_id"] in tech.get("known_customers", []) else 0
    value += LEVEL_BONUS.get(tech.get("level", "tech"), 3) - (15 if low_gps(tech) else 0)
    return float(value)


def rank(job: dict, techs: list[dict], matrix: dict | None = None, exclude: tuple | list = ()) -> tuple[list[dict], dict]:
    """(ranked candidates best first, {tech_id: reason} for everyone who cannot take it)."""
    by_id = {t["id"]: t for t in techs}
    ranked, rejected = [], {}
    for tech in sorted(techs, key=lambda t: t["id"]):
        why = reject_reason(job, tech, by_id, exclude)
        if why:
            rejected[tech["id"]] = why
            continue
        end = tech.get("shift_end")
        ranked.append(
            {
                "tech_id": tech["id"],
                "score": score(job, tech, matrix),
                "overtime": bool(end and _t(job["end"]) > _t(end)),
                "low_gps": low_gps(tech),
                "pair_with": tech.get("supervisor", "") if tech.get("level") == "trainee" else "",
            }
        )
    ranked.sort(key=lambda c: (-c["score"], c["tech_id"]))
    return ranked, rejected


def displacement(job: dict, techs: list[dict], matrix: dict | None = None) -> dict | None:
    """For a P1 nobody can take: the qualified technician whose only conflict is lower-priority jobs, nearest first, id breaks ties."""
    by_id, options = {t["id"]: t for t in techs}, []
    for tech in techs:
        if reject_reason(job, tech, by_id) != "busy":
            continue
        clash = conflicts(job, tech)
        if all(PRIORITY_ORDER[j.get("priority", "P3")] > PRIORITY_ORDER[job["priority"]] for j in clash):
            where = (tech.get("gps") or {}).get("zone") or tech.get("zone", "")
            worst = max(PRIORITY_ORDER[j.get("priority", "P3")] for j in clash)  # prefer bumping the least important work
            options.append((-worst, drive_minutes(where, job["zone"], matrix), tech["id"], [j["id"] for j in clash]))
    if not options:
        return None
    *_, tech_id, displaced = min(options)
    return {"tech_id": tech_id, "displaced": displaced}


def plan(jobs: list[dict], techs: list[dict], matrix: dict | None = None) -> dict:
    """Place many jobs at once (call-outs, truck breakdowns). Highest priority first, then earliest, then id. Returns {placed, unplaced}."""
    work = {t["id"]: {**t, "jobs": list(t.get("jobs", []))} for t in techs}
    placed, unplaced = {}, []
    for job in sorted(jobs, key=lambda j: (PRIORITY_ORDER.get(j.get("priority", "P3"), 2), j["start"], j["id"])):
        ranked, _ = rank(job, list(work.values()), matrix)
        pick = next((c for c in ranked if not c["overtime"]), None)
        if pick is None:
            unplaced.append(job["id"])
            continue
        placed[job["id"]] = pick["tech_id"]
        work[pick["tech_id"]]["jobs"].append({"id": job["id"], "start": job["start"], "end": job["end"], "priority": job.get("priority", "P3")})
    return {"placed": placed, "unplaced": unplaced}
