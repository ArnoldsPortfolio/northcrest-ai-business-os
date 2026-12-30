"""Fixed wording for every automatic booking text. Prices, coverage and advice never appear here."""

CONFIRM = "Hi{name}, you're booked for {when}. Prep: {prep} Reply STOP to opt out."
REMIND_48 = "Hi{name}, a reminder: your visit is in 2 days, {when}. Reply STOP to opt out."
REMIND_2 = "Hi{name}, a reminder: your visit is in about 2 hours, {when}. Reply STOP to opt out."
RELEASED = "Hi{name}, we could not reach you to confirm, so we released your time. Call us any time to rebook. Reply STOP to opt out."


def fill(template: str, name: str = "", when: str = "", prep: str = "") -> str:
    first = name.split()[0] if name.strip() else ""
    return template.format(name=f" {first}" if first else "", when=when, prep=prep)
