# ADR 0003: Ports and mock adapters, with telephony and SMS mocked

Date: 2026-12-12
Status: Proposed — waiting for Arnold's design review

## Context

The journey depends on phone, SMS, calendar, payments, and email. Those vendors are commodity. The product is the conversation, the job workflow, and how the pieces fit. Vendor SDKs scattered through agents would make tests call the network and would make a later switch painful.

Arnold confirmed telephony and SMS specifically: mock them for v1, keep the port shaped so Twilio or Telnyx can be added later, and do not build a real vendor adapter now.

## Decision

Every outside system sits behind a port (a Python `Protocol`, one implementation class per adapter). Agents and domain services depend on the port. Only the API and the worker construct adapters.

v1 ships a mock adapter for each port, good enough to run the product locally with no paid keys:

- Telephony and SMS share a high-quality mock. Staff can place a simulated inbound call or text from the inbox. Tests can script the same calls. The mock records utterances, deliveries, failures, transfers, and hangups.
- Calendar, payments, email, knowledge, and the rest have mocks that record calls and return scripted results.
- The mock SMS and telephony adapters call the consent gate before anything is "sent." A blocked send is a result the flow can see.

The telephony port's shape is the shape a later Twilio or Telnyx adapter would implement: resolve the inbound party, accept, speak, gather speech or keypad digits, transfer, hang up, send a message, report delivery, and verify a webhook signature. v1 does not add the Twilio SDK or the Telnyx SDK.

OpenAI is also behind a port. With no API key, the voice gateway uses a scripted realtime session. With a key, it can construct the OpenAI Agents SDK realtime session. The brain does not import that SDK in the request path for speed-to-lead.

## Options considered

- Call Twilio directly from the voice gateway now. It spends money, blocks local development on credentials, and freezes the transport before the journey works.
- Hide vendor types in a generic "utils" module. That becomes the place every feature reaches into.
- Ports plus mocks keep the journey testable and leave a named seam for the vendor Arnold picks later.

## Consequences

- A contract test defines each port. The mock passes it now. A future Twilio or Telnyx adapter has to pass the same test.
- Local `docker compose` needs a database URL and no vendor keys.
- The inbox UI depends on the simulator endpoints. Those endpoints are part of the product in v1, not a debug backdoor, and they still require a staff session and a rate limit.
- Switching on a real carrier later is a new adapter class and tenant settings, not a change to Intake or the flows.
