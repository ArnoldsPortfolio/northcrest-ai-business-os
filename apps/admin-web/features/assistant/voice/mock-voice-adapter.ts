import type { VoicePort } from "./ports";
import type { VoiceStatus } from "./types";

const HAILEY = "VrUPKj92idNr4XrmO032";

/** Seeded desk. No network and no API key, so spoken replies use the browser. */
export class MockVoiceAdapter implements VoicePort {
  async status(): Promise<VoiceStatus> {
    return {
      available: false,
      fallback: "browser",
      modelId: "eleven_multilingual_v2",
      defaultVoiceId: HAILEY,
      voices: [{ id: HAILEY, name: "Hailey" }],
    };
  }

  async speak(): Promise<ArrayBuffer> {
    throw new Error("Voice unavailable");
  }
}
