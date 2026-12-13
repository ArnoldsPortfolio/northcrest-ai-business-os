import { type GainParam, fadePoints, scheduleFade, scheduleStop } from "./fade";

export type ClipHandle = { stop: () => void };

export interface ClipEngine {
  play(bytes: ArrayBuffer): Promise<ClipHandle>;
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
  constructor(private readonly contextFactory: () => AudioContextLike = browserAudioContext) {}

  async play(bytes: ArrayBuffer): Promise<ClipHandle> {
    const ctx = this.contextFactory();
    if (ctx.state === "suspended" && ctx.resume) await ctx.resume();
    const buffer = await ctx.decodeAudioData(bytes.slice(0));
    const source = ctx.createBufferSource();
    const gain = ctx.createGain();
    source.buffer = buffer;
    source.connect(gain);
    gain.connect(ctx.destination);
    const start = ctx.currentTime;
    scheduleFade(gain.gain, start, fadePoints(buffer.duration));
    source.start(start);
    source.stop(start + buffer.duration);
    source.onended = () => {
      void ctx.close();
    };
    return {
      stop() {
        const end = scheduleStop(gain.gain, ctx.currentTime);
        try {
          source.stop(end);
        } catch {
          // The buffer already reached its scheduled end.
        }
      },
    };
  }
}

function browserAudioContext(): AudioContextLike {
  return new window.AudioContext() as unknown as AudioContextLike;
}
