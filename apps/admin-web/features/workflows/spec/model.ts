export type Autonomy = "manual" | "ask" | "agent" | "auto";
export type SendKind = "none" | "template" | "model";

export type NodePolicy = {
  autonomy: Autonomy;
  sends: SendKind;
  after_node: string;
  after_result: string;
};

export type SpecNode = {
  id: string;
  node_key: string;
  kind: string;
  title: string;
  config: Record<string, string | number | boolean>;
  policy: NodePolicy;
  x: number;
  y: number;
};

export type SpecEdge = { source: string; target: string; label: string };

export type WorkflowSpec = {
  key: string;
  name: string;
  nodes: SpecNode[];
  edges: SpecEdge[];
};

export type SpecDiff = {
  added_nodes: string[];
  removed_nodes: string[];
  changed_nodes: string[];
  added_edges: string[];
  removed_edges: string[];
};

export const MANUAL_POLICY: NodePolicy = { autonomy: "manual", sends: "none", after_node: "", after_result: "" };

export function policyError(policy: NodePolicy): string {
  if (policy.autonomy === "auto" && (policy.sends !== "template" || !policy.after_node)) {
    return "Auto is only for a templated send after a check.";
  }
  if (policy.sends === "model" && policy.autonomy !== "ask") {
    return "An AI-written reply stays in Ask mode until a person approves it.";
  }
  return "";
}

export function policyExplanation(policy: NodePolicy): string {
  if (policy.sends === "template" && policy.autonomy === "auto") {
    const gate = policy.after_node || "the check";
    const result = policy.after_result || "clear";
    return `The first-touch template sends on its own after ${gate} is ${result}.`;
  }
  if (policy.sends === "model" && policy.autonomy === "ask") {
    return "An AI-written reply waits here until a person approves it.";
  }
  if (policy.autonomy === "ask") return "This step drafts. A person approves before it goes out.";
  if (policy.autonomy === "agent") return "This step acts on its own. Use it only when you accept that.";
  if (policy.autonomy === "auto") return "This step sends a template on its own after its check.";
  return "A person runs this step.";
}

export function placeFlowNode(
  nodes: SpecNode[],
  nodeKey: string,
  title: string,
  position: { x: number; y: number },
  id: string,
): SpecNode[] {
  return [...nodes, { id, node_key: nodeKey, kind: "flow", title, config: {}, policy: { ...MANUAL_POLICY }, x: position.x, y: position.y }];
}

export type GraphSnapshot = { nodes: SpecNode[]; edges: SpecEdge[] };

export type Removal = { ok: false; error: string } | { ok: true; nodes: SpecNode[]; edges: SpecEdge[]; asked: boolean };

export function hasDownstream(edges: SpecEdge[], id: string): boolean {
  return edges.some((edge) => edge.source === id);
}

/** Drop one step, its edges, and demote any auto-send that named it as the check. */
export function removeNode(nodes: SpecNode[], edges: SpecEdge[], id: string): Removal {
  const target = nodes.find((node) => node.id === id);
  if (!target) return { ok: false, error: "That step is not on the canvas." };
  if (target.kind === "start") return { ok: false, error: "The start step cannot be deleted." };
  const nextNodes: SpecNode[] = [];
  let asked = false;
  for (const node of nodes) {
    if (node.id === id) continue;
    const demoted = demoteIfGated(node, id);
    if (demoted.policy.autonomy !== node.policy.autonomy) asked = true;
    nextNodes.push(demoted);
  }
  const nextEdges = edges.filter((edge) => edge.source !== id && edge.target !== id);
  return { ok: true, nodes: nextNodes, edges: nextEdges, asked };
}

function demoteIfGated(node: SpecNode, removedId: string): SpecNode {
  if (node.policy.autonomy !== "auto" || node.policy.after_node !== removedId) return node;
  return { ...node, policy: { ...node.policy, autonomy: "ask" } };
}

export function connectNodes(edges: SpecEdge[], source: string, target: string): { edges: SpecEdge[]; error: string } {
  if (!source || !target) return { edges, error: "" };
  if (source === target) return { edges, error: "A step can't connect to itself." };
  if (edges.some((edge) => edge.source === source && edge.target === target)) {
    return { edges, error: "Those steps are already connected." };
  }
  return { edges: [...edges, { source, target, label: "" }], error: "" };
}

export function dropNodeKey(getData: (type: string) => string): { nodeKey: string; title: string } | null {
  const nodeKey = getData("application/northcrest-node");
  if (!nodeKey) return null;
  return { nodeKey, title: getData("application/northcrest-label") || nodeKey };
}

export function diffSpecs(left: WorkflowSpec, right: WorkflowSpec): SpecDiff {
  const leftNodes = new Map(left.nodes.map((node) => [node.id, node]));
  const rightNodes = new Map(right.nodes.map((node) => [node.id, node]));
  return {
    added_nodes: titlesOnlyIn(rightNodes, leftNodes),
    removed_nodes: titlesOnlyIn(leftNodes, rightNodes),
    changed_nodes: changedTitles(leftNodes, rightNodes),
    added_edges: edgeNamesOnlyIn(right.edges, left.edges),
    removed_edges: edgeNamesOnlyIn(left.edges, right.edges),
  };
}

export function saveFailure(body: string): { conflict: boolean; message: string; version: number | null } {
  const parsed = readBody(body);
  if (parsed.conflict) return parsed;
  return { conflict: false, message: friendly(parsed.message), version: null };
}

function titlesOnlyIn(found: Map<string, SpecNode>, other: Map<string, SpecNode>): string[] {
  return [...found.entries()].filter(([id]) => !other.has(id)).map(([, node]) => node.title);
}

function changedTitles(left: Map<string, SpecNode>, right: Map<string, SpecNode>): string[] {
  const changed: string[] = [];
  for (const [id, node] of right) {
    const before = left.get(id);
    if (before && JSON.stringify(before) !== JSON.stringify(node)) changed.push(node.title);
  }
  return changed;
}

function edgeNamesOnlyIn(found: SpecEdge[], other: SpecEdge[]): string[] {
  const known = new Set(other.map(edgeName));
  return found.map(edgeName).filter((name) => !known.has(name));
}

function edgeName(edge: SpecEdge): string {
  if (edge.label) return `${edge.source}→${edge.target} (${edge.label})`;
  return `${edge.source}→${edge.target}`;
}

function readBody(body: string): { conflict: boolean; message: string; version: number | null } {
  try {
    const parsed = JSON.parse(body) as { detail?: { message?: string; version?: number } | string };
    if (parsed.detail && typeof parsed.detail === "object" && parsed.detail.message) {
      return { conflict: true, message: parsed.detail.message, version: parsed.detail.version ?? null };
    }
    if (typeof parsed.detail === "string") return { conflict: false, message: parsed.detail, version: null };
  } catch {
    return { conflict: false, message: body, version: null };
  }
  return { conflict: false, message: body, version: null };
}

function friendly(message: string): string {
  if (message.includes("coming soon")) return "This draft has a step that can't run yet. Remove it before you turn the workflow on.";
  if (message.includes("Deactivate")) return "Turn the workflow off before you move steps.";
  if (message.includes("Speed-to-lead can't run")) return "Speed-to-lead can't run yet. You can keep editing the draft.";
  if (!message.trim()) return "Something went wrong. Your canvas is still here.";
  return message;
}
