import { describe, expect, it } from "vitest";
import {
  type NodePolicy,
  type WorkflowSpec,
  connectNodes,
  diffSpecs,
  hasDownstream,
  placeFlowNode,
  policyError,
  removeNode,
  saveFailure,
} from "./model";

const empty: WorkflowSpec = { key: "", name: "Desk", nodes: [], edges: [] };
const manual: NodePolicy = { autonomy: "manual", sends: "none", after_node: "", after_result: "" };

function step(id: string, kind: string, policy: NodePolicy = manual) {
  return { id, node_key: id, kind, title: id, config: {}, policy, x: 0, y: 0 };
}

describe("workflow canvas edits", () => {
  it("drops a step onto the graph and connects it", () => {
    const first = placeFlowNode([], "F1", "Lead capture and routing", { x: 12, y: 24 }, "id-1");
    const nodes = placeFlowNode(first, "F2", "Speed-to-lead", { x: 80, y: 24 }, "id-2");
    expect(nodes.map((node) => node.title)).toEqual(["Lead capture and routing", "Speed-to-lead"]);
    const connected = connectNodes([], "id-1", "id-2");
    expect(connected.error).toBe("");
    expect(connected.edges).toEqual([{ source: "id-1", target: "id-2", label: "" }]);
  });

  it("refuses a step that connects to itself", () => {
    expect(connectNodes([], "id-1", "id-1").error).toBe("A step can't connect to itself.");
  });

  it("keeps an AI reply in Ask and explains a template send", () => {
    expect(policyError({ autonomy: "agent", sends: "model", after_node: "", after_result: "" })).toMatch(/Ask mode/);
    expect(policyError({ autonomy: "auto", sends: "template", after_node: "d2", after_result: "clear" })).toBe("");
  });

  it("reads a stale save as a conflict", () => {
    const failure = saveFailure(JSON.stringify({ detail: { message: "This workflow was changed elsewhere.", version: 4 } }));
    expect(failure.conflict).toBe(true);
    expect(failure.version).toBe(4);
  });

  it("deletes a step, its edges, and can be undone from the snapshot", () => {
    const nodes = [
      step("s", "start"),
      step("n1", "action"),
      step("d2", "decision"),
      step("a4", "action", { autonomy: "auto", sends: "template", after_node: "d2", after_result: "clear" }),
    ];
    const edges = [
      { source: "s", target: "n1", label: "" },
      { source: "d2", target: "a4", label: "" },
      { source: "n1", target: "d2", label: "" },
    ];
    const snapshot = { nodes, edges };
    expect(removeNode(nodes, edges, "s").ok).toBe(false);
    expect(hasDownstream(edges, "d2")).toBe(true);
    const removed = removeNode(nodes, edges, "d2");
    if (!removed.ok) throw new Error(removed.error);
    expect(removed.nodes.map((node) => node.id)).toEqual(["s", "n1", "a4"]);
    expect(removed.edges).toEqual([{ source: "s", target: "n1", label: "" }]);
    expect(removed.nodes.find((node) => node.id === "a4")?.policy.autonomy).toBe("ask");
    expect(removed.asked).toBe(true);
    expect(snapshot.nodes.map((node) => node.id)).toContain("d2");
    expect(snapshot.edges.some((edge) => edge.target === "a4")).toBe(true);
  });

  it("diffs a step that exists on only one side", () => {
    const right: WorkflowSpec = {
      ...empty,
      nodes: [
        {
          id: "a",
          node_key: "F2",
          kind: "flow",
          title: "Speed-to-lead",
          config: {},
          policy: { autonomy: "manual", sends: "none", after_node: "", after_result: "" },
          x: 0,
          y: 0,
        },
      ],
    };
    expect(diffSpecs(empty, right).added_nodes).toEqual(["Speed-to-lead"]);
  });
});
