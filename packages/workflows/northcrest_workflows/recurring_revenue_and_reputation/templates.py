"""Fixed wording for every automatic plan, campaign and review text. Nothing else is free text, and the word "please" is never used.

The review texts follow platform rules: nobody is offered anything for a review, and no one is kept from leaving one. A satisfaction check is extra, private
feedback, and it says out loud that the customer may review on any site.
"""

OFFER = "Hi{name}, join our maintenance plan for {price} a month: priority booking and a yearly tune-up. Details: {link} Reply STOP to opt out."
RENEW_60 = "Hi{name}, your maintenance plan renews on {date} for {price} a month. No action is needed. Reply STOP to opt out."
RENEW_30 = "Hi{name}, a reminder that your maintenance plan renews on {date}. Call us with any questions. Reply STOP to opt out."
RENEW_7 = "Hi{name}, your maintenance plan renews in one week, on {date}. Reply STOP to opt out."
SEASONAL = "Hi{name}, it is time to tune up your {equipment}. Book here: {link} Reply STOP to opt out."
REACTIVATE = "Hi{name}, it has been a while since your last visit. We would love to see you again: {link} Reply STOP to opt out."
PRECHECK = (
    "Hi{name}, how was your visit? Reply 1 to 5 (5 is great) or tell us how we can do better. You are welcome to review us on any site. Reply STOP to opt out."
)
REVIEW_LINK = "Hi{name}, thank you for the kind words. If you have a minute, a public review helps neighbors find us: {link} Reply STOP to opt out."
VISIT_PROPOSAL = "Hi{name}, your plan visit is due. We can come on {date}. Reply to confirm or call us for another time. Reply STOP to opt out."
REPLY_HIGH = "Thank you{name}! We are glad we could help and appreciate you taking the time to write."
REPLY_LOW = "We are sorry we fell short{name}. We want to make it right: call our office and ask for the owner."
CAMPAIGNS = {"seasonal": SEASONAL, "reactivation": REACTIVATE}
RENEWALS = {"remind_60": RENEW_60, "remind_30": RENEW_30, "remind_7": RENEW_7}


def fill(template: str, name: str = "", link: str = "", date: str = "", price: str = "", equipment: str = "") -> str:
    first = name.split()[0] if name.strip() else ""
    return template.format(name=f" {first}" if first else "", link=link, date=date, price=price, equipment=equipment)
