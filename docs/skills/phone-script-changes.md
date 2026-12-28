# Phone script changes

Analogy: a receptionist reading from a card. A caller can't scroll back, so every line must be short, plain, and safe to hear once.

Files: `packages/sales/northcrest_sales/voice.py` (the Gather script live today), `receptionist/` (the newer engine, not connected yet), `receptionist_speech.py`.

## Rules for every spoken line
- **No "please".** Short sentences, plain words, 60 words or fewer per line.
- It says up front that it is automated, and it never records audio.
- It reads the details back and asks yes or no before saving.
- A gas, smoke or flood word sends the call straight to the transfer number at any hour.
- A caller who never confirms still gets a lead, marked "The caller did not confirm these details. Check them on the callback." They get no texting consent and no text.
- **Consent is recorded only after a yes** to the line that says a confirmation text will follow. The wording is a counsel placeholder (`CALL_CONSENT`) and is in the counsel packet.
- A failure after the call (texting, notifying) never changes what the caller hears. Wrap it and log it.

## Tests
- Run `tests/test_voice.py`, `tests/test_voice_callers.py` (five caller types: calm, rambling, short, digits spoken, needs repeat), `tests/test_lead_texts.py`.
- Add a caller persona when you add a behavior. Each must end with exactly one lead and short, plain lines.
- The tests sign calls like SignalWire does; copy `_post` from `tests/test_voice.py`.

## Never
- Claim anything the script cannot do (booking a time, a price) unless it is real.
- Add a question without updating the read-back and the tests that count questions.
