"""UI-ready shapes for the booking desk. Plain dicts a React screen can render as is; nothing here touches storage."""

STATUS_LABEL = {
    "running": "Working",
    "waiting": "Waiting",
    "paused": "Paused",
    "succeeded": "Booked or closed",
    "failed": "Needs attention",
    "rejected": "Declined",
}
GATES = ("booking_gate", "surcharge_gate", "fee_gate", "bump_gate", "scope_gate", "permit_gate", "cancel_fee_gate", "batch_gate")


def booking_card(run: dict, steps: dict[str, dict], approvals: list[dict], tasks: list[dict]) -> dict:
    """One card per booking: who, what, the priority, the held slot, what is waiting on whom."""
    pay = run.get("payload") or {}
    out = {key: (row or {}).get("output") or {} for key, row in steps.items()}
    triage, slot = out.get("triage", {}), out.get("propose_slots", {}).get("slot") or {}
    return {
        "run_id": run["id"],
        "status": run["status"],
        "status_label": STATUS_LABEL.get(run["status"], run["status"]),
        "customer": {"name": pay.get("name", ""), "phone": pay.get("phone", ""), "address": pay.get("address", "")},
        "service": pay.get("service", ""),
        "priority": triage.get("priority", ""),
        "flags": triage.get("flags", []),
        "slot": {"id": slot.get("id", ""), "start": slot.get("start", ""), "tech": slot.get("tech", "")} if slot else None,
        "hold_expires_at": out.get("hold", {}).get("expires_at", ""),
        "waiting_on": [
            {"kind": "approval", "step": a["step_key"], "roles": list(a["approvers"]), "expires_at": str(a["expires_at"])}
            for a in approvals
            if a["status"] == "pending"
        ]
        + [
            {"kind": "task", "step": t["step_key"], "role": t["assigned_role"], "due": str(t.get("sla_due_at") or "")}
            for t in tasks
            if t.get("status") != "done"
        ],
    }


def reschedule_proposal(items: list[dict]) -> dict:
    """The one list a person approves when many visits move at once (storms, a sick crew)."""
    return {"count": len(items), "moves": [{"job_id": i["job_id"], "from": i["from"], "to": i["to"]} for i in items]}
