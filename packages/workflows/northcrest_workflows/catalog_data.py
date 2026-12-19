"""Catalog metadata copied from the F1–F23 diagram specs.

Ports and handoffs are the diagram labels. F1 is the only runnable node.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class CatalogMeta:
    id: str
    name: str
    department: str
    ports: tuple[str, ...]
    handoffs: tuple[str, ...]
    summary: str


CATALOG: tuple[CatalogMeta, ...] = (
    CatalogMeta(
        "F1",
        "Lead capture and routing",
        "Marketing",
        (
            "ConsentPort",
            "CrmPort",
            "LeadSourcePort",
            "NotifyPort",
            "TenancyPort",
        ),
        (
            "F2",
            "F3",
            "F4",
        ),
        "Every lead source ends in one tenant-scoped lead record. Owner agents: Intake, CRM Sync. Next: F2 text leads, F3 calls, F4 scoring.",
    ),
    CatalogMeta(
        "F2",
        "Speed-to-lead (text and email leads)",
        "Sales",
        (
            "EmailPort",
            "KnowledgePort",
            "SchedulerPort",
            "SmsPort",
        ),
        (
            "F4",
            "F22",
        ),
        "Goal: first reply inside 60 seconds, no model call in the request path. Agents: Intake, Follow-up. Emergency keywords jump to F22.",
    ),
    CatalogMeta(
        "F3",
        "Inbound call handling (voice)",
        "Product & Service",
        (
            "CrmPort",
            "GeoPort",
            "KnowledgePort",
            "TelephonyPort",
            "TenancyPort",
        ),
        (
            "F4",
            "F5",
            "F9",
            "F22",
        ),
        "Voice layer: OpenAI Agents SDK realtime agent, Chat-Supervisor pattern, delegating to the LangGraph brain. Call summary is written at hang-up (see F21).",
    ),
    CatalogMeta(
        "F4",
        "Qualification and scoring",
        "Sales",
        (
            "CrmPort",
            "EmailPort",
            "GeoPort",
            "NotifyPort",
            "SmsPort",
        ),
        (
            "F5",
            "F13",
        ),
        "Qualification Agent scores 0-100 with named factors; rules live in core-domain, not in the prompt. Tier A ≥ 70, tier B ≥ 40, tier C below.",
    ),
    CatalogMeta(
        "F5",
        "Booking and scheduling",
        "Operations",
        (
            "CalendarPort",
            "FieldPort",
            "SchedulerPort",
            "SmsPort",
        ),
        (
            "F6",
            "F23",
        ),
        "Scheduling Agent holds a slot under a database lock so double booking cannot happen. Calendar writes go through the outbox with retries.",
    ),
    CatalogMeta(
        "F6",
        "Reminders and no-show",
        "Operations",
        (
            "CalendarPort",
            "SchedulerPort",
            "SmsPort",
            "TelephonyPort",
        ),
        (
            "F5",
            "F9",
            "F13",
        ),
        "Follow-up Agent runs the timeline T-24h, T-2h, T+15m. Customer replies are parsed as confirm, reschedule or cancel.",
    ),
    CatalogMeta(
        "F7",
        "Quote build and approval",
        "Sales",
        (
            "CatalogPort",
            "CrmPort",
            "DocPort",
            "FieldPort",
            "NotifyPort",
        ),
        (
            "F8",
            "F13",
        ),
        "Quoting Agent chooses catalog SKUs and quantities only; the server prices them. Nothing reaches the customer without passing guardrails and the approval threshold.",
    ),
    CatalogMeta(
        "F8",
        "Quote delivery, acceptance, deposit",
        "Sales",
        (
            "CrmPort",
            "DocPort",
            "PaymentsPort",
            "SmsPort",
        ),
        (
            "F7",
            "F9",
            "F13",
            "F22",
        ),
        "Follow-up Agent chases the quote; Payments Agent creates the deposit link. Three failed payments go to a human (F22).",
    ),
    CatalogMeta(
        "F9",
        "Job dispatch and scheduling",
        "Operations",
        (
            "CalendarPort",
            "FieldPort",
            "NotifyPort",
            "SmsPort",
        ),
        (
            "F5",
            "F10",
        ),
        "Scheduling Agent matches technician skills, area and window; Ops manager handles parts and exceptions. Emergencies preempt the lowest-priority slot.",
    ),
    CatalogMeta(
        "F10",
        "Job completion and invoice",
        "Operations",
        (
            "AccountingPort",
            "CatalogPort",
            "FieldPort",
            "PaymentsPort",
        ),
        (
            "F11",
            "F12",
        ),
        "Technician closes the job in the field app; Payments Agent generates the invoice with the deposit credited. Change orders need customer approval.",
    ),
    CatalogMeta(
        "F11",
        "Payment and collections (dunning)",
        "Finance",
        (
            "AccountingPort",
            "EmailPort",
            "NotifyPort",
            "PaymentsPort",
            "SmsPort",
            "TelephonyPort",
        ),
        (
            "F12",
            "F22",
        ),
        "Payments Agent runs the ladder: retry failed cards, reminders day 3 and 7, final notice day 14. Disputes and write-offs go to the owner.",
    ),
    CatalogMeta(
        "F12",
        "Review request and recovery",
        "Marketing",
        (
            "CrmPort",
            "EmailPort",
            "NotifyPort",
            "ReviewPort",
            "SmsPort",
        ),
        (
            "F14",
            "F22",
        ),
        "Reviews Agent asks privately first. Good ratings get the public review link; low ratings go to the owner for private recovery, never to a public site.",
    ),
    CatalogMeta(
        "F13",
        "Upsell, maintenance plan, recall and win-back",
        "Product & Service",
        (
            "CrmPort",
            "NotifyPort",
            "PaymentsPort",
            "SchedulerPort",
            "SmsPort",
        ),
        (
            "F5",
            "F6",
            "F14",
        ),
        "Follow-up Agent owns the recurring revenue loop. Recall scan runs daily; consent is re-checked before every message (F19).",
    ),
    CatalogMeta(
        "F14",
        "Referral loop",
        "Marketing",
        (
            "CrmPort",
            "PaymentsPort",
            "SmsPort",
        ),
        ("F1",),
        "Closes the customer journey: happy customer, referral lead into F1, reward when the referred job is paid.",
    ),
    CatalogMeta(
        "F15",
        "Marketing campaign loop",
        "Marketing",
        (
            "AdsPort",
            "AnalyticsPort",
            "NotifyPort",
            "SocialPort",
        ),
        ("F1",),
        "Owner picks the offer; the Campaign Agent (phase 2) drafts and launches; the Manager Summary Agent closes the loop with attribution.",
    ),
    CatalogMeta(
        "F16",
        "Finance back office: books, payroll, tax reminders",
        "Finance",
        (
            "AccountingPort",
            "FieldPort",
            "NotifyPort",
            "PayrollPort",
        ),
        (
            "F22",
            "F23",
        ),
        "Three lanes. Bookkeeper and payroll provider are humans or vendors; agents prepare, reconcile and remind. Nothing is filed or paid without a human yes.",
    ),
    CatalogMeta(
        "F17",
        "HR: hiring, onboarding, training, roster",
        "Human Resources",
        (
            "ATSPort",
            "DocPort",
            "EmailPort",
            "FieldPort",
            "KnowledgePort",
            "NotifyPort",
        ),
        (),
        "HR lead and Ops manager own the decisions; the HR Agent (phase 2) drafts posts, screens and checklists. Roster and skills feed the Scheduling Agent.",
    ),
    CatalogMeta(
        "F18",
        "IT: onboard a new client business (tenant)",
        "Information Technology",
        (
            "CatalogPort",
            "KnowledgePort",
            "NotifyPort",
            "TelephonyPort",
            "TenancyPort",
            "adapters",
            "packages/evals",
            "packages/verticals",
        ),
        ("F23",),
        "Platform engineer runs this checklist for every new client. Go-live is blocked until the isolation test and test calls pass.",
    ),
    CatalogMeta(
        "F19",
        "Legal and compliance: consent, quiet hours, call recording",
        "Legal & Compliance",
        (
            "ConsentPort",
            "SchedulerPort",
            "SmsPort",
            "TelephonyPort",
        ),
        ("F20",),
        "Every outbound send or call passes this gate first. Policy text is set by the owner and reviewed by counsel; the agent only enforces the flags.",
    ),
    CatalogMeta(
        "F20",
        "Legal and compliance: data deletion or export request",
        "Legal & Compliance",
        (
            "AuditPort",
            "EmailPort",
            "StoragePort",
            "TenancyPort",
            "TracePort",
        ),
        ("F22",),
        "30-day clock starts at intake. Identity is verified first; legal or tax holds limit what is deleted; every step is audit-logged without personal data.",
    ),
    CatalogMeta(
        "F21",
        "Owner daily and weekly reporting",
        "Operations",
        (
            "AnalyticsPort",
            "CrmPort",
            "EmailPort",
            "NotifyPort",
        ),
        ("F22",),
        "Manager Summary Agent builds a 10-line digest and watches for exceptions that cannot wait for tomorrow.",
    ),
    CatalogMeta(
        "F22",
        "Human escalation and handoff",
        "Operations",
        (
            "CrmPort",
            "NotifyPort",
            "TelephonyPort",
        ),
        (),
        "Cross-cutting. Any flow can jump here. Escalation Agent flips handoff_state so the AI stops replying, and always leaves a task with an SLA clock.",
    ),
    CatalogMeta(
        "F23",
        "Error handling, retry and dead-letter",
        "Information Technology",
        (
            "KnowledgePort",
            "NotifyPort",
            "SchedulerPort",
            "StoragePort",
            "TracePort",
        ),
        ("F22",),
        "Shared by every flow. Supervisor classifies the failure; the worker retries with idempotency keys; customer-facing failures escalate to a human (F22).",
    ),
)
