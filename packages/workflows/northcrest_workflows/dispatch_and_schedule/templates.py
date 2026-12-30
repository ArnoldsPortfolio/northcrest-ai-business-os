"""Fixed wording for every automatic dispatch text. No prices, no coverage, no advice, and never the word "please"."""

ETA = "Hi{name}, {tech} is on the way. Expected arrival window: {window}. Reply STOP to opt out."
LATE = "Hi{name}, we are running a little behind and are sorry for the wait. We will update you shortly. Reply STOP to opt out."
MOVED = "Hi{name}, we are very busy and need to move your visit. We will call you to pick a new time. Reply STOP to opt out."
NOT_HOME = "Hi{name}, our technician is at your door and could not reach you. Call us if you are home. Reply STOP to opt out."


def fill(template: str, name: str = "", tech: str = "", window: str = "") -> str:
    first = name.split()[0] if name.strip() else ""
    return template.format(name=f" {first}" if first else "", tech=tech.split()[0] if tech.strip() else "your technician", window=window)
