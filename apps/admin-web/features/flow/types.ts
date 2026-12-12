import type { ActivityStatus } from "@/features/shared/activity";
import type { Sector } from "@/features/shared/sectors";

export type FlowNodeKind = "flow" | "agent" | "data";

export type FlowNode = {
  id: string;
  title: string;
  /** Shorter label for the card face when the full title does not fit. */
  shortTitle?: string;
  subtitle: string;
  kind: FlowNodeKind;
  sector: Sector;
  iconKey: string;
  description: string;
  /** Agent that owns this flow, as declared by the API studio payload. Null means the supervisor routes it. */
  ownerAgentId: string | null;
  /** Grid cell. Agents use fractional columns so ten of them fit across the top lane. */
  col: number;
  row: number;
};

export type FlowEdge = { id: string; source: string; target: string; label: string };
export type FlowGraph = { nodes: FlowNode[]; edges: FlowEdge[] };

/** Latest backend activity for one node. Flow nodes inherit the pulse of the agent that owns them. */
export type LivePulse = { nodeId: string; status: ActivityStatus; lastActivityAt: string; count: number };

export type NodeRun = { id: string; summary: string; status: ActivityStatus; at: string };
export type NodeActivity = { recentRuns: NodeRun[]; errorCount: number; attentionCount: number };

/** What the card shows: errors and warnings win, everything else reads as healthy. */
export type NodeStatus = "ok" | "attention" | "error";
