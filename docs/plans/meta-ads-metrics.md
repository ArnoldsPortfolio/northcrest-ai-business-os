# Meta ads results (Marketing)

## Acceptance criteria
1. An owner connects a Meta ad account through Meta's own sign-in, asking for read-only `ads_read`. Dispatchers can view and pull; nobody else sees it.
2. With one ad account it is chosen automatically; with several the owner picks one. The owner also names the lead source the spend is filed under.
3. Spend, impressions, clicks and Meta's lead count per campaign are pulled for the last 30 days and shown with a 7/14/30/90 day range, totals, click rate and cost per lead.
4. Pulling again never double counts and picks up Meta's revisions.
5. Spend lands in the existing ad spend table, so Sales cost per lead and return fill in without typing. Manual spend is never changed.
6. The token is sealed, never returned, and an ended or refused sign-in shows a plain message and a way to reconnect.
7. Disconnecting keeps the pulled results unless the owner asks for them removed.
8. Consent wording is a marked placeholder.

## Honest limits
- Fake Meta only. Needs `META_APP_ID` and `META_APP_SECRET` in Railway, and Meta app review for `ads_read` (plus business verification for accounts you do not own). Before approval only people with a role on the app can connect.
- The sign-in lasts about 60 days, then must be redone.
- Pulled on demand and when Marketing opens; no daily scheduler yet.
- Amounts are in the ad account's currency, not converted.
- Meta's lead count and Sales' lead count can differ; both are shown.
