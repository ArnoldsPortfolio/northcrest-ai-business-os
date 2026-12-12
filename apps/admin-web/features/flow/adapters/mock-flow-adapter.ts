import { SeededRandom, hashString } from "@/features/shared/prng";
import { buildCatalogGraph } from "../catalog";
import type { FlowGraphPort } from "../ports";
import type { FlowGraph, LivePulse, NodeActivity, NodeRun } from "../types";

type Beat = { nodeId: string; period: number; phase: number; status: LivePulse["status"] };

/** Seeded "backend". Each beat fires on a fixed period, so some nodes are always mid-glow and the demo stays alive. */
const BEATS: Beat[] = [
  { nodeId: "f4", period: 38_000, phase: 4_000, status: "ok" },
  { nodeId: "agent-qualification", period: 38_000, phase: 4_000, status: "ok" },
  { nodeId: "f5", period: 52_000, phase: 21_000, status: "ok" },
  { nodeId: "agent-scheduling", period: 52_000, phase: 21_000, status: "ok" },
  { nodeId: "f1", period: 29_000, phase: 12_000, status: "ok" },
  { nodeId: "agent-intake", period: 29_000, phase: 12_000, status: "ok" },
  { nodeId: "f2", period: 61_000, phase: 33_000, status: "ok" },
  { nodeId: "f10", period: 120_000, phase: 70_000, status: "error" },
  { nodeId: "agent-payments", period: 120_000, phase: 70_000, status: "error" },
  { nodeId: "f7", period: 90_000, phase: 50_000, status: "attention" },
  { nodeId: "agent-quoting", period: 90_000, phase: 50_000, status: "attention" },
];

const SUMMARIES = [
  "Stored a new lead and queued the first reply",
  "Scored a lead at tier B from named factors",
  "Held a slot under the database constraint",
  "Deferred an SMS that landed inside quiet hours",
  "Sent a quote link after the consent check",
  "Retried a payment link after a timeout",
];

export class MockFlowAdapter implements FlowGraphPort {
  constructor(private readonly clock: () => number = Date.now) {}

  async getGraph(): Promise<FlowGraph> {
    return buildCatalogGraph();
  }

  async getLivePulses(): Promise<LivePulse[]> {
    const now = this.clock();
    return BEATS.map((beat) => ({
      nodeId: beat.nodeId,
      status: beat.status,
      lastActivityAt: new Date(lastBeat(beat, now)).toISOString(),
      count: Math.floor((now - beat.phase) / beat.period),
    }));
  }

  async getNodeActivity(nodeId: string): Promise<NodeActivity> {
    const random = new SeededRandom(hashString(nodeId));
    const now = this.clock();
    const beat = BEATS.find((candidate) => candidate.nodeId === nodeId);
    const recentRuns: NodeRun[] = Array.from({ length: 5 }, (_, index) => ({
      id: `${nodeId}-${index}`,
      summary: SUMMARIES[random.int(0, SUMMARIES.length - 1)],
      status: index === 0 && beat ? beat.status : "ok",
      at: new Date(now - (index + 1) * random.int(70, 400) * 1000).toISOString(),
    }));
    return {
      recentRuns,
      errorCount: beat?.status === "error" ? 3 : 0,
      attentionCount: beat?.status === "attention" ? 2 : 0,
    };
  }
}

function lastBeat(beat: Beat, now: number): number {
  const cycles = Math.floor((now - beat.phase) / beat.period);
  return beat.phase + cycles * beat.period;
}
