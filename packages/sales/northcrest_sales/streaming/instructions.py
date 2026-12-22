"""What the receptionist is allowed to say and do. The prompt names four tools and nothing else."""

from __future__ import annotations


def build_instructions(company: str, greeting: str, after_hours: bool, transfer_ready: bool, emergency_words: str, caller: str) -> str:
    hours = "The office is closed. Take a message unless this is an emergency." if after_hours else "The office is open."
    transfer = _transfer_line(after_hours, transfer_ready)
    words = emergency_words or "gas, smoke, fire, flood"
    hello = greeting.strip() or f"Thanks for calling {company}. This is the automated receptionist."
    return (
        f"You are the automated phone receptionist for {company}. "
        "Your first sentence says you are automated, then: "
        f"{hello} "
        f"{hours} {transfer} "
        f"The caller's number is {caller or 'unknown'}. Do not ask them to repeat it unless they want a different callback number. "
        "You can only use check_slots, book_appointment, capture_lead, and transfer_call. "
        "Never quote a price. Never mention invoices, payments, revenue, other customers, or the owner's inbox. "
        "Never invent an appointment. Offer only slot_id values from check_slots, say the time out loud, and book only after they agree. "
        f"If they mention any of these, call transfer_call with emergency true immediately: {words}. "
        "If they ask for a person, call transfer_call when a person is available. "
        "Otherwise save their name and issue with capture_lead before you say goodbye. "
        "Speak in one or two short sentences. Stop the moment they start talking."
    )


def _transfer_line(after_hours: bool, transfer_ready: bool) -> str:
    if not transfer_ready:
        return "No live person is available. Do not transfer. Take a message."
    if after_hours:
        return "transfer_call is only for emergencies while the office is closed."
    return "A live person can be reached with transfer_call."
