# Public webhook

Analogy: a mail slot in the front door. Anyone can post something, but only a letter with the right key gets inside, and it can only reach one house.

Examples to copy: `POST /v1/webhooks/leads` (`intake_routes.py`), `POST /v1/webhooks/mail` (`mail_webhook_routes.py`).

## The shape
1. **Key.** Made once, shown once, only its SHA-256 hash stored, with the last four characters kept as a hint. Accept `x-<name>-key` or `Authorization: Bearer`. Rotating replaces it. Disconnecting removes it.
2. **Prove who is calling before touching any company data.** Look up the key (or the provider signature: Meta, SignalWire, Stripe) with a plain connection and a narrow function that returns ids only.
3. **Then open the company.** `tenant_connection(dsn, tenant_id)` so row-level security applies to everything after.
4. **Cap the body** (64 KB for leads, 512 KB for mail) and answer 413.
5. **Answer plainly.** 401 bad or missing key, 400 not JSON or not an object, 422 a body we cannot store, with a reason safe to show the sender.
6. **Same message twice stores once.** Use the provider's message id, or a fingerprint.
7. **A failure never loses the data or crashes the sender's retry.** Log it, answer, move on.
8. **Be careful what you log.** Never log the key, the body or a person's details.

## Tests every webhook needs
- No key, wrong key, rotated old key, disconnected key: all 401.
- Bad JSON, a list instead of an object, too big: 400 / 413.
- Valid post stores the thing; the same post again says duplicate.
- The stored row belongs to the right company only.
- Staff routes that make the key: owner only (403 for others, 401 signed out).

## Never
- Trust a company id in the body. The company comes from the key or the session (ADR 0005).
- Return the hash, or show the key again after creation.
