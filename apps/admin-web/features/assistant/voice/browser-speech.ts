export interface SpeechFallback {
  speak(text: string, onend?: () => void): void;
  cancel(): void;
}

/** The desk's existing browser voice. Used when ElevenLabs is not configured. */
export class BrowserSpeech implements SpeechFallback {
  speak(text: string, onend?: () => void): void {
    const synth = this.synthesis();
    const Utterance = typeof window === "undefined" ? undefined : window.SpeechSynthesisUtterance;
    if (!synth || !Utterance) {
      onend?.();
      return;
    }
    synth.cancel();
    const utter = new Utterance(text);
    utter.onend = () => onend?.();
    synth.speak(utter);
  }

  cancel(): void {
    this.synthesis()?.cancel();
  }

  private synthesis(): SpeechSynthesis | null {
    if (typeof window === "undefined" || !window.speechSynthesis) return null;
    return window.speechSynthesis;
  }
}
