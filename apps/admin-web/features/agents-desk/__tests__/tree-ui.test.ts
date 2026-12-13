import type { AgentCatalogResponse, ThreadSummary } from "@/features/assistant/types";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { AgentTree } from "../AgentTree";
import { ChatHistory } from "../ChatHistory";
import { agentRows } from "../tree";

const catalog: AgentCatalogResponse = {
  personal: {
    key: "personal-assistant",
    name: "Personal Assistant Agent",
    kind: "personal",
    department: null,
    enabled: true,
    voice: "Hailey",
    tools: [],
  },
  departments: [
    {
      key: "sales",
      name: "Sales",
      kind: "department",
      department: "sales",
      enabled: true,
      voice: "Hailey",
      tools: [],
      subagents: [{ key: "sales-quotes", name: "Quotes", kind: "sub", department: "sales", enabled: true, voice: "Hailey", tools: [] }],
    },
  ],
};

const noop = () => undefined;
const asyncNoop = async () => undefined;

function tree(expanded: Set<string>, agentKey: string): string {
  return renderToStaticMarkup(
    createElement(AgentTree, {
      rows: agentRows(catalog, expanded),
      agentKey,
      expanded,
      onSelect: noop,
      onToggle: noop,
    }),
  );
}

describe("nested agent tree", () => {
  it("renders sub-agents only after the department folder is open", () => {
    const closed = tree(new Set(), "personal-assistant");
    expect(closed).toContain('data-agent-key="personal-assistant"');
    expect(closed).toContain('data-agent-key="sales"');
    expect(closed).toContain('aria-expanded="false"');
    expect(closed).not.toContain('data-agent-key="sales-quotes"');

    const open = tree(new Set(["sales"]), "sales");
    expect(open).toContain('aria-expanded="true"');
    expect(open).toContain('data-agent-key="sales-quotes"');
    expect(open).toContain('data-depth="1"');
  });
});

describe("chat history sidebar", () => {
  it("lists the conversation title, the updated time, and new, rename, and delete", () => {
    const thread: ThreadSummary = {
      id: "thread-1",
      title: "What should I look at today?",
      channel: "text",
      updatedAt: "2026-12-12T15:00:00.000Z",
    };
    const html = renderToStaticMarkup(
      createElement(ChatHistory, {
        threads: [thread],
        activeId: "thread-1",
        busy: false,
        onNew: noop,
        onOpen: noop,
        onRename: asyncNoop,
        onDelete: asyncNoop,
      }),
    );
    expect(html).toContain("What should I look at today?");
    expect(html).toContain("New chat");
    expect(html).toContain("Rename");
    expect(html).toContain("Delete");
    expect(html).toContain("Dec");
  });
});
