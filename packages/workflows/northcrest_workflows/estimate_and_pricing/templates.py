"""Fixed wording for every automatic estimate text. Links and dates are filled in; nothing else is free text, and the word "please" is never used."""

SEND = "Hi{name}, your estimate is ready: {link}. It is valid until {date}. Reply STOP to opt out."
FOLLOW_1 = "Hi{name}, did you get a chance to look at your estimate? {link} Reply STOP to opt out."
FOLLOW_3 = "Hi{name}, your estimate is still open and we are happy to answer questions. {link} Reply STOP to opt out."
FOLLOW_7 = "Hi{name}, your estimate expires on {date}. {link} Reply STOP to opt out."
FOLLOW_14 = "Hi{name}, this is our last note about your estimate, which expires on {date}. {link} Reply STOP to opt out."
CONFIRM_TOTAL = "Hi{name}, to approve the estimate reply YES {total}. A general OK is not enough. Reply STOP to opt out."
ACCEPTED = "Hi{name}, thank you. Your estimate for {total} is approved and we will be in touch to schedule. Reply STOP to opt out."
FINANCING_DENIED = "Hi{name}, we could not finalize financing, but we have other options to talk through. We will call you. Reply STOP to opt out."


def fill(template: str, name: str = "", link: str = "", date: str = "", total: str = "") -> str:
    first = name.split()[0] if name.strip() else ""
    return template.format(name=f" {first}" if first else "", link=link, date=date, total=total)
