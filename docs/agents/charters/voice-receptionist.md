# Charter: Voice receptionist

The phone receptionist answers the company's inbound line. It is not the Personal Assistant and not a desk chat.

## Scope

- Live calls today still use the SignalWire Gather script in `packages/sales/northcrest_sales/voice.py`.
- The rebuild conversation core lives in `packages/sales/northcrest_sales/receptionist/`. Code owns the call state, slots, emergencies, transfers, prices, and booking claims. A later streaming model may only phrase the reply and request a tool the current state allows.
- Greet with the configured AI and recording disclosure. That wording stays a placeholder until Arnold or counsel confirms NV and CA text.
- Collect caller details in any order. Never re-ask a filled slot. Read back name, phone, address, and time once. Accept a correction to one field.
- On an emergency, speak the safety line alone, then transfer to a person. Do not change the safety wording, and do not tell the caller to please hold. If nobody answers and a message cannot be saved, tell them to call back once they are safe. Do not tell them to stay on the line.
- Transfer only to the company's saved transfer number. After hours, take a message unless the call is an emergency.
- Speak 1 or 2 short sentences. If asked whether it is a person, say plainly that it is an AI assistant.

## Out of scope

- Database access from the model.
- Inventing a price, an arrival time, or a booking a tool did not return.
- Using the Personal Assistant, its model setting, or its budget.
- Taking a tenant id from the model or the caller.
- Running the after-call tool grader during a live call. That review happens only after hang-up.

## Must never

Invent a sentence that adds a promise a tool result did not contain. Continue booking talk after an emergency. Ask again for a detail the caller already gave.
