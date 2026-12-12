import type { FlowEdge, FlowGraph, FlowNode } from "./types";

export type Link = { nodeId: string; title: string; label: string };

export type NodePanelView = {
  node: FlowNode;
  ownerLabel: string;
  inputs: Link[];
  outputs: Link[];
  logsHref: string;
};

function titleOf(graph: FlowGraph, id: string): string {
  return graph.nodes.find((node) => node.id === id)?.title ?? id;
}

function link(graph: FlowGraph, edge: FlowEdge, otherId: string): Link {
  return { nodeId: otherId, title: titleOf(graph, otherId), label: edge.label };
}

/** The agent behind a node: the node itself for agents, the declared owner for flows. */
export function ownerOf(graph: FlowGraph, node: FlowNode): FlowNode | null {
  if (node.kind === "agent") return node;
  return graph.nodes.find((candidate) => candidate.id === node.ownerAgentId) ?? null;
}

export function agentKeyFor(agent: FlowNode): string {
  return agent.id
    .replace(/^agent-/, "")
    .replace("followup", "follow_up")
    .replace("summary", "manager_summary");
}

export function buildPanelView(graph: FlowGraph, nodeId: string): NodePanelView | null {
  const node = graph.nodes.find((candidate) => candidate.id === nodeId);
  if (!node) return null;
  const owner = ownerOf(graph, node);
  const ownerEdges = (edge: FlowEdge) => edge.label !== "owns";
  const inputs = graph.edges.filter((edge) => edge.target === node.id && ownerEdges(edge)).map((edge) => link(graph, edge, edge.source));
  const outputs = graph.edges.filter((edge) => edge.source === node.id && ownerEdges(edge)).map((edge) => link(graph, edge, edge.target));
  return {
    node,
    ownerLabel: owner ? owner.title : "Supervisor (shared)",
    inputs,
    outputs,
    logsHref: owner ? `/agents?agent=${agentKeyFor(owner)}` : "/agents",
  };
}

export function validateGraph(graph: FlowGraph): string[] {
  const ids = new Set(graph.nodes.map((node) => node.id));
  const problems: string[] = [];
  if (ids.size !== graph.nodes.length) problems.push("duplicate node id");
  for (const edge of graph.edges) {
    if (!ids.has(edge.source) || !ids.has(edge.target)) problems.push(`dangling edge ${edge.id}`);
  }
  return problems;
}

/** Inverse of agentKeyFor, so the Agents page can link back to the agent's node. */
export function nodeIdForAgentKey(key: string): string {
  return `agent-${key.replace("follow_up", "followup").replace("manager_summary", "summary")}`;
}
