import { describe, expect, it, vi } from "vitest";
import { ApiVoiceAdapter } from "../voice/api-voice-adapter";
import { type GainParam, fadePoints, scheduleFade, scheduleStop } from "../voice/fade";
import type { VoicePort } from "../voice/ports";
import { ReplyPlayer } from "../voice/reply-player";
import type { VoiceStatus } from "../voice/types";
import { type AudioContextLike, type ClipEngine, WebAudioClipEngine } from "../voice/web-audio-engine";

const HAILEY = "VrUPKj92idNr4XrmO032";

function availableStatus(available = true): VoiceStatus {
  return {
    available,
    fallback: "browser",
    modelId: "eleven_multilingual_v2",
    defaultVoiceId: HAILEY,
    voices: [{ id: HAILEY, name: "Hailey" }],
  };
}

function bytesOf(values: number[]): ArrayBuffer {
  return new Uint8Array(values).buffer;
}

function silentFallback() {
  const spoken: string[] = [];
  return {
    spoken,
    speak(text: string) {
      spoken.push(text);
    },
    cancel() {
      spoken.push("cancel");
    },
  };
}

describe("fade ramps", () => {
  it("starts at silence, rises, and returns to silence", () => {
    const points = fadePoints(4);
    expect(points[0]).toEqual({ at: 0, gain: 0 });
    expect(points[1]).toEqual({ at: 0.08, gain: 1 });
    expect(points[2].gain).toBe(1);
    expect(points[3]).toEqual({ at: 4, gain: 0 });
    const calls: string[] = [];
    const gain: GainParam = {
      value: 0,
      setValueAtTime(value, time) {
        calls.push(`set ${value} @ ${time}`);
      },
      linearRampToValueAtTime(value, time) {
        calls.push(`ramp ${value} @ ${time}`);
      },
      cancelScheduledValues(time) {
        calls.push(`cancel @ ${time}`);
      },
    };
    scheduleFade(gain, 0, points);
    expect(calls[0]).toBe("set 0 @ 0");
    expect(calls).toContain("ramp 1 @ 0.08");
    expect(calls.at(-1)).toBe("ramp 0 @ 4");
    calls.length = 0;
    gain.value = 1;
    const end = scheduleStop(gain, 1.5);
    expect(end).toBeCloseTo(1.58);
    expect(calls[0]).toBe("cancel @ 1.5");
    expect(calls.at(-1)).toBe("ramp 0 @ 1.58");
  });
});

describe("reply player", () => {
  it("plays ElevenLabs audio when voice is available", async () => {
    const played: number[] = [];
    const engine: ClipEngine = {
      async play(bytes) {
        played.push(bytes.byteLength);
        return { stop() {} };
      },
    };
    const voice: VoicePort = {
      status: async () => availableStatus(),
      speak: async () => bytesOf([1, 2, 3, 4]),
    };
    const fallback = silentFallback();
    const player = new ReplyPlayer(voice, fallback, engine);
    expect(await player.play("Open leads: 2.")).toBe("elevenlabs");
    expect(played).toEqual([4]);
    expect(fallback.spoken).toEqual(["cancel"]);
  });

  it("uses browser speech when the key is missing", async () => {
    const engine: ClipEngine = {
      async play() {
        throw new Error("should not decode");
      },
    };
    const voice: VoicePort = {
      status: async () => availableStatus(false),
      speak: async () => {
        throw new Error("should not speak");
      },
    };
    const fallback = silentFallback();
    const player = new ReplyPlayer(voice, fallback, engine);
    expect(await player.play("Open leads: 2.")).toBe("browser");
    expect(fallback.spoken).toEqual(["cancel", "Open leads: 2."]);
  });

  it("falls back when the speak call reports voice unavailable", async () => {
    const voice: VoicePort = {
      status: async () => availableStatus(true),
      speak: async () => {
        throw new Error("Voice unavailable");
      },
    };
    const fallback = silentFallback();
    const player = new ReplyPlayer(voice, fallback, {
      async play() {
        return { stop() {} };
      },
    });
    expect(await player.play("Hello")).toBe("browser");
    expect(fallback.spoken).toEqual(["cancel", "Hello"]);
  });

  it("does not speak while muted", async () => {
    const speak = vi.fn();
    const voice: VoicePort = { status: async () => availableStatus(), speak };
    const fallback = silentFallback();
    const player = new ReplyPlayer(voice, fallback, {
      async play() {
        return { stop() {} };
      },
    });
    player.setEnabled(false);
    expect(await player.play("Hello")).toBe("muted");
    expect(speak).not.toHaveBeenCalled();
    expect(fallback.spoken).toEqual(["cancel", "cancel"]);
  });

  it("stops the clip that is already playing when a new reply starts", async () => {
    const stops: string[] = [];
    let n = 0;
    const engine: ClipEngine = {
      async play() {
        n += 1;
        const id = String(n);
        return { stop: () => stops.push(id) };
      },
    };
    const voice: VoicePort = {
      status: async () => availableStatus(),
      speak: async () => bytesOf([1]),
    };
    const player = new ReplyPlayer(voice, silentFallback(), engine);
    await player.play("first");
    await player.play("second");
    expect(stops).toEqual(["1"]);
  });

  it("drops an older reply once a newer one is requested", async () => {
    const speaks: Array<(bytes: ArrayBuffer) => void> = [];
    const voice: VoicePort = {
      status: async () => availableStatus(),
      speak: () => new Promise((resolve) => speaks.push(resolve)),
    };
    const played: number[] = [];
    const engine: ClipEngine = {
      async play(bytes) {
        played.push(bytes.byteLength);
        return { stop() {} };
      },
    };
    const fallback = silentFallback();
    const player = new ReplyPlayer(voice, fallback, engine);
    const first = player.play("first reply");
    const second = player.play("second reply");
    await vi.waitFor(() => expect(speaks.length).toBe(1));
    speaks[0](bytesOf([9, 9]));
    expect(await first).toBe("muted");
    expect(await second).toBe("elevenlabs");
    expect(played).toEqual([2]);
    expect(fallback.spoken.filter((line) => line !== "cancel")).toEqual([]);
  });
});

