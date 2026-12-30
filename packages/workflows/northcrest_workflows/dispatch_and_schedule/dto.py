"""UI-ready shapes for the dispatcher board. Plain dicts a React screen renders as is; nothing here touches storage."""

from datetime import datetime, timedelta

from northcrest_workflows.dispatch_and_schedule.scoring import GPS_MAX_AGE_SECONDS, GPS_MIN_CONFIDENCE, PRIORITY_ORDER, overlaps
from northcrest_workflows.dispatch_and_schedule.workflow import LATE_GRACE_MINUTES, SURGE_RATIO


def _t(value) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _card(job: dict) -> dict:
    return {
        "id": job["id"],
        "start": job["start"],
        "end": job["end"],
        "priority": job.get("priority", "P3"),
        "status": job.get("status", "scheduled"),
        "service": job.get("service", ""),
        "customer": (job.get("customer") or {}).get("name", ""),
        "paired_with": job.get("techs", [])[1:],
    }


def _weak(gps: dict) -> bool:
    return gps.get("confidence", 1) < GPS_MIN_CONFIDENCE or gps.get("age_seconds", 0) > GPS_MAX_AGE_SECONDS


def _lane(tech: dict, jobs: list[dict]) -> dict:
    mine = sorted((j for j in jobs if tech["id"] in j.get("techs", [j.get("tech")])), key=lambda j: j["start"])
    state = "off" if tech.get("off") or not tech.get("on_shift") else "on"
    return {
        "tech_id": tech["id"],
        "name": tech.get("name", ""),
        "level": tech.get("level", "tech"),
        "state": state,
        "gps_weak": _weak(tech.get("gps") or {}),
        "load": len(mine),
        "jobs": [_card(j) for j in mine],
    }


def _order(job: dict) -> tuple:
    return (PRIORITY_ORDER.get(job.get("priority", "P3"), 2), job["start"], job["id"])


def _late(job: dict, now: datetime) -> bool:
    return bool(job.get("tech")) and not job.get("checked_in") and job["status"] != "done" and now > _t(job["start"]) + timedelta(minutes=LATE_GRACE_MINUTES)


def _clash(lane: dict) -> bool:
    return any(overlaps(a, b) for i, a in enumerate(lane["jobs"]) for b in lane["jobs"][i + 1 :])


def board_view(techs: list[dict], jobs: list[dict], now: datetime) -> dict:
    """Lanes per technician, the unassigned queue (highest priority first), and alerts a dispatcher must see."""
    lanes = [_lane(t, jobs) for t in sorted(techs, key=lambda t: t["id"])]
    queue = sorted((j for j in jobs if not j.get("tech") and j.get("status") != "done"), key=_order)
    free = sum(1 for lane in lanes if lane["state"] == "on")
    alerts = [{"kind": "late", "job_id": j["id"]} for j in jobs if _late(j, now)]
    alerts += [{"kind": "unassigned_urgent", "job_id": j["id"]} for j in queue if j.get("priority") in ("P1", "P2")]
    alerts += [{"kind": "double_booked", "tech_id": lane["tech_id"]} for lane in lanes if _clash(lane)]
    return {"lanes": lanes, "queue": [_card(j) for j in queue], "alerts": alerts, "surge": len(queue) >= SURGE_RATIO * max(free, 1), "as_of": now.isoformat()}
