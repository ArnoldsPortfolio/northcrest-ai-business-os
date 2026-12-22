"""Fictional company facts for the benchmark. Tools return these, never a guess."""

from __future__ import annotations

from northcrest_sales.receptionist.fakes import FakeAvailability, FakeBooking, FakeTransfer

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

_AVAILABILITY = FakeAvailability()
_BOOKING = FakeBooking(enabled=False)
_TRANSFER = FakeTransfer(answered=True)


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
    if name == "get_availability":
        return _AVAILABILITY.get_availability(
            str(args.get("job_type") or ""),
            str(args.get("address") or ""),
            str(args.get("earliest_date") or ""),
        )
    if name == "book_appointment":
        details = {
            "caller_name": str(args.get("caller_name") or ""),
            "callback_phone": str(args.get("callback_phone") or ""),
            "street_address": str(args.get("street_address") or ""),
        }
        return _BOOKING.book_appointment(str(args.get("slot_id") or ""), details, str(args.get("problem") or ""))
    if name == "transfer_to_human":
        return _TRANSFER.transfer_to_human(str(args.get("reason") or ""), str(args.get("summary") or ""))
    if name == "take_message":
        return _TRANSFER.take_message(
            str(args.get("reason") or ""),
            str(args.get("summary") or ""),
            str(args.get("callback_number") or ""),
        )
    return {"ok": False, "status": "unknown", "found": False}
