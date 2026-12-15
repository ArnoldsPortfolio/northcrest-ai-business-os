# Workflow studio follow-ups

Status: **Superseded/Cancelled** on 2026-12-15. The node canvas is out of the product plan. See [Agent personas and avatars](requirements/agent-personas-and-avatars.md). The notes below are the old canvas follow-ups. They are not the plan.

Shipped in the canvas PR: a drag-and-drop editor, a collapsible desk sidebar, per-step autonomy (including the speed-to-lead template and Ask rule), clear errors, and one versioned spec with optimistic save, history, diff, and rollback.

These are the remaining notes from the agent-UX chapters. Each item is its own small PR.

1. **Assistant column.** A collapsible text assistant on the workflow page with quick actions: explain this workflow, find problems, add a step, test with the sample lead. One clarifying question at a time. Low-confidence ideas stay suggestions.
2. **Live runs.** The canvas already paints the latest run: a traveling border while a step is running, a check when it succeeded, red when it failed, amber when it is waiting. Still to do: an executions list with status, stage, time, and a completion notice, plus retry, edit, and escalate on a failed run.
3. **Remember the desk.** Last opened workflow, canvas viewport, unsaved local draft, and the assistant thread for that workflow. Sidebar collapse is already remembered.
4. **Tool nodes.** Narrow names, one-line descriptions, input and output schemas in the inspector. Palette groups: Local, API, Plug-in, MCP. Read versus write badges. Write tools stay in Ask unless an owner confirms. Tool choice: Auto, Required, None, or a pinned tool. Agent nodes show bound tools with dashed connectors.
5. **Tool reliability.** Schema check on the tool result, backoff, fallback, timeout, and rate-limit notes. A log of args, result, retries, and duration on the execution step. "Needs review" on an AI-drafted tool until a person accepts it.
6. **Agent patterns.** Selector for Reflex, ReAct, plan-execute, query decomposition, reflection, and deep research, each with when to use it. Default remains the simplest rule step.
7. **Richer graphs.** Labeled conditions, a merge step, fan-out that runs together, and checks for unreachable steps, paths that never end, and loops that lack an iteration cap. Warnings for depth and branching.
8. **Context budget.** Per step, show what enters the prompt and a token meter.
9. **Memory and knowledge.** Palette entries for a rolling window, keyword search, semantic memory, and RAG. Knowledge-graph retrieval stays marked coming soon. A knowledge screen for uploads, chunk counts, and index status, isolated per company.
10. **Resume a run.** Persist each step and add Resume on a paused or failed run. Optional notes a model writes before it answers, off by default.
