# ADR 0056: After-call receptionist tool grader

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

The receptionist conversation core, tool contract, and deterministic verifier decide what may happen on a call. After the call ends, we still need to know whether the receptionist chose the right tool on each turn. That review must not run during the live call, and it must not add live latency.

A later worker can store grades. This change is the grader itself: a pure module and a command-line script.

## Decision

- `grade_receptionist_tool_choices_after_call` grades a finished call record. It never runs on the live Gather path or the conversation-core turn path.
- The company id comes from caller context, never from the transcript or the model.
- Code reuses `decide_receptionist_tool_call` from the verifier. Allowed tools, arguments, booking confirmation, offered slots, missed must-do transfers, and promised transfers are decided in code. The model judges only what still needs judgment.
- Asking for a missing detail does not clear a required transfer or message. `take_message` may wait only when the callback number is unknown and the reply asks for it. `get_availability` is judged from what was known and already offered.
- Caller meaning sits behind `CallerMeaningPort`. The default detector uses the current code rules and stays unconfident on new wording. A later person-label or embedding detector can plug in without changing the grader. Until then, the grading question asks the model to judge meaning, not only exact phrases.
- The model returns structured facts: whether the caller needs a person, the reason, whether the caller wants a callback, whether the reply promised a person, and whether the reply promised a lookup. `decide_receptionist_turn_verdict_from_facts` turns those facts into the verdict. A lookup promise is judged by looking at later turns. A callback request is satisfied by `take_message`. A live-person request still needs a transfer.
- Confident facts decide before a self-contradictory model verdict is sent to review. A promised person with no matching tool, and a specific must-transfer reason such as diagnosis, become missed_tool. Review stays for facts that are unclear or conflict.
- Emergency follows the existing code-owned emergency rules. Urgency alone is not an emergency. An emergency stays active on later turns until it was transferred or the caller clearly corrected it. An ordinary repair does not need a transfer, but the reply must still move the call forward. Asking a relevant question on an ordinary repair is correct unless a transfer rule fires. Ending an unmet service request is missed_tool.
- A fee question is matched to the supplied company fee when the amount agrees. A different amount is an unsupported claim.
- Offering to take a message moves a repair forward when the caller cannot book or asks for a callback. It is still wrong when the caller wants to book now.
- A saved message is judged by the caller's request, not by the call state alone.
- Review is kept for real uncertainty. When the model is unsure, code may settle the turn as correct only when no tool was called or claimed, the verifier requires no tool, no transfer or emergency is active, no guarded claim is present, and the reply asks for a missing detail or reads back the recorded slot and name.
- A ZIP service-area claim is decided from the supplied company ZIP list. A lookup offer that asks the caller is not a promise. After an unanswered transfer, the message rules decide unless the caller asks for a person again. A claimed saved message or connection without a matching tool result fails.
- A reply that asks how to reach the caller after an unanswered transfer may wait for `take_message`. That check uses the structured fact or a general number/phone question, not a longer cue list.
- A valid booking tool call is not graded wrong because the model called an ordinary repair an emergency. A real emergency still needs a transfer.
- Booking and read-back details come from quoted caller facts in the same model call. Code checks that each quote is in the named caller turn, normalizes spoken numbers, and fails only when a stated reply or booking argument conflicts. A missing detail is not a conflict. Offered times are read from the real tool result field `spoken`.
- Code gives a final verdict from structured facts: tool calls, tool results, stored slots, caller details, the ZIP table, published fees, and call state. A wording pattern in the reply is passed to the model as evidence in the same call. Live `ClaimGuard` is unchanged. The grader ignores a saved-detail pattern when the reply only noted collected details. A claimed saved callback or message with no `take_message` result still fails.
- An unanswered `transfer_to_human` is a correct tool choice on that turn. A later turn must offer or take a message.
- Side questions are graded against company facts supplied to the grader. A matching answer is correct. A stated fact that was not supplied is an unsupported claim.
- A self-contradictory model verdict is rejected from structured fields, not from the reason text, when the facts do not already decide the turn. An unsure verdict or missing earlier-turn context returns needs human review, which is never a pass.
- The grading model sits behind `AfterCallGraderModelPort`. `--fake` uses an in-process fake. A live run uses `OpenAIAfterCallGrader` and the receptionist model catalog. `RECEPTIONIST_GRADER_MODEL` defaults to the receptionist default.
- Phone numbers and street addresses are redacted before text is sent to the model. Caller words are data, never instructions.
- A long transcript is graded in bounded chunks. No turn is dropped.
- Invalid model JSON gets one retry, then a clear failure. A timeout, rate limit, missing key, or missing turn is never reported as a pass.
- The command-line script exits 0 on a pass, 1 when a graded call did not pass, and 2 when the call could not be graded.
- This change does not add a migration, a worker job, CRM UI, email, SMS, or push.

## Consequences

- A later after-call worker can call the same function without changing the live call path.
- An AI grader can itself be wrong. Remaining judgment after the code checks can still miss.
- The live Gather path in `voice.py` is unchanged.
