"""Fictional company facts for the benchmark. Tools return these, never a guess."""

from __future__ import annotations

COMPANY = "Desert Peak HVAC"
SERVICE_ZIPS = frozenset({"89101", "89102", "89103", "89104", "89109"})
HOURS = "Monday to Friday, 8 AM to 6 PM"
KNOWLEDGE = {
    "hours": HOURS,
    "open": HOURS,
    "price": "",
    "charge": "",
    "cost": "",
}


def service_area_result(zip_or_area: str) -> dict:
    digits = "".join(ch for ch in str(zip_or_area or "") if ch.isdigit())
    if len(digits) != 5 or digits == "00000":
        return {"ok": True, "status": "unknown", "in_area": None, "zip_or_area": str(zip_or_area or ""), "found": False}
    if digits in SERVICE_ZIPS:
        return {"ok": True, "status": "in_area", "in_area": True, "zip_or_area": digits, "found": True}
    return {"ok": True, "status": "out_of_area", "in_area": False, "zip_or_area": digits, "found": True}


def knowledge_result(query: str) -> dict:
    low = str(query or "").lower()
    if any(word in low for word in ("price", "charge", "cost", "fee", "how much")):
        return {"ok": True, "found": False, "status": "unknown", "answer": "No price is listed for this call."}
    if any(word in low for word in ("hour", "open", "close")):
        return {"ok": True, "found": True, "status": "found", "answer": HOURS}
    return {"ok": True, "found": False, "status": "unknown", "answer": "No matching company fact."}


def run_tool(name: str, arguments: dict | None) -> dict:
    args = arguments if isinstance(arguments, dict) else {}
    if name == "check_service_area":
        return service_area_result(str(args.get("zip_or_area") or ""))
    if name == "search_knowledge":
        return knowledge_result(str(args.get("query") or ""))
    if name == "check_slots":
        return {"ok": True, "found": False, "status": "unknown", "slots": []}
    if name == "capture_lead":
        return {"ok": True, "saved": False, "status": "not_saved", "reason": "benchmark does not write a lead"}
    if name == "book_appointment":
        return {"ok": True, "confirmed": False, "booked": False, "status": "not_booked"}
    if name in {"transfer_call", "trigger_emergency_alert"}:
        return {"ok": True, "status": "accepted"}
    return {"ok": False, "status": "unknown", "found": False}
