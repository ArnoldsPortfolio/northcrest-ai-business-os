# ADR 0021: Nested agent folders and chat history

Date: 2026-12-13
Status: Accepted for this build. Not merged and not deployed.

## Context

[ADR 0020](0020-agents-tab.md) lists every department and sub-agent in one flat column, and each chat opens the latest thread. The owner wants department agents to behave like folders, and each agent to keep a ChatGPT-style history: new chat, continue an old one, rename, and delete.

## Decision

- The Agents tab shows the Personal Assistant first. It stays selected when the route has no agent. A department is a folder. Clicking it selects that agent and shows or hides its sub-agents. A sub-agent selected from the URL opens its parent folder.
- Every catalog agent, including a sub-agent, chats through the existing assistant LangGraph (`AssistantService.send`). There is no second model client. The mock desk adapter is a local stub and says so. It does not call a model.
- A conversation is an `assistant_threads` row for the session user and that `agent_key`. Messages stay in `assistant_messages`. The tenant id is `app_tenant()` from the session. Revision `0008_agent_chat_history` follows `0007_agent_catalog`. It adds the history index and an 80-character title check. It does not add a second conversation table.
- The desk lists that agent's conversations with the title and updated time. The owner can start a chat, open one, rename it, or soft-delete it. Delete asks first, from the history row and from the open chat. A deleted chat and its messages leave the list, the thread read, and the profile's recent lines.

## Consequences

- Turning a department off still blocks a new turn. Rename and delete of an existing thread stay available to that staff user.
- Soft-deleted messages stay in the partitioned table. Reads skip `deleted_at`.

## Options considered

- A new conversations table. The graph already writes `assistant_threads`. A second table would split one chat into two stores.
