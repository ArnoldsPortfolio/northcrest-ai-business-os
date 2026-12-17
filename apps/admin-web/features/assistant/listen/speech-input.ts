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

const RESTART_FIRST_MS = 150;
const RESTART_RETRY_MS = 500;
const RESTART_TRIES = 6;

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
    recognition.onend = () => this.restart(0);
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

  /** Browsers end recognition on their own (silence, a hiccup). Start it again, a few times if the first try is refused. */
  private restart(attempt = 0): void {
    if (!this.running || !this.recognition) return;
    const recognition = this.recognition;
    globalThis.setTimeout(
      () => {
        if (!this.running || this.recognition !== recognition) return;
        try {
          recognition.start();
        } catch {
          if (attempt < RESTART_TRIES) this.restart(attempt + 1);
          else {
            this.running = false;
            this.onEvent?.({ type: "error", error: "unavailable" });
          }
        }
      },
      attempt === 0 ? RESTART_FIRST_MS : RESTART_RETRY_MS,
    );
  }
}

export function browserRecognitionCtor(): RecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const host = window as Window & { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return host.SpeechRecognition || host.webkitSpeechRecognition || null;
}
