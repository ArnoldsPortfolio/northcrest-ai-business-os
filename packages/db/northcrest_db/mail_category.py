"""Plain keyword rules that suggest a category. A category you pick by hand always wins."""

import re

BUILT_IN = ["Customers", "Vendors", "Billing", "Sales", "Internal operations", "General correspondence"]

_RULES = [
    ("Billing", re.compile(r"\b(invoice|payment|refund|receipt|statement|past due|overdue balance|charge[ds]?|billing)\b", re.I)),
    ("Vendors", re.compile(r"\b(delivery|shipment|shipping|supplier|purchase order|parts order|your order|filter order|backorder)\b", re.I)),
    ("Sales", re.compile(r"\b(quote|estimate|proposal|pricing|referral|referred|new construction|compare vendors|interested in)\b", re.I)),
    ("Customers", re.compile(r"\b(repair|leak(ing)?|visit|appointment|maintenance|technician|service call|installed?|not working|thermostat|cooler)\b", re.I)),
]


def _domain(address: str) -> str:
    return address.rsplit("@", 1)[-1].strip().lower()


def suggest_category(subject: str, body: str, contact_email: str, account_address: str) -> str:
    """The best-fitting built-in category. Mail from your own domain is internal."""
    if _domain(contact_email) == _domain(account_address):
        return "Internal operations"
    text = f"{subject}\n{body}"
    for name, pattern in _RULES:
        if pattern.search(text):
            return name
    return "General correspondence"


def suggested_reply(contact_name: str, subject: str, priority: str, sender: str) -> str:
    """A short editable starting point. It acknowledges the message and promises nothing specific."""
    first = (contact_name or "there").split()[0]
    if priority == "urgent":
        line = "Thanks for letting us know. We understand this is urgent and are looking at it right now. We will call or write back shortly with next steps."
    else:
        line = "Thanks for your message. We have it and will get back to you with an answer soon."
    return f'Hi {first},\n\nRe: "{subject}"\n\n{line}\n\nThanks,\n{sender}'
