/**
 * Browser speech recognition. The server SpeechToTextPort takes an audio clip and has no adapter.
 * This port is the desk's voice-in path. When the browser has no recognizer, start reports unsupported.
 */

export type SpeechInputEvent =
  | { type: "transcript"; text: string }
  | { type: "error"; error: "not-allowed" | "unsupported" | "unavailable" };

export interface SpeechInput {
  supported(): boolean;
  start(onEvent: (event: SpeechInputEvent) => void): void;
  stop(): void;
}

type RecognitionResult = { isFinal: boolean; 0: { transcript: string } };

type RecognitionEvent = { results: ArrayLike<RecognitionResult> };

type RecognitionError = { error: string };

export type RecognitionLike = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: ((event: RecognitionError) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
};

export type RecognitionCtor = new () => RecognitionLike;

export class BrowserSpeechInput implements SpeechInput {
  private recognition: RecognitionLike | null = null;
  private running = false;
  private onEvent: ((event: SpeechInputEvent) => void) | null = null;

  constructor(private readonly ctor: RecognitionCtor | null = browserRecognitionCtor()) {}

  supported(): boolean {
    return this.ctor !== null;
  }

  start(onEvent: (event: SpeechInputEvent) => void): void {
    this.stop();
    if (!this.ctor) {
      onEvent({ type: "error", error: "unsupported" });
      return;
    }
    const recognition = new this.ctor();
    recognition.continuous = true;
    recognition.interimResults = false;
    recognition.lang = "en-US";
    recognition.onresult = (event) => this.publish(event);
    recognition.onerror = (event) => this.fail(event.error);
    recognition.onend = () => this.restart();
    this.recognition = recognition;
    this.onEvent = onEvent;
    this.running = true;
    recognition.start();
  }

  stop(): void {
    this.running = false;
    const recognition = this.recognition;
    this.recognition = null;
    this.onEvent = null;
    if (!recognition) return;
    recognition.onend = null;
    try {
      recognition.stop();
    } catch {
      // The recognizer was already stopped.
    }
  }

  private publish(event: RecognitionEvent): void {
    const results = event.results;
    const last = results[results.length - 1];
    if (!last?.isFinal) return;
    const text = last[0].transcript.trim();
    if (!text) return;
    this.onEvent?.({ type: "transcript", text });
  }

  private fail(code: string): void {
    if (code === "no-speech" || code === "aborted") return;
    if (code === "not-allowed" || code === "service-not-allowed") {
      this.onEvent?.({ type: "error", error: "not-allowed" });
      return;
    }
    this.onEvent?.({ type: "error", error: "unavailable" });
  }

  private restart(): void {
    if (!this.running || !this.recognition) return;
    try {
      this.recognition.start();
    } catch {
      this.running = false;
    }
  }
}

export function browserRecognitionCtor(): RecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const host = window as Window & { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return host.SpeechRecognition || host.webkitSpeechRecognition || null;
}
