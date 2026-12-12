# ADR 0006: The server prices quotes; the agent picks SKU and quantity

Date: 2026-12-12
Status: Proposed — waiting for Arnold's design review

## Context

A model that can invent a price will eventually quote the wrong job. Margin rules and owner approval have to be enforceable in code. The flow spec says the quoting agent chooses catalog SKUs and quantities only, and the server prices them. Nothing reaches the customer until guardrails and the approval threshold pass.

## Decision

- Catalog rows store sku, unit price in cents, unit cost in cents, and quantity bounds, per tenant.
- The quoting step accepts a list of `{sku, qty}` only. `QuotePricer` in core-domain looks up the price, checks the bounds, computes the total and the margin, and flags unknown SKUs.
- If the margin is below the tenant's floor, the quote is `needs_review`.
- If the total is above the tenant's approval threshold, the graph interrupts for the owner. The owner can edit quantities, approve, or reject. The agent cannot approve its own quote.
- A repair of an unknown SKU or an out-of-bounds quantity happens once. A second failure waits for the owner.
- Customer-facing proposal totals are the numbers `QuotePricer` stored. The voice gateway speaks those numbers. It does not compute its own.

Demo seed numbers, once the build starts, are placeholders in tenant config so the screens have data. They are not a pricing policy. Arnold sets the real floor and threshold in settings before any real customer is quoted.

## Options considered

- Let the model propose a dollar amount and have a human glance at it. Fast, and unsafe: the glance will get skipped.
- Price in the voice agent. Two implementations of money math will drift.

## Consequences

- The quote-safety test proposes an unknown SKU and an over-threshold total and expects a block or an owner interrupt, never a customer send.
- Changing a price is a catalog edit, which is audited.
- Discounts below the floor are an owner action in the inbox, stored as an owner decision, not a model sentence.
