import { describe, expect, it, vi } from "vitest";
import { ApiListenPreferenceAdapter } from "../listen/api-listen-adapter";
import { barsFromTimeDomain, levelFromTimeDomain, phaserMotion } from "../listen/levels";
import { ListenSession } from "../listen/listen-session";
import { type MicMeter, micStartFromError } from "../listen/mic-meter";
import { MockListenPreferenceAdapter } from "../listen/mock-listen-adapter";
import { isListenShortcut, openingShouldListen } from "../listen/opening";
import { BrowserSpeechInput, type RecognitionLike, type SpeechInput } from "../listen/speech-input";

class FakeMeter implements MicMeter {
  stopped = false;
  constructor(private readonly result: "live" | "blocked" | "missing") {}
  async start() {
    return this.result;
  }
  stop() {
    this.stopped = true;
  }
  bars() {
    return [0.2, 0.4, 0.6, 0.8, 1];
  }
}

class FakeSpeech implements SpeechInput {
  started = 0;
  stopped = 0;
  private onEvent: ((event: { type: "transcript"; text: string } | { type: "error"; error: "not-allowed" }) => void) | null = null;
  constructor(private readonly ok: boolean) {}
  supported() {
    return this.ok;
  }
  start(onEvent: (event: { type: "transcript"; text: string } | { type: "error"; error: "not-allowed" }) => void) {
    this.started += 1;
    this.onEvent = onEvent;
  }
  stop() {
    this.stopped += 1;
    this.onEvent = null;
  }
  emit(text: string) {
    this.onEvent?.({ type: "transcript", text });
  }
  deny() {
    this.onEvent?.({ type: "error", error: "not-allowed" });
  }
}

describe("listen session", () => {
  it("starts on the first press and stops on the second", async () => {
    const meter = new FakeMeter("live");
    const speech = new FakeSpeech(true);
    const heard: string[] = [];
    const session = new ListenSession(meter, speech, (text) => heard.push(text));
    expect(await session.toggle()).toBe("listening");
    speech.emit("What is waiting?");
    expect(heard).toEqual(["What is waiting?"]);
    expect(await session.toggle()).toBe("off");
    expect(meter.stopped).toBe(true);
    expect(speech.stopped).toBeGreaterThan(0);
  });

  it("asks for a tap when the microphone is blocked", async () => {
    const session = new ListenSession(new FakeMeter("blocked"), new FakeSpeech(true), () => undefined);
    expect(await session.start()).toBe("needs-gesture");
  });

  it("says voice input is unavailable when recognition is missing", async () => {
    const session = new ListenSession(new FakeMeter("live"), new FakeSpeech(false), () => undefined);
    expect(await session.start()).toBe("unsupported");
  });

  it("says no device when the microphone hardware is missing", async () => {
    const session = new ListenSession(new FakeMeter("missing"), new FakeSpeech(true), () => undefined);
    expect(await session.start()).toBe("no-device");
  });

  it("pauses recognition while the assistant is speaking and resumes after", async () => {
    const speech = new FakeSpeech(true);
    const session = new ListenSession(new FakeMeter("live"), speech, () => undefined);
    await session.start();
    const started = speech.started;
    session.pauseRecognition();
    session.resumeRecognition();
    expect(speech.started).toBe(started + 1);
  });
});

describe("opening and keyboard", () => {
  it("auto-starts only when the setting is on and listening is off", () => {
    expect(openingShouldListen(false, "off")).toBe(false);
    expect(openingShouldListen(true, "off")).toBe(true);
    expect(openingShouldListen(true, "listening")).toBe(false);
    expect(openingShouldListen(true, "needs-gesture")).toBe(false);
  });

  it("treats Alt+L as the listen shortcut except inside a text field", () => {
    expect(isListenShortcut({ altKey: true, metaKey: false, ctrlKey: false, key: "l", targetTag: "BUTTON" })).toBe(true);
    expect(isListenShortcut({ altKey: true, metaKey: false, ctrlKey: false, key: "L", targetTag: "DIV" })).toBe(true);
    expect(isListenShortcut({ altKey: true, metaKey: false, ctrlKey: false, key: "l", targetTag: "INPUT" })).toBe(false);
    expect(isListenShortcut({ altKey: false, metaKey: false, ctrlKey: false, key: "l", targetTag: "BUTTON" })).toBe(false);
  });
});

describe("microphone levels", () => {
  it("maps silence to zero and a loud buffer toward one", () => {
    expect(levelFromTimeDomain(new Uint8Array([128, 128, 128]))).toBe(0);
    const loud = levelFromTimeDomain(new Uint8Array([0, 255, 0, 255]));
    expect(loud).toBeGreaterThan(0.9);
    expect(barsFromTimeDomain(new Uint8Array(10).fill(128), 5)).toEqual([0, 0, 0, 0, 0]);
    expect(phaserMotion(true)).toBe("static");
    expect(phaserMotion(false)).toBe("live");
  });

  it("treats a permission error as blocked", () => {
    expect(micStartFromError({ name: "NotAllowedError" })).toBe("blocked");
    expect(micStartFromError({ name: "NotFoundError" })).toBe("missing");
  });
});

describe("browser speech input", () => {
  it("emits a final transcript and can be stopped", () => {
    const recognition = fakeRecognition();
    const Ctor = function RecognitionFactory(this: RecognitionLike) {
      return recognition;
    } as unknown as new () => RecognitionLike;
    const input = new BrowserSpeechInput(Ctor);
    const heard: string[] = [];
    input.start((event) => {
      if (event.type === "transcript") heard.push(event.text);
    });
    recognition.onresult?.({
      results: [
        { isFinal: false, 0: { transcript: "no" } },
        { isFinal: true, 0: { transcript: "  Open leads  " } },
      ],
    });
    expect(heard).toEqual(["Open leads"]);
    input.stop();
    expect(recognition.stopped).toBe(true);
  });

  it("reports unsupported when the browser has no recognizer", () => {
    const input = new BrowserSpeechInput(null);
    expect(input.supported()).toBe(false);
    const events: string[] = [];
    input.start((event) => {
      if (event.type === "error") events.push(event.error);
    });
    expect(events).toEqual(["unsupported"]);
  });
});

describe("listen preference", () => {
  it("stays off until the user turns it on", async () => {
    const adapter = new MockListenPreferenceAdapter();
    expect(await adapter.read()).toBe(false);
    expect(await adapter.save(true)).toBe(true);
    expect(await adapter.read()).toBe(true);
  });

  it("maps the API preference and does not send a tenant id", async () => {
    const request = vi.fn(async (_path: string, init?: RequestInit) => {
      if (init?.body) return { auto_activate: JSON.parse(String(init.body)).auto_activate as boolean };
      return { auto_activate: true };
    });
    const adapter = new ApiListenPreferenceAdapter(request as <T>(path: string, init?: RequestInit) => Promise<T>);
    expect(await adapter.read()).toBe(true);
    expect(await adapter.save(false)).toBe(false);
    expect(request).toHaveBeenCalledWith("v1/assistant/listen", {
      method: "PUT",
      body: JSON.stringify({ auto_activate: false }),
    });
    expect(JSON.stringify(request.mock.calls)).not.toContain("tenant_id");
  });
});

function fakeRecognition(): RecognitionLike & { stopped: boolean } {
  return {
    continuous: false,
    interimResults: false,
    lang: "",
    onresult: null,
    onerror: null,
    onend: null,
    stopped: false,
    start() {},
    stop() {
      this.stopped = true;
    },
  };
}
