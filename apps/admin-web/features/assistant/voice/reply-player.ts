import type { SpeechFallback } from "./browser-speech";
import type { VoicePort } from "./ports";
import type { ActivitySink, VoiceStatus } from "./types";
import type { ClipEngine } from "./web-audio-engine";

export type PlaybackEngine = "muted" | "browser" | "elevenlabs";

export class ReplyPlayer {
  private handle: { stop: () => void } | null = null;
  private generation = 0;
  enabled = true;
  /** Why the last reply was read by the browser voice instead of Hailey. Empty when Hailey spoke. */
  lastProblem = "";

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
      this.lastProblem = "Hailey's voice is not connected: ELEVENLABS_API_KEY is not set on the API service.";
      this.speakInBrowser(cleaned);
      return "browser";
    }
    try {
      const bytes = await this.voice.speak(cleaned);
      if (generation !== this.generation) return "muted";
      this.handle = await this.engine.play(bytes);
      this.lastProblem = "";
      return "elevenlabs";
    } catch (caught) {
      if (generation !== this.generation) return "muted";
      this.lastProblem = caught instanceof Error && caught.message ? caught.message : "Hailey's voice could not be played.";
      this.speakInBrowser(cleaned);
      return "browser";
    }
  }

  private speakInBrowser(text: string): void {
    if (this.fallback.canSpeak && !this.fallback.canSpeak()) {
      this.lastProblem = `${this.lastProblem} This browser cannot read replies aloud either, so you will hear nothing.`.trim();
    }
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
