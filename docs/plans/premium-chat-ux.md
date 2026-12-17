# Premium chat experience

What the chat does now, and what it still cannot do. Frontend only. No new dependencies.

## What exists

- **Composer:** growing text box. Enter sends, Shift+Enter makes a new line, no send mid-IME. Send turns into Stop while the agent writes. Unsent text survives a failed send.
- **Streaming:** the live path already streams tokens over SSE. The reply renders as it arrives in a small safe Markdown renderer (`features/assistant/chat/rich-text.tsx`): paragraphs, lists, headings, bold, italic, inline code, code blocks, `http(s)` and `mailto` links. A half-written fence or marker never breaks the page. No raw HTML is ever injected.
- **Thinking and activity:** a quiet three-dot indicator until the first words arrive, then the words themselves. `AgentActivity` shows only states the app really knows: message received, thinking, writing, waiting for approval (a proposed action). Screen readers hear a status change, never each word.
- **Stop and retry:** Stop aborts the request. Text already received stays on screen, marked "You stopped this reply" or "Something interrupted the response", with Try again. Try again reuses the same owner line instead of adding a second one.
- **Message actions:** Copy and Ask again under the newest answer (hover to reveal on older ones on desktop, always visible on touch).
- **Scrolling:** follows the newest text only while the reader is at the bottom. A "Latest" button appears after scrolling up.
- **Errors:** short, calm sentences (`friendly-error.ts`). No status codes or stack traces.
- **Motion:** opacity and transform only, under 250 ms, off under `prefers-reduced-motion`.

## Not built, and why

- **Tool and search steps:** the live chat has no tool loop, so the backend sends no tool events. The activity list does not invent any. When tool events exist, feed them to `AgentActivity` as `ActivityStep[]`.
- **Edit a sent message, thumbs up and down:** both need backend support (message branching, a feedback store). A local-only version would be a fake.
- **Reconnect after a dropped stream:** the stream has no resume protocol. A drop keeps the partial text and offers Try again.
- **Syntax colors in code blocks:** needs a highlighter dependency. Code is monospace with a language label.
- **Stopped replies are not saved server-side.** A kept partial lives in the page until the thread is reloaded.
- **Ask again adds a new turn.** There is no regenerate endpoint.
- **Loading older messages while keeping scroll position:** threads load whole today.
