# ADR 0043: Deterministic receptionist tool-call verifier

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

The conversation core already refuses a tool the current state does not allow, rejects a bad argument schema, and keeps the tenant id off the model. Shared transfer control can start a handoff from the model or from code. Those checks were split across `CallSession.allow_tool` and the turn loop. They did not require a booking slot to have been offered on this call, did not require an explicit caller confirmation, and did not require tool arguments to match the slots collected from the caller.

The owner approved deterministic code for this check, not a second model.

## Decision

- `decide_receptionist_tool_call` is a pure function. It takes the current state, collected slots, confirmation, offered slot ids, known call facts, and the proposed tool call or no call. It returns `allow`, `block` with a reason code, or `require` with the next action. Every path includes a plain-language operator message next to the stable reason code. That message is logged and is not spoken to the caller.
- The function reuses `ToolPermission`, `ArgumentGuard`, `EmergencyGate`, and `TransferControl`. It does not copy those rules.
- A valid `transfer_to_human` is never blocked. Must-do cases still follow the shared transfer rules: either the model or the code can start the transfer.
- `book_appointment` needs a `slot_id` that was offered on this call, collected caller details that match the arguments, and an explicit confirmation. A mixed refusal and yes is not a confirmation. A second booking call on the same turn is blocked.
- If the model calls nothing on a must-do turn, the verifier requires `transfer_to_human`. Shared transfer phrases now include a request for somebody, a manager, a charge on a bill, a complaint, and a guarantee.
- If the reply promises a transfer with no matching tool, the verifier requires `transfer_to_human`. A promise is supported only by a transfer that started. A claim that the caller is connected needs an answered result. An unanswered transfer takes a message and does not start another transfer.
- A required transfer is not blocked because the state omits `transfer_to_human` or the model arguments are malformed. A bad reason or summary is replaced with the code-built one.
- On a recoverable block, code asks for the missing detail and does not make an extra model call. After one blocked follow-up turn, or after the existing two tool failures, code transfers.
- `ClaimGuard` still blocks an invented price, arrival, booking, or service-area claim. It now also blocks a saved-detail or transfer claim that no tool result supports.
- The session logs only the reason code. Booking stays off by default. Live Gather calls stay unchanged.

## Person label

A later change asks the receptionist model for an unspoken `LABEL` line on the same turn. The verifier may require a transfer from the code rules, the model tool call, or a valid label. Embeddings stay in the benchmark only.

## Consequences

- The check adds tens of microseconds per tool call, far below a model round trip. It allocates only the small request and decision objects for that call.
- A false block costs one extra spoken question. A second false block transfers the caller. That is the bound that stops a loop.
- Deterministic rules cannot catch a fluent but wrong summary, a slot the caller never said that the extractor also missed, or a must-do phrasing outside the shared phrase lists. Those still depend on the model calling `transfer_to_human`, or on a later knowledge lookup.
