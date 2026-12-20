export interface SpeechFallback {
  speak(text: string, onend?: () => void): void;
  cancel(): void;
  /** Call from a click so the browser allows speech later, when a reply arrives with no click. */
  prime?(): void;
  /** False when this browser has no speech at all, so a reply would be silent. */
  canSpeak?(): boolean;
}

const START_GRACE_MS = 1500;
const WATCH_MS = 400;
const SETTLE_MS = 60;

/** The desk's existing browser voice. Used when ElevenLabs is not configured, or when it fails. */
export class BrowserSpeech implements SpeechFallback {
  private stopWatching: (() => void) | null = null;

  speak(text: string, onend?: () => void): void {
    const synth = this.synthesis();
    const Utterance = typeof window === "undefined" ? undefined : window.SpeechSynthesisUtterance;
    if (!synth || !Utterance) {
      onend?.();
      return;
    }
    this.stopWatching?.();
    // Chrome drops a speak() that comes right after cancel(), so only cancel when something is queued, then wait a beat.
    const busy = synth.speaking || synth.pending;
    if (busy) synth.cancel();
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      this.stopWatching?.();
      this.stopWatching = null;
      onend?.();
    };
    const begin = () => {
      const utter = new Utterance(text);
      utter.lang = "en-US";
      utter.volume = 1;
      utter.onend = finish;
      utter.onerror = finish;
      synth.resume();
      synth.speak(utter);
      this.stopWatching = watchUntilSilent(synth, finish);
    };
    if (busy) window.setTimeout(begin, SETTLE_MS);
    else begin();
  }

  canSpeak(): boolean {
    return this.synthesis() !== null && typeof window.SpeechSynthesisUtterance !== "undefined";
  }

  cancel(): void {
    this.stopWatching?.();
    this.stopWatching = null;
    this.synthesis()?.cancel();
  }

  prime(): void {
    const synth = this.synthesis();
    const Utterance = typeof window === "undefined" ? undefined : window.SpeechSynthesisUtterance;
    if (!synth || !Utterance || synth.speaking || synth.pending) return;
    const quiet = new Utterance(" ");
    quiet.volume = 0;
    synth.speak(quiet);
  }

  private synthesis(): SpeechSynthesis | null {
    if (typeof window === "undefined" || !window.speechSynthesis) return null;
    return window.speechSynthesis;
  }
}

/** Some browsers never fire the end event. Without this the desk would think the agent is still talking and never listen again. */
function watchUntilSilent(synth: SpeechSynthesis, finish: () => void): () => void {
  const startedAt = Date.now();
  const timer = window.setInterval(() => {
    if (synth.speaking || synth.pending) return;
    if (Date.now() - startedAt < START_GRACE_MS) return;
    finish();
  }, WATCH_MS);
  return () => window.clearInterval(timer);
}
