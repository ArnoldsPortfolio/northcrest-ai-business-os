/** Starts and stops mic capture plus speech recognition. One method, one outcome. */

import type { MicMeter } from "./mic-meter";
import type { ListenPhase } from "./opening";
import type { SpeechInput, SpeechInputEvent } from "./speech-input";

export class ListenSession {
  private live = false;
  private recognitionOn = false;

  constructor(
    private readonly meter: MicMeter,
    private readonly speech: SpeechInput,
    private readonly onTranscript: (text: string) => void,
    private readonly onPhase: (phase: ListenPhase) => void = () => undefined,
  ) {}

  async start(): Promise<ListenPhase> {
    if (this.live) return "listening";
    if (!this.speech.supported()) return "unsupported";
    const mic = await this.meter.start();
    if (mic === "blocked") return "needs-gesture";
    if (mic !== "live") return "no-device";
    this.live = true;
    this.beginRecognition();
    return "listening";
  }

  stop(): ListenPhase {
    this.recognitionOn = false;
    this.speech.stop();
    this.meter.stop();
    this.live = false;
    return "off";
  }

  async toggle(): Promise<ListenPhase> {
    if (this.live) return this.stop();
    return this.start();
  }

  pauseRecognition(): void {
    if (!this.live || !this.recognitionOn) return;
    this.speech.stop();
    this.recognitionOn = false;
  }

  resumeRecognition(): void {
    if (!this.live || this.recognitionOn) return;
    this.beginRecognition();
  }

  bars(): number[] {
    return this.meter.bars();
  }

  private beginRecognition(): void {
    this.recognitionOn = true;
    this.speech.start((event) => this.take(event));
  }

  private take(event: SpeechInputEvent): void {
    if (!this.live) return;
    if (event.type === "transcript") {
      this.onTranscript(event.text);
      return;
    }
    if (event.error === "unavailable") {
      // The recognizer gave up. Mark it off so the call's safety net opens it again.
      this.recognitionOn = false;
      return;
    }
    if (event.error !== "not-allowed") return;
    this.stop();
    this.onPhase("needs-gesture");
  }
}
