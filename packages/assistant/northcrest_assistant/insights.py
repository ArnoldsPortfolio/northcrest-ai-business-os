"""Read-only business insights. Plain rules over the owner's own records, so every line can be explained.

Customer messages are untrusted text. They are classified and shown, never followed as instructions.
"""

from datetime import date, datetime, timedelta

CATEGORY_WORDS: list[tuple[str, tuple[str, ...]]] = [
    ("complaint", ("complaint", "unhappy", "terrible", "refund", "angry", "not working again", "disappointed")),
    ("urgent", ("emergency", "urgent", "asap", "right now", "flooding", "no heat", "no power", "leak", "gas smell")),
    ("billing", ("invoice", "bill", "payment", "charge", "receipt", "paid")),
    ("scheduling", ("reschedule", "appointment", "book", "available", "tomorrow", "next week", "cancel")),
    ("quote", ("quote", "estimate", "how much", "price", "cost")),
]
PRIORITY = {"urgent": 1, "complaint": 1, "billing": 2, "quote": 2, "scheduling": 3, "general": 4}
REPLY_OPENERS = {
    "urgent": "Thanks for flagging this. We are treating it as urgent and will call you shortly.",
    "complaint": "I am sorry about this. I want to make it right and will look into it today.",
    "billing": "Thanks for reaching out about your invoice. I will check it and send you the details.",
    "quote": "Thanks for asking. I will put an estimate together and send it over.",
    "scheduling": "Happy to sort out the timing. Which day works best for you?",
    "general": "Thanks for your message. I will get back to you soon.",
}


def classify_message(body: str) -> str:
    text = body.lower()
    for category, words in CATEGORY_WORDS:
        if any(word in text for word in words):
            return category
    return "general"


def summarize(body: str, limit: int = 140) -> str:
    one_line = " ".join(body.split())
    return one_line if len(one_line) <= limit else one_line[: limit - 1].rstrip() + "…"


def triage(messages: list[dict]) -> list[dict]:
    """One row per inbound message with a category, a priority and a draft reply the owner reviews. Nothing is sent."""
    seen: set[tuple[str, str]] = set()
    rows = []
    for message in messages:
        body = str(message.get("body") or "")
        key = (str(message.get("contact_name") or ""), " ".join(body.lower().split()))
        if key in seen:
            continue  # the same customer sending the same text twice is one item
        seen.add(key)
        category = classify_message(body)
        name = str(message.get("contact_name") or "there")
        rows.append(
            {
                "id": str(message["id"]),
                "contact_name": str(message.get("contact_name") or "Unknown"),
                "channel": str(message.get("channel") or ""),
                "category": category,
                "priority": PRIORITY[category],
                "summary": summarize(body),
                "draft_reply": f"Hi {name.split()[0] if name != 'there' else 'there'}, {REPLY_OPENERS[category][0].lower() + REPLY_OPENERS[category][1:]}",
                "received_at": message.get("created_at"),
            }
        )
    return sorted(rows, key=lambda row: (row["priority"], str(row["received_at"])))


def days_late(due: date | None, today: date) -> int:
    return max((today - due).days, 0) if due else 0


def bucket(days: int) -> str:
    if days <= 0:
        return "current"
    if days <= 30:
        return "1-30"
    if days <= 60:
        return "31-60"
    return "60+"


def finance(invoices: list[dict], paid_30d: float, today: date) -> dict:
    """Overdue invoices with follow-up drafts, aging totals, and a plain cash picture."""
    aging = {"current": 0.0, "1-30": 0.0, "31-60": 0.0, "60+": 0.0}
    overdue = []
    for invoice in invoices:
        balance = float(invoice["balance_amount"])
        late = days_late(invoice.get("due_on"), today)
        aging[bucket(late)] += balance
        if late > 0:
            who = str(invoice.get("contact_name") or "there")
            overdue.append(
                {
                    "id": str(invoice["id"]),
                    "contact_name": who,
                    "balance": balance,
                    "days_late": late,
                    "follow_up": (
                        f"Hi {who.split()[0]}, a friendly reminder that ${balance:,.2f} is {late} days past due. Let me know if you have any questions."
                    ),
                }
            )
    overdue.sort(key=lambda row: -row["days_late"])
    owed = sum(aging.values())
    return {
        "owed": round(owed, 2),
        "paid_30d": round(paid_30d, 2),
        "aging": {key: round(value, 2) for key, value in aging.items()},
        "overdue": overdue,
    }


