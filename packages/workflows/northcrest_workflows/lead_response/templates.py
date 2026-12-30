"""Every automatic text this workflow may send. Fixed wording: no prices, arrival times, coverage, balances, or advice."""

EMERGENCY = "We're alerting our on-call team now. If you smell gas or feel unsafe, leave the home and call 911/your gas utility."
TEXT_BACK = "Hi{name}, sorry we missed you. We got your request and a team member will call you back shortly. Reply STOP to opt out."
AFTER_HOURS = "Hi{name}, thanks for reaching out after hours. We got your request and will call you when we open. Reply STOP to opt out."
DECLINE = "Thanks for reaching out. We are not able to help with this request. Reply STOP to opt out."
DECLINE_REFERRAL = "Thanks for reaching out. We are not able to help with this request. You could try {partners}. Reply STOP to opt out."


def fill(template: str, name: str = "", partners: str = "") -> str:
    first = name.split()[0] if name.strip() else ""
    return template.format(name=f" {first}" if first else "", partners=partners)
