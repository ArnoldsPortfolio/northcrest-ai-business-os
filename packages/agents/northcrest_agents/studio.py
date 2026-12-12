"""High-level map of agents, flows, and handoffs for Flow Studio."""

from dataclasses import dataclass


@dataclass(frozen=True)
class StudioNode:
    id: str
    label: str
    kind: str
    sector: str
    detail: str


SECTORS = ("Marketing", "Sales", "Operations", "Finance", "Customer Service")

NODES: tuple[StudioNode, ...] = (
    StudioNode("agent-intake", "Intake", "agent", "Marketing", "Captures the lead and confirms each slot."),
    StudioNode("f1", "F1 Lead capture", "flow", "Marketing", "Every source becomes one tenant-scoped lead."),
    StudioNode("f2", "F2 Speed-to-lead", "flow", "Marketing", "First reply is queued. No model call on the webhook."),
    StudioNode("agent-voice", "Voice receptionist", "agent", "Customer Service", "Speaks. Delegates decisions. No database."),
    StudioNode("f3", "F3 Inbound call", "flow", "Customer Service", "Greeting, disclosure when configured, slot capture."),
    StudioNode("agent-qualification", "Qualification", "agent", "Sales", "Scores 0–100 from named factors."),
    StudioNode("f4", "F4 Qualification", "flow", "Sales", "Tier A, B, or C from the tenant thresholds."),
    StudioNode("agent-quoting", "Quoting", "agent", "Sales", "Picks SKU and quantity. The server prices."),
    StudioNode("f7", "F7 Quote", "flow", "Sales", "Margin floor and owner approval."),
    StudioNode("f8", "F8 Deposit", "flow", "Sales", "Delivery, acceptance, payment link."),
    StudioNode("agent-scheduling", "Scheduling", "agent", "Operations", "Holds a slot under the database constraint."),
    StudioNode("f5", "F5 Booking", "flow", "Operations", "Three slots, one hold, no double book."),
    StudioNode("f6", "F6 Reminders", "flow", "Operations", "T-24h, T-2h, no-show."),
    StudioNode("f9", "F9 Dispatch", "flow", "Operations", "Match a technician. Emergencies preempt."),
    StudioNode("agent-payments", "Payments", "agent", "Finance", "Links and invoices. No card numbers."),
    StudioNode("f10", "F10 Invoice", "flow", "Finance", "Deposit credited. Balance due continues."),
    StudioNode("f11", "F11 Collections", "flow", "Finance", "Retries, then the owner."),
    StudioNode("agent-summary", "Manager summary", "agent", "Finance", "Ten-line digest."),
    StudioNode("f21", "F21 Digest", "flow", "Finance", "Nightly and Monday reports."),
    StudioNode("agent-followup", "Follow-up", "agent", "Customer Service", "Templates, reminders, consent gate."),
    StudioNode("agent-reviews", "Reviews", "agent", "Customer Service", "Private rating first."),
    StudioNode("f12", "F12 Reviews", "flow", "Customer Service", "Low ratings stay private."),
    StudioNode("f13", "F13 Recall", "flow", "Customer Service", "Plans and win-back."),
    StudioNode("f14", "F14 Referral", "flow", "Marketing", "Happy customer, then a new lead."),
    StudioNode("agent-escalation", "Escalation", "agent", "Operations", "Stops the agents and opens a task."),
    StudioNode("f22", "F22 Human", "flow", "Operations", "Handoff state flips to human."),
    StudioNode("f19", "F19 Consent", "flow", "Customer Service", "Every outbound send passes this gate."),
    StudioNode("f23", "F23 Errors", "flow", "Operations", "Retry, then dead-letter."),
    StudioNode("db", "Postgres", "data", "Finance", "System of record. RLS. Numeric money."),
)

EDGES: tuple[tuple[str, str, str], ...] = (
    ("f1", "f2", "text lead"),
    ("f1", "f3", "live call"),
    ("f2", "f4", "reply"),
    ("f3", "f4", "new request"),
    ("f3", "f22", "emergency"),
    ("f4", "f5", "tier A/B"),
    ("f5", "f6", "booked"),
    ("f6", "f9", "confirmed"),
    ("f7", "f8", "approved"),
    ("f8", "f9", "deposit"),
    ("f9", "f10", "complete"),
    ("f10", "f11", "balance"),
    ("f11", "f12", "paid"),
    ("f12", "f14", "happy"),
    ("f19", "db", "consent row"),
    ("f1", "db", "lead row"),
    ("f5", "db", "appointment"),
    ("f8", "db", "payment"),
    ("agent-intake", "f1", "owns"),
    ("agent-voice", "f3", "owns"),
    ("agent-qualification", "f4", "owns"),
    ("agent-quoting", "f7", "owns"),
    ("agent-scheduling", "f5", "owns"),
    ("agent-payments", "f10", "owns"),
    ("agent-followup", "f2", "owns"),
    ("agent-reviews", "f12", "owns"),
    ("agent-escalation", "f22", "owns"),
    ("agent-summary", "f21", "owns"),
)


def studio_payload() -> dict:
    return {
        "sectors": list(SECTORS),
        "nodes": [node.__dict__ for node in NODES],
        "edges": [{"source": src, "target": dst, "label": label} for src, dst, label in EDGES],
    }