def sales(leads: list[dict], now: datetime) -> dict:
    """Open leads gone quiet, and strong leads nobody has touched."""
    quiet = []
    for lead in leads:
        idle = (now - lead["updated_at"]).days
        if idle >= 5:
            quiet.append(
                {
                    "id": str(lead["id"]),
                    "contact_name": str(lead.get("contact_name") or "Unknown"),
                    "problem": str(lead.get("problem") or ""),
                    "idle_days": idle,
                    "tier": lead.get("tier"),
                }
            )
    quiet.sort(key=lambda row: -row["idle_days"])
    fresh_a = [lead for lead in leads if lead.get("tier") == "A" and lead.get("status") == "new"]
    return {"open": len(leads), "quiet": quiet, "new_top_tier": len(fresh_a)}


def reputation(reviews: list[dict]) -> dict:
    rated = [int(row["private_rating"]) for row in reviews if row.get("private_rating") is not None]
    low = [row for row in reviews if row.get("private_rating") is not None and int(row["private_rating"]) <= 3]
    average = round(sum(rated) / len(rated), 1) if rated else None
    return {
        "count": len(reviews),
        "average": average,
        "needs_reply": [
            {
                "id": str(row["id"]),
                "contact_name": str(row.get("contact_name") or "Unknown"),
                "rating": int(row["private_rating"]),
                "status": row["status"],
                "draft_reply": _first(row.get("contact_name"))
                + ", thank you for telling us. I am sorry we missed the mark, and I would like to make it right. Can I call you today?",
            }
            for row in low
        ],
    }


def _first(name) -> str:
    text = str(name or "").strip()
    return f"Hi {text.split()[0]}" if text else "Hi there"


def review_requests(customers: list[dict]) -> list[dict]:
    """Paid customers who were never asked for a rating. Drafts only, with no link, for the owner to send."""
    return [
        {
            "contact_id": str(row["contact_id"]),
            "contact_name": str(row["contact_name"]),
            "draft": f"{_first(row['contact_name'])}, thanks for choosing us. On a scale of 1 to 5, how did we do? Reply with a number and any comments.",
        }
        for row in customers[:10]
    ]


def cash_flow(invoices: list[dict], vendors: list[dict], today: date) -> dict:
    """What should come in and go out over the next 30 days, from open invoices and active vendor costs. A plain estimate, not a promise."""
    horizon = today + timedelta(days=30)
    due_in = sum(float(row["balance_amount"]) for row in invoices if row.get("due_on") and row["due_on"] <= horizon)
    overdue = sum(float(row["balance_amount"]) for row in invoices if row.get("due_on") and row["due_on"] < today)
    no_date = sum(float(row["balance_amount"]) for row in invoices if not row.get("due_on"))
    out = sum(float(row.get("monthly_cost") or 0) for row in vendors if row.get("status") == "active")
    return {
        "expected_in": round(due_in, 2),
        "of_which_overdue": round(overdue, 2),
        "no_due_date": round(no_date, 2),
        "expected_out": round(out, 2),
        "net": round(due_in - out, 2),
    }


def reconcile(payments: list[dict], invoices: list[dict]) -> list[dict]:
    """Payments with no invoice, each with the open invoices of the same amount. One match is a suggestion; the owner applies it."""
    rows = []
    for payment in payments:
        amount = round(float(payment["amount"]), 2)
        matches = [
            {"invoice_id": str(inv["id"]), "contact_name": str(inv.get("contact_name") or "Unknown"), "balance": float(inv["balance_amount"])}
            for inv in invoices
            if round(float(inv["balance_amount"]), 2) == amount
        ]
        verdict = "exact" if len(matches) == 1 else ("ambiguous" if matches else "none")
        rows.append({"payment_id": str(payment["id"]), "amount": amount, "received_at": payment.get("created_at"), "confidence": verdict, "matches": matches})
    return rows


