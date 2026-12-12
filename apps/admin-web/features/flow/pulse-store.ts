import { glowIntensity, nodeStatus } from "./glow";
import type { LivePulse, NodeStatus } from "./types";

type Listener = () => void;
type Entry = { pulse: LivePulse; at: number };

/**
 * Holds the latest pulse per node. Scenes read intensity every frame without re-rendering React;
 * cards subscribe to status, which only changes when a pulse arrives or a fade ends.
 */
export class PulseStore {
  private entries = new Map<string, Entry>();
  private statuses = new Map<string, NodeStatus>();
  private listeners = new Set<Listener>();

  constructor(private readonly clock: () => number = Date.now) {}

  update(pulses: LivePulse[]): void {
    this.entries = new Map(pulses.map((pulse) => [pulse.nodeId, { pulse, at: Date.parse(pulse.lastActivityAt) }]));
    this.refresh();
  }

  intensity(nodeId: string, nowMs: number = this.clock()): number {
    const entry = this.entries.get(nodeId);
    if (!entry) return 0;
    return glowIntensity(entry.pulse.status, entry.at, nowMs);
  }

  /** An edge glows when work is happening at either end. */
  edgeIntensity(source: string, target: string, nowMs: number = this.clock()): number {
    return Math.max(this.intensity(source, nowMs), this.intensity(target, nowMs));
  }

  status(nodeId: string, nowMs: number = this.clock()): NodeStatus {
    const entry = this.entries.get(nodeId);
    if (!entry) return "ok";
    return nodeStatus(entry.pulse.status, this.intensity(nodeId, nowMs));
  }

  edgeStatus(source: string, target: string, nowMs: number = this.clock()): NodeStatus {
    const a = this.status(source, nowMs);
    const b = this.status(target, nowMs);
    if (a === "error" || b === "error") return "error";
    return a === "attention" || b === "attention" ? "attention" : "ok";
  }

  /** Recomputes the card statuses. Called after an update and once a second so fades can end. */
  refresh(nowMs: number = this.clock()): void {
    const next = new Map<string, NodeStatus>();
    for (const nodeId of this.entries.keys()) next.set(nodeId, this.status(nodeId, nowMs));
    const changed = !sameStatuses(this.statuses, next);
    this.statuses = next;
    if (changed) for (const listener of this.listeners) listener();
  }

  /** Snapshot for useSyncExternalStore. Returns a primitive so unchanged cards do not re-render. */
  statusOf = (nodeId: string): NodeStatus => this.statuses.get(nodeId) ?? "ok";

  subscribe = (listener: Listener): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  activeCount(nowMs: number = this.clock()): number {
    let count = 0;
    for (const nodeId of this.entries.keys()) if (this.intensity(nodeId, nowMs) > 0) count += 1;
    return count;
  }
}

function sameStatuses(a: Map<string, NodeStatus>, b: Map<string, NodeStatus>): boolean {
  const keys = new Set([...a.keys(), ...b.keys()]);
  for (const key of keys) if ((a.get(key) ?? "ok") !== (b.get(key) ?? "ok")) return false;
  return true;
}
