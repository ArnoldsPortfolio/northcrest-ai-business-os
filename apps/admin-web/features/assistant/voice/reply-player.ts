import type { SpeechFallback } from "./browser-speech";
import type { VoicePort } from "./ports";
import type { ActivitySink, VoiceStatus } from "./types";
import type { ClipEngine } from "./web-audio-engine";

export type PlaybackEngine = "muted" | "browser" | "elevenlabs";

export class ReplyPlayer {
  private handle: { stop: () => void } | null = null;
  private generation = 0;
  enabled = true;

  constructor(
    private readonly voice: VoicePort,
    private readonly fallback: SpeechFallback,
    private readonly engine: ClipEngine,
    private readonly activity?: ActivitySink,
  ) {}

  stop(): void {
    this.generation += 1;
    this.handle?.stop();
    this.handle = null;
    this.fallback.cancel();
    this.activity?.idle();
  }

  setEnabled(enabled: boolean): void {
    this.enabled = enabled;
    if (!enabled) this.stop();
  }

  prime(): void {
    this.engine.prime?.();
    this.fallback.prime?.();
  }

  async play(text: string): Promise<PlaybackEngine> {
    this.stop();
    const cleaned = text.trim();
    if (!this.enabled || !cleaned) return "muted";
    const generation = this.generation;
    const status = await this.readStatus();
    if (generation !== this.generation) return "muted";
    if (!status?.available) {
      this.speakInBrowser(cleaned);
      return "browser";
    }
    try {
      const bytes = await this.voice.speak(cleaned);
      if (generation !== this.generation) return "muted";
      this.handle = await this.engine.play(bytes);
      return "elevenlabs";
    } catch {
      if (generation !== this.generation) return "muted";
      this.speakInBrowser(cleaned);
      return "browser";
    }
  }

  private speakInBrowser(text: string): void {
    this.activity?.speaking(0);
    this.fallback.speak(text, () => this.activity?.idle());
  }

  private async readStatus(): Promise<VoiceStatus | null> {
    try {
      return await this.voice.status();
    } catch {
      return null;
    }
  }
}
