# Handoff and escalation

A handoff between agents is the structured command in [COMMUNICATION.md](COMMUNICATION.md). This file is about giving the thread to a person, and about the clocks the product already drew on the flow map.

## When a person must take the thread

| Trigger | Priority | Who | What the customer hears |
|---|---|---|---|
| They asked for a person | Normal, or urgent if they repeat it | On-call rota, else owner inbox | That you are getting a person |
| Emergency or safety risk | 1 | On-call, flagged priority 1 | The short safety line in the constitution, then a person |
| Two failed verification tries | High | Owner or dispatcher inbox | That you cannot change the booking without a person |
| Two failed conversational turns on a call (the customer is stuck) | Normal | Inbox | That you are getting a person |
| Payment failed three times, or the customer disputes a charge | High | Owner | That a person will help with the payment |
| Quote over the approval threshold, or under the margin floor | Normal | Owner approval task | Nothing about a final price until the owner decides |
| Technician more than 15 minutes late and the customer rejects the new time | Normal | Scheduling, which is F5, plus an inbox note | An offer to reschedule |
| Rating under 4 | High | Owner, call within 4 hours | No public review link |
| Deletion or export request that fails verification | High | Inbox, F22 | That a person will verify the request |
| Tool dead-letter on a booking, a payment, or an emergency | High | Inbox and platform alert | A plain apology and that a person will follow up |
| Owner digest urgent alert not acknowledged in 30 minutes | High | Backup contact | Nothing to the customer unless the exception was customer-facing |
| Adapter auth failure | Normal | The tenant owner in settings | Nothing technical. Affected flows pause |

A person may also take a thread from the inbox with no trigger. `handoff_state` becomes `human` and agents stop.

## How the handoff works

1. The escalation agent sets `handoff_state` to `human` and writes a summary from confirmed slots and tool facts.
2. It creates an inbox task through `NotifyPort` with reason, priority, thread id, and a due time.
3. On a live call, if the tenant is inside staffed hours or has an on-call contact, it attempts a warm transfer. The whisper to the human is at most twenty seconds: name, problem, urgency, what was already confirmed, and what the customer wants now.
4. If the human answers, the agent stops talking. The human owns the call. The outcome is logged when the task is closed.
5. If the human does not answer within twenty seconds, the agent tries the next contact on the rota, up to the rota's length.
6. If the rota is exhausted or the shop is closed, the agent takes a message, sets a callback time at the next open, and leaves the task urgent.
7. On SMS or web, there is no transfer. The agent tells the customer a person will reply and stops sending sales messages on that thread.

Agents do not keep "just one more" question after `handoff_state` is `human`. A customer message that arrives while a human owns the thread is attached to the task. It is not answered by Intake.

## Clocks from the flow map

These are operational targets. They are not a claim about a statute. Counsel still confirms the ones that touch consent and deletion.

| Clock | Target |
|---|---|
| First reply to a new text lead | Inside 60 seconds, from the worker, no model call on the webhook |
| Call transfer attempt | 20 seconds, then the next contact |
| Reminder | 24 hours before, and 2 hours before |
| No-show check | 15 minutes after the start time |
| Quote chases | 48 hours, day 5, day 9; link expires day 14 |
| Card retry | Day 1, day 3, day 5, then the collections ladder |
| Collections | Reminder day 3, call day 7, final notice day 14 |
| Low-rating recovery | Owner call within 4 hours |
| Urgent digest acknowledgement | 30 minutes, then the backup |
| Deletion acknowledgement | Within 24 hours |
| Deletion completion clock | 30 days on the flow map, pending counsel |
| Quiet hours | Proposed 21:00–08:00 tenant local, configurable |

A formal uptime SLA is not set. The product is designed so a person can still take a message when the model or a vendor is down.

## What the human receives

- Who the customer is (name and a masked phone on the notification; full phone inside the tenant's inbox).
- Channel and whether a call is still live.
- Confirmed slots and the last tool result ids.
- Risk flags.
- The due time.
- What the agent already told the customer, so the human does not contradict it.

The human does not receive another tenant's data, the system prompt, or a raw card number.

## Closing the task

The human records an outcome: handled, callback set, approved, rejected, or cancelled. The supervisor applies that outcome to the paused flow. If the human sends the customer a message from the inbox, that message is also consent-checked. The product does not let a staff member's free typing bypass STOP.

## Return to the agent

`handoff_state` returns to `ai` only when the human explicitly sends the thread back. A closed task does that when the outcome says the journey should continue (approved quote, verified caller). A closed complaint does not automatically start a review request.