describe("web audio engine", () => {
  it("ramps the gain up and back down across the clip", async () => {
    const calls: string[] = [];
    const gain: GainParam = {
      value: 0,
      setValueAtTime(value, time) {
        calls.push(`set ${value} @ ${time}`);
      },
      linearRampToValueAtTime(value, time) {
        calls.push(`ramp ${value} @ ${time}`);
      },
      cancelScheduledValues(time) {
        calls.push(`cancel @ ${time}`);
      },
    };
    let stoppedAt: number | undefined;
    const ctx: AudioContextLike = {
      currentTime: 0,
      destination: {},
      state: "running",
      async decodeAudioData() {
        return { duration: 4 };
      },
      createBufferSource() {
        return {
          buffer: null,
          onended: null,
          connect() {},
          start() {},
          stop(when) {
            stoppedAt = when;
          },
        };
      },
      createGain() {
        return { gain, connect() {} };
      },
      close() {},
    };
    const handle = await new WebAudioClipEngine(() => ctx).play(bytesOf([1, 2, 3]));
    expect(calls[0]).toBe("set 0 @ 0");
    expect(calls).toContain("ramp 1 @ 0.08");
    expect(calls.at(-1)).toBe("ramp 0 @ 4");
    expect(stoppedAt).toBe(4);
    calls.length = 0;
    ctx.currentTime = 1;
    gain.value = 0.6;
    handle.stop();
    expect(calls[0]).toBe("cancel @ 1");
    expect(calls.at(-1)).toBe("ramp 0 @ 1.08");
  });
});

describe("api voice adapter", () => {
  it("posts the reply text and returns audio bytes without a key", async () => {
    const audio = new Uint8Array([0xff, 0xfb, 0x90]);
    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        return new Response(audio, { status: 200, headers: { "content-type": "audio/mpeg" } });
      }
      return new Response(
        JSON.stringify({
          available: true,
          fallback: "browser",
          model_id: "eleven_multilingual_v2",
          default_voice_id: HAILEY,
          voices: [{ id: HAILEY, name: "Hailey" }],
        }),
        { status: 200, headers: { "content-type": "application/json" } },
      );
    });
    const adapter = new ApiVoiceAdapter(fetchImpl);
    const status = await adapter.status();
    expect(status).toMatchObject({ available: true, modelId: "eleven_multilingual_v2", defaultVoiceId: HAILEY });
    const clip = await adapter.speak("Open leads: 2.");
    expect([...new Uint8Array(clip)]).toEqual([0xff, 0xfb, 0x90]);
    const post = fetchImpl.mock.calls.find((call) => call[1]?.method === "POST");
    const body = JSON.parse(String(post?.[1]?.body));
    expect(body).toEqual({ text: "Open leads: 2.", voice_id: null });
    expect(JSON.stringify(post?.[1]?.headers)).not.toMatch(/xi-api-key|ELEVENLABS/i);
  });

  it("throws when the endpoint reports voice unavailable", async () => {
    const fetchImpl = vi.fn(async () => new Response(JSON.stringify({ detail: "Voice unavailable" }), { status: 503 }));
    const adapter = new ApiVoiceAdapter(fetchImpl);
    await expect(adapter.speak("Hello")).rejects.toThrow("Voice unavailable");
  });
});
