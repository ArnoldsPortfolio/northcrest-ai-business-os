"""Fixed wording for every automatic invoice text. Links and amounts are filled in; nothing else is free text, and the word "please" is never used."""

SEND = "Hi{name}, your invoice for {amount} is ready: {link}. It is due {date}. Reply STOP to opt out."
REMIND_SOFT = "Hi{name}, a friendly reminder that your invoice for {amount} is open. You can pay here: {link} Reply STOP to opt out."
REMIND_MEDIUM = "Hi{name}, your invoice for {amount} is due {date} and is still open. You can pay here: {link} Reply STOP to opt out."
REMIND_FIRM = "Hi{name}, your invoice for {amount} is past due since {date}. Pay here or call us to talk about it: {link} Reply STOP to opt out."
PLAN_DECLINED = "Hi{name}, the card on file for your plan was declined. Update it here: {link} We will try again soon. Reply STOP to opt out."
TONES = {"soft": REMIND_SOFT, "medium": REMIND_MEDIUM, "firm": REMIND_FIRM}


def fill(template: str, name: str = "", link: str = "", date: str = "", amount: str = "") -> str:
    first = name.split()[0] if name.strip() else ""
    return template.format(name=f" {first}" if first else "", link=link, date=date, amount=amount)
