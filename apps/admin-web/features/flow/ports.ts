import type { FlowGraph, LivePulse, NodeActivity } from "./types";

export interface FlowGraphPort {
  getGraph(): Promise<FlowGraph>;
  /** Polled every few seconds. Rows come from agent_activity. */
  getLivePulses(): Promise<LivePulse[]>;
  getNodeActivity(nodeId: string): Promise<NodeActivity>;
}
