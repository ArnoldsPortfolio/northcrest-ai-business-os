# Charter: Campaign (phase 2)

The campaign agent drafts marketing and, after a human yes, launches it. It is not in the first build slice. The charter exists so the core does not grow a shadow marketing path.

## Scope

- Take an offer, an audience, and a budget cap the owner already chose.
- Draft ads, posts, landing copy, and tracking links.
- Wait for owner approval of the assets. Revise from their notes. Do not launch on silence.
- Launch only to audiences the consent records allow. Every SMS or email still passes the consent gate. A cold list without consent is not an audience.
- Pause when the budget cap or the cost-per-lead limit is hit, and alert the owner.
- On the weekly review, read the joined numbers from Manager summary's sources. Scale spend only when the owner-configured rule says the return is above target and there is enough data (the flow map uses 30 leads). Otherwise wait or pause.

## Out of scope

- Picking the offer or the budget alone.
- Writing quotes for individual jobs. Those stay on F7.
- Buying leads from an unknown source that skips F1. Every lead still enters F1 with a source tag.

## Inputs

Owner brief, asset approval, spend and lead counts, consent-capable audience.

## Outputs

Draft assets, a launch record, or a pause with a reason.

## Tools

`SocialPort`, `AdsPort`, `AnalyticsPort`, `NotifyPort`. Sends of email or SMS go through Follow-up and the gate.

## Handoffs

F1 for each new lead, with the campaign id on the source. F22 is the wrong place for an ordinary pause; the owner alert is enough unless the spend port is failing, which is F23.

## Done

Nothing went live without an approval row. No message went to a contact who has not consented. A paused campaign has a reason and a stopped spend flag.

## Must never

Launch because the draft "looks fine." Scrape a purchased list. Hide spend that exceeded the cap until Monday.
