import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BrowserSpeechInput, type RecognitionLike } from "../listen/speech-input";
import { BrowserSpeech } from "../voice/browser-speech";
import { ReplyPlayer } from "../voice/reply-player";

class FakeUtterance {
  onend: (() => void) | null = null;
  onerror: (() => void) | null = null;
  volume = 1;
  lang = "";
  constructor(public text: string) {}
}

function fakeSynth() {
  const spoken: FakeUtterance[] = [];
  const synth = {
    speaking: false,
    pending: false,
    cancel: vi.fn(() => {
      synth.speaking = false;
      synth.pending = false;
    }),
    resume: vi.fn(),
    speak: vi.fn((utter: FakeUtterance) => {
      spoken.push(utter);
      synth.speaking = true;
    }),
  };
  return { synth, spoken };
}

function installWindow(synth: unknown) {
  vi.stubGlobal("window", {
    speechSynthesis: synth,
    SpeechSynthesisUtterance: FakeUtterance,
    setInterval: globalThis.setInterval,
    clearInterval: globalThis.clearInterval,
    setTimeout: globalThis.setTimeout,
  });
}

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("browser speech fallback", () => {
  it("speaks right away when nothing is queued, and reports the end", () => {
    const { synth, spoken } = fakeSynth();
    installWindow(synth);
    const ended = vi.fn();
    new BrowserSpeech().speak("Hello there", ended);
    expect(spoken).toHaveLength(1);
    expect(spoken[0].text).toBe("Hello there");
    expect(synth.cancel).not.toHaveBeenCalled();
    spoken[0].onend?.();
    expect(ended).toHaveBeenCalledTimes(1);
  });

  it("waits a beat after cancelling a busy voice so Chrome does not drop the new line", () => {
    const { synth, spoken } = fakeSynth();
    synth.speaking = true;
    installWindow(synth);
    new BrowserSpeech().speak("Second line");
    expect(synth.cancel).toHaveBeenCalled();
    expect(spoken).toHaveLength(0);
    vi.advanceTimersByTime(100);
    expect(spoken.map((item) => item.text)).toEqual(["Second line"]);
  });

  it("ends the turn when the browser errors, so listening can resume", () => {
    const { synth, spoken } = fakeSynth();
    installWindow(synth);
    const ended = vi.fn();
    new BrowserSpeech().speak("Hi", ended);
    spoken[0].onerror?.();
    spoken[0].onend?.();
    expect(ended).toHaveBeenCalledTimes(1);
  });

  it("ends the turn even if the browser never fires an end event", () => {
    const { synth } = fakeSynth();
    installWindow(synth);
    const ended = vi.fn();
    new BrowserSpeech().speak("Hi", ended);
    synth.speaking = false;
    vi.advanceTimersByTime(3000);
    expect(ended).toHaveBeenCalledTimes(1);
  });

  it("unlocks speech with a silent line and ignores a busy voice", () => {
    const { synth, spoken } = fakeSynth();
    installWindow(synth);
    new BrowserSpeech().prime();
    expect(spoken).toHaveLength(1);
    expect(spoken[0].volume).toBe(0);
    new BrowserSpeech().prime();
    expect(spoken).toHaveLength(1);
  });
});

describe("reply player priming", () => {
  it("primes both the audio engine and the browser voice from one click", () => {
    const engine = { play: vi.fn(), prime: vi.fn() };
    const fallback = { speak: vi.fn(), cancel: vi.fn(), prime: vi.fn() };
    const player = new ReplyPlayer({ status: vi.fn(), speak: vi.fn() } as never, fallback, engine);
    player.prime();
    expect(engine.prime).toHaveBeenCalledTimes(1);
    expect(fallback.prime).toHaveBeenCalledTimes(1);
  });
});

describe("recognition keeps going", () => {
  function recognition(failStarts: number) {
    const state = { starts: 0, tries: 0 };
    const object: RecognitionLike = {
      continuous: false,
      interimResults: false,
      lang: "",
      onresult: null,
      onerror: null,
      onend: null,
      start() {
        state.tries += 1;
        if (state.tries > 1 && state.tries <= 1 + failStarts) throw new Error("InvalidStateError");
        state.starts += 1;
      },
      stop() {},
    };
    return { object, state };
  }

  it("starts again after the browser ends it, even if the first restart is refused", () => {
    const { object, state } = recognition(2);
    const input = new BrowserSpeechInput(function Factory() {
      return object;
    } as unknown as new () => RecognitionLike);
    input.start(() => undefined);
    expect(state.starts).toBe(1);
    object.onend?.();
    vi.advanceTimersByTime(5000);
    expect(state.starts).toBe(2);
  });

  it("says so when it cannot start again", () => {
    const { object } = recognition(99);
    const input = new BrowserSpeechInput(function Factory() {
      return object;
    } as unknown as new () => RecognitionLike);
    const errors: string[] = [];
    input.start((event) => {
      if (event.type === "error") errors.push(event.error);
    });
    object.onend?.();
    vi.advanceTimersByTime(20000);
    expect(errors).toEqual(["unavailable"]);
  });

  it("does not restart after stop", () => {
    const { object, state } = recognition(0);
    const input = new BrowserSpeechInput(function Factory() {
      return object;
    } as unknown as new () => RecognitionLike);
    input.start(() => undefined);
    input.stop();
    object.onend?.();
    vi.advanceTimersByTime(5000);
    expect(state.starts).toBe(1);
  });
});
