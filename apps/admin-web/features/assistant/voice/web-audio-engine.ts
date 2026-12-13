import { levelFromTimeDomain } from "../listen/levels";
import { type GainParam, fadePoints, scheduleFade, scheduleStop } from "./fade";
import type { ActivitySink } from "./types";

export type ClipHandle = { stop: () => void };

export interface ClipEngine {
  play(bytes: ArrayBuffer): Promise<ClipHandle>;
  prime?(): void;
}

type AudioBufferLike = { duration: number };

type SourceLike = {
  buffer: AudioBufferLike | null;
  onended: (() => void) | null;
  connect(node: unknown): void;
  start(when: number): void;
  stop(when?: number): void;
};

type GainLike = {
  gain: GainParam;
  connect(node: unknown): void;
};

export type AudioContextLike = {
  currentTime: number;
  destination: unknown;
  state?: string;
  resume?: () => Promise<void>;
  decodeAudioData(bytes: ArrayBuffer): Promise<AudioBufferLike>;
  createBufferSource(): SourceLike;
  createGain(): GainLike;
  close(): Promise<void> | void;
};

export class WebAudioClipEngine implements ClipEngine {
  private readonly contextFactory: () => AudioContextLike;
  private live: AudioContextLike | null = null;

  constructor(
    contextFactory?: () => AudioContextLike,
    private readonly activity?: ActivitySink,
  ) {
    this.contextFactory = contextFactory ?? browserAudioContext;
  }

  private context(): AudioContextLike {
    if (this.live === null || closed(this.live)) this.live = this.contextFactory();
    return this.live;
  }

  /** Call this from the send click, before any await, so the context is allowed to play. */
  prime(): void {
    const ctx = this.context();
    if (ctx.state === "suspended" && ctx.resume) void ctx.resume();
  }

  async play(bytes: ArrayBuffer): Promise<ClipHandle> {
    const ctx = this.context();
    if (ctx.state === "suspended" && ctx.resume) await ctx.resume();
    const buffer = await ctx.decodeAudioData(bytes.slice(0));
    const source = ctx.createBufferSource();
    const gain = ctx.createGain();
    source.buffer = buffer;
    source.connect(gain);
    const poll = connectActivity(ctx, gain, this.activity);
    if (!poll) gain.connect(ctx.destination);
    if (this.activity && !poll) this.activity.speaking(0);
    const start = ctx.currentTime;
    scheduleFade(gain.gain, start, fadePoints(buffer.duration));
    source.start(start);
    source.stop(start + buffer.duration);
    let closed = false;
    const finish = () => {
      if (closed) return;
      closed = true;
      poll?.cancel();
      this.activity?.idle();
    };
    source.onended = finish;
    return {
      stop() {
        const end = scheduleStop(gain.gain, ctx.currentTime);
        try {
          source.stop(end);
        } catch {
          // The buffer already reached its scheduled end.
        }
        finish();
      },
    };
  }
}

type AnalyserLike = {
  fftSize: number;
  getByteTimeDomainData(buffer: Uint8Array): void;
  connect(node: unknown): void;
};

function connectActivity(ctx: AudioContextLike, gain: GainLike, activity?: ActivitySink): { cancel: () => void } | null {
  if (!activity) return null;
  const factory = ctx as AudioContextLike & { createAnalyser?: () => AnalyserLike };
  if (!factory.createAnalyser) return null;
  const analyser = factory.createAnalyser();
  analyser.fftSize = 256;
  gain.connect(analyser);
  analyser.connect(ctx.destination);
  return pollLevel(analyser, activity);
}

function pollLevel(analyser: AnalyserLike, activity: ActivitySink): { cancel: () => void } {
  const data = new Uint8Array(analyser.fftSize);
  const handle = { frame: 0 };
  const tick = () => {
    analyser.getByteTimeDomainData(data);
    activity.speaking(levelFromTimeDomain(data));
    handle.frame = requestAnimationFrame(tick);
  };
  handle.frame = requestAnimationFrame(tick);
  return { cancel: () => cancelAnimationFrame(handle.frame) };
}

export function browserAudioContext(): AudioContextLike {
  return new window.AudioContext() as unknown as AudioContextLike;
}

function closed(ctx: AudioContextLike): boolean {
  return ctx.state === "closed";
}
