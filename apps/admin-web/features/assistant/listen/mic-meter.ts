/** Microphone level for the visualizer. Speech recognition is a separate port. */

import { barsFromTimeDomain, boostLevel } from "./levels";

export type MicStart = "live" | "blocked" | "missing";

export interface MicMeter {
  start(): Promise<MicStart>;
  stop(): void;
  bars(): number[];
}

const SILENT = [0, 0, 0, 0, 0];

type AnalyserLike = {
  fftSize: number;
  getByteTimeDomainData(buffer: Uint8Array): void;
  connect(node: unknown): void;
};

type MeterContext = {
  createMediaStreamSource(stream: MediaStream): { connect(node: unknown): void };
  createAnalyser(): AnalyserLike;
  close(): Promise<void> | void;
  resume?(): Promise<void> | void;
  state?: string;
};

export class AnalyserMicMeter implements MicMeter {
  private stream: MediaStream | null = null;
  private context: MeterContext | null = null;
  private analyser: AnalyserLike | null = null;
  private buffer = new Uint8Array(0);

  constructor(private readonly contextFactory: () => MeterContext = browserMeterContext) {}

  async start(): Promise<MicStart> {
    this.stop();
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) return "missing";
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (error) {
      return micStartFromError(error);
    }
    const context = this.contextFactory();
    const source = context.createMediaStreamSource(this.stream);
    const analyser = context.createAnalyser();
    analyser.fftSize = 256;
    source.connect(analyser);
    // A context made after an await can start suspended (Safari, some Chrome). A suspended one reads flat silence.
    if (context.state === "suspended") {
      try {
        await context.resume?.();
      } catch {
        // The bars stay flat, but listening still works.
      }
    }
    this.context = context;
    this.analyser = analyser;
    this.buffer = new Uint8Array(analyser.fftSize);
    return "live";
  }

  stop(): void {
    const tracks = this.stream?.getTracks() ?? [];
    for (const track of tracks) track.stop();
    this.stream = null;
    this.analyser = null;
    const context = this.context;
    this.context = null;
    if (!context) return;
    void context.close();
  }

  bars(): number[] {
    if (!this.analyser) return SILENT.slice();
    this.analyser.getByteTimeDomainData(this.buffer);
    return barsFromTimeDomain(this.buffer, 5).map(boostLevel);
  }
}

export function micStartFromError(error: unknown): MicStart {
  if (!error || typeof error !== "object" || !("name" in error)) return "missing";
  const name = String(error.name);
  if (name === "NotAllowedError" || name === "SecurityError" || name === "PermissionDeniedError") return "blocked";
  return "missing";
}

function browserMeterContext(): MeterContext {
  return new window.AudioContext() as unknown as MeterContext;
}
