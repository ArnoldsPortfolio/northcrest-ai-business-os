import { ReactFlowProvider } from "@xyflow/react";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { FlowCard } from "../../components/WorkflowCanvas";
import { type StudioData, StudioNode } from "../StudioNode";

const studioData: StudioData = {
  nodeKey: "n1",
  label: "Normalize payload",
  config: {},
  sector: "Marketing",
  accent: "#f472b6",
  subtitle: "action",
  status: "idle",
  live: false,
};

function markup(node: ReactNode): string {
  return renderToStaticMarkup(<ReactFlowProvider>{node}</ReactFlowProvider>);
}

function handleDivs(html: string): string[] {
  return [...html.matchAll(/<div[^>]*react-flow__handle[^>]*>/g)].map((match) => match[0]);
}

function classTokens(div: string): string[] {
  return div.match(/class="([^"]*)"/)?.[1]?.split(/\s+/) ?? [];
}

describe("workflow node handles", () => {
  it("gives a studio node a left target and a right source so edges can be placed", () => {
    const html = markup(
      <StudioNode
        id="n1"
        type="studio"
        data={studioData}
        selected={false}
        dragging={false}
        zIndex={0}
        selectable
        deletable
        draggable
        isConnectable
        positionAbsoluteX={0}
        positionAbsoluteY={0}
      />,
    );
    const handles = handleDivs(html);
    expect(handles).toHaveLength(2);
    expect(handles[0]).toContain('data-handlepos="left"');
    expect(handles[0]).toContain("target");
    expect(handles[1]).toContain('data-handlepos="right"');
    expect(handles[1]).toContain("source");
    expect(classTokens(handles[0] ?? "")).toContain("connectable");
    expect(html).toContain("opacity:0");
  });

  it("keeps handles in the card when the canvas is not connectable", () => {
    const html = markup(
      <FlowCard
        id="capture"
        type="flow"
        data={{ nodeKey: "F1", label: "Lead capture", config: {} }}
        selected={false}
        dragging={false}
        zIndex={0}
        selectable
        deletable
        draggable
        isConnectable={false}
        positionAbsoluteX={40}
        positionAbsoluteY={80}
      />,
    );
    const handles = handleDivs(html);
    expect(handles).toHaveLength(2);
    expect(handles[0]).toContain('data-handlepos="left"');
    expect(handles[1]).toContain('data-handlepos="right"');
    for (const handle of handles) {
      const tokens = classTokens(handle);
      expect(tokens).not.toContain("connectable");
      expect(tokens).not.toContain("connectionindicator");
    }
    expect(html).toContain("Lead capture");
  });
});