def vendor_watch(vendors: list[dict], today: date) -> dict:
    renewing = []
    for vendor in vendors:
        end = vendor.get("contract_end")
        if end and today <= end <= today + timedelta(days=60) and vendor.get("status") == "active":
            renewing.append(
                {
                    "id": str(vendor["id"]),
                    "name": vendor["name"],
                    "contract_end": end.isoformat(),
                    "days_left": (end - today).days,
                    "monthly_cost": float(vendor.get("monthly_cost") or 0),
                }
            )
    renewing.sort(key=lambda row: row["days_left"])
    monthly = sum(float(vendor.get("monthly_cost") or 0) for vendor in vendors if vendor.get("status") == "active")
    return {"renewing": renewing, "monthly_cost": round(monthly, 2)}


def recommendations(fin: dict, sal: dict, rep: dict, inbox: list[dict], vend: dict) -> list[dict]:
    """The few things worth the owner's attention now, strongest first. Each says why."""
    items: list[dict] = []
    urgent = [row for row in inbox if row["priority"] == 1]
    if urgent:
        items.append(
            {
                "key": "urgent_messages",
                "weight": 100,
                "title": f"{len(urgent)} urgent or unhappy message(s)",
                "why": "Customers wrote about an emergency or a complaint.",
                "href": "/inbox",
            }
        )
    if fin["overdue"]:
        late = sum(row["balance"] for row in fin["overdue"])
        items.append(
            {
                "key": "overdue_invoices",
                "weight": 90,
                "title": f"${late:,.0f} overdue across {len(fin['overdue'])} invoice(s)",
                "why": "Older balances are harder to collect.",
                "href": "/invoices",
            }
        )
    if rep["needs_reply"]:
        items.append(
            {
                "key": "low_reviews",
                "weight": 80,
                "title": f"{len(rep['needs_reply'])} low rating(s) to answer",
                "why": "A quick reply often wins the customer back.",
                "href": "/insights",
            }
        )
    if sal["quiet"]:
        items.append(
            {"key": "quiet_leads", "weight": 70, "title": f"{len(sal['quiet'])} lead(s) gone quiet", "why": "No activity for 5 or more days.", "href": "/sales"}
        )
    if vend["renewing"]:
        items.append(
            {
                "key": "renewals",
                "weight": 60,
                "title": f"{len(vend['renewing'])} contract(s) renew within 60 days",
                "why": "Decide before the renewal date, not after.",
                "href": "/vendors",
            }
        )
    return sorted(items, key=lambda item: -item["weight"])


def briefing(kind: str, recs: list[dict], meetings: list[str], tasks: list[str]) -> str:
    """Morning: what is ahead. Evening: what is left. Both are plain text the owner can read aloud."""
    lines = ["Good morning." if kind == "morning" else "Here is where the day ended."]
    lines.append(f"Meetings today: {', '.join(meetings)}." if meetings else "No meetings on the calendar today.")
    lines.append(f"Open tasks: {', '.join(tasks[:5])}." if tasks else "No open tasks.")
    if recs:
        lines.append("Needs you: " + "; ".join(item["title"] for item in recs[:3]) + ".")
    else:
        lines.append("Nothing needs you right now.")
    return " ".join(lines)


def build_picture(read, now: datetime) -> dict:
    """Everything the Insights page and the briefing job show, from one reader. `read` is any object with the reads used here."""
    today = now.date()
    inbox = triage(read.inbound_messages(60))
    fin = finance(read.open_invoices(), read.paid_since(now - timedelta(days=30)), today)
    sal = sales(read.open_leads(), now)
    rep = reputation(read.reviews())
    vend = vendor_watch(read.vendors(), today)
    invoices = read.open_invoices()
    unmatched = reconcile(read.unmatched_payments(), invoices)
    return {
        "inbox": inbox,
        "finance": {**fin, "cash_flow": cash_flow(invoices, read.vendors(), today), "unmatched": unmatched},
        "sales": sal,
        "reputation": {**rep, "requests": review_requests(read.unreviewed_customers())},
        "vendors": vend,
        "recommendations": recommendations(fin, sal, rep, inbox, vend),
    }
