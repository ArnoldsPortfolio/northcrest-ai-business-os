# Premium chat experience

What the chat does now, and what it still cannot do. No new dependencies.

## What exists

- **Composer:** growing text box. Enter sends, Shift+Enter makes a new line, no send mid-IME. Send turns into Stop while the agent writes. Unsent text survives a failed send.
- **Streaming:** the live path already streams tokens over SSE. The reply renders as it arrives in a small safe Markdown renderer (`features/assistant/chat/rich-text.tsx`): paragraphs, lists, headings, bold, italic, inline code, code blocks, `http(s)` and `mailto` links. A half-written fence or marker never breaks the page. No raw HTML is ever injected.
- **Thinking and activity:** a quiet three-dot indicator until the first words arrive, then the words themselves. `AgentActivity` shows only states the app really knows: message received, thinking, writing, waiting for approval (a proposed action). Screen readers hear a status change, never each word.
- **Stop and retry:** Stop aborts the request. Text already received stays on screen, marked "You stopped this reply" or "Something interrupted the response", with Try again. Try again reuses the same owner line instead of adding a second one.
- **Message actions:** Copy and Ask again under the newest answer (hover to reveal on older ones on desktop, always visible on touch).
- **Scrolling:** follows the newest text only while the reader is at the bottom. A "Latest" button appears after scrolling up.
- **Errors:** short, calm sentences (`friendly-error.ts`). No status codes or stack traces.
- **Motion:** opacity and transform only, under 250 ms, off under `prefers-reduced-motion`.

## Lookups mid-answer and editing

- **Lookups:** `northcrest_assistant/tool_loop.py` lets the model call read-only tools (counts, metrics, activity, leads, quotes, invoices, appointments, escalations, jobs, reviews, payments, events, sales summary) up to four rounds before it writes. The OpenAI adapter's `stream_with_tools` gathers streamed tool-call pieces. Write and proposal tools are refused in chat. Each lookup is sent to the desk as an SSE `activity` event (active, done or failed) with a plain label, shown as the current step while it runs and as small chips above the finished answer.
- **Edit:** a sent line shows Edit. Saving sends `edit_message_id` on the stream request. The server hides that owner line and everything after it (`truncate_from`), then answers the new text. The final stream event returns `owner_message_id` so a fresh line can be edited without a reload. A bad id returns an error and changes nothing.

- **Create a lead:** see ARCHITECTURE.md, chat lead creation. The agent gathers details over a few turns, then saves the lead without a second confirmation.

- **Message queue:** a message sent while the agent is answering waits in line (up to five, shown above the box, each removable) and goes out when the answer finishes. A stop or a failure pauses the queue until the owner presses "Send queued messages". Voice turns are not queued.
- **Tapped suggestions** send their plain command text, with no "Start now:" prefix.

- **Save tools:** see ARCHITECTURE.md, save tools from chat. Contacts without a company have no screen of their own yet. They are found again by the agent and used on leads, quotes and invoices.

## Not built, and why

- **Thumbs up and down:** needs a feedback store. Skipped on purpose.
- **Reconnect after a dropped stream:** the stream has no resume protocol. A drop keeps the partial text and offers Try again.
- **Syntax colors in code blocks:** skipped on purpose. Code is monospace with a language label.
- **Stopped replies are not saved server-side.** A kept partial lives in the page until the thread is reloaded.
- **Ask again adds a new turn.** There is no regenerate endpoint.
- **Loading older messages while keeping scroll position:** threads load whole today.
