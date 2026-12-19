/** Agent call: hold what you say until you have really stopped talking, then send it as one message.
 *  The browser finishes a sentence after a short breath. This waits for a longer quiet before sending. */

export const CALL_PAUSE_MS = 2200;

export class UtteranceBuffer {
  private parts: string[] = [];
  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor(
    private readonly onSend: (text: string) => void,
    private readonly pauseMs: number = CALL_PAUSE_MS,
  ) {}

  /** More words arrived. The quiet clock starts over. */
  add(text: string): void {
    const cleaned = text.trim();
    if (!cleaned) return;
    this.parts.push(cleaned);
    this.clock();
    this.timer = setTimeout(() => this.flush(), this.pauseMs);
  }

  /** Send what is held right now, if anything. */
  flush(): void {
    this.clock();
    const text = this.parts.join(" ").trim();
    this.parts = [];
    if (text) this.onSend(text);
  }

  /** Drop what is held without sending it. */
  cancel(): void {
    this.clock();
    this.parts = [];
  }

  pending(): boolean {
    return this.parts.length > 0;
  }

  private clock(): void {
    if (this.timer !== null) globalThis.clearTimeout(this.timer);
    this.timer = null;
  }
}
