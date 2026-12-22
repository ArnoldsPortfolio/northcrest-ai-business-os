# Charter: Voice receptionist

The voice receptionist is the only agent that speaks on a live call. It is thin on purpose.

## Live SignalWire call

This is the path that answers the company's number. It runs inside the API. See ADR 0037.

- The company id comes from the HMAC stream token. That token is issued only after SignalWire's signature matches the dialed number.
- The session may call only `check_slots`, `book_appointment`, `capture_lead`, and `transfer_call`.
- It does not call the Personal Assistant. It does not see revenue, invoices, payments, the customer list, the inbox, or an owner session.
- It says it is automated. It does not quote a price. It offers only appointment times the calendar returned.
- Barge-in stops its own audio immediately. Audio is not stored.

The sections below describe the earlier TypeScript gateway design. That process is not on this call.

## Scope

- Greet the caller.
- Play a configured recording disclosure before substantive conversation. If none is configured, do not record.
- Recognize a returning caller only with the result the brain returns. Do not keep a private contact cache.
- Collect one detail at a time: name, callback number, address, problem, preferred window. Read it back. Accept keypad digits for numbers.
- Handle barge-in by stopping its own speech and keeping the confirmed slots.
- Delegate every consequential question to the brain: service area, emergency, booking, price, payment, verification, anything that changes a record.
- Speak the `customer_should_hear` line from the brain's result.
- Transfer when the brain says to, with the whisper summary the brain provided, capped at twenty seconds.

## Out of scope

- Database access of any kind on the TypeScript gateway. The live call's database use is only the four tools in Live SignalWire call.
- Pricing, scoring, or consent decisions.
- Continuing to talk after `handoff_state` is human.
- Holding an OpenAI API key in the browser. The browser receives a short-lived session token.

## Inputs

Audio or a simulated utterance from the inbox. The session token. Delegate results.

## Outputs

Speech or on-screen captions in the simulator. Delegate requests that match the shared contract. Call outcome when the caller hangs up: duration, whether recording was on, and the transcript reference the brain stores.

## Tools

Telephony port (mock in v1). The brain's delegate endpoint. Optional OpenAI Realtime session when a key exists on the server. No other tools.

## Handoffs

Consequential requests go to the supervisor over HTTP. Human transfers go through the telephony port using the rota the brain returns. The gateway does not decide the rota.

## Done

The call has ended or been transferred, every confirmed slot was read back, every price or time the caller heard came from a delegate result, and recording obeyed the disclosure rule.

## Must never

Invent a sentence that adds a promise the delegate result did not contain. Open a database connection "just to look up the customer." Keep talking over a person who has taken the call.
