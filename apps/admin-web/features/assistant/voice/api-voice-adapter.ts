import type { VoicePort } from "./ports";
import type { VoiceStatus } from "./types";

type StatusDto = {
  available: boolean;
  fallback: "browser";
  model_id: string;
  default_voice_id: string;
  voices: { id: string; name: string }[];
};

export class VoiceUnavailableError extends Error {
  constructor() {
    super("Voice unavailable");
    this.name = "VoiceUnavailableError";
  }
}

export function mapVoiceStatus(body: StatusDto): VoiceStatus {
  return {
    available: body.available,
    fallback: "browser",
    modelId: body.model_id,
    defaultVoiceId: body.default_voice_id,
    voices: body.voices.map((voice) => ({ id: voice.id, name: voice.name })),
  };
}

export type VoiceFetch = (url: string, init?: RequestInit) => Promise<Response>;

/** Fetches audio through the desk proxy. The ElevenLabs key never reaches this file. */
export class ApiVoiceAdapter implements VoicePort {
  constructor(private readonly fetchImpl: VoiceFetch = fetch) {}

  async status(): Promise<VoiceStatus> {
    const response = await this.fetchImpl("/api/backend/v1/assistant/voice", { cache: "no-store" });
    if (!response.ok) throw new VoiceUnavailableError();
    return mapVoiceStatus((await response.json()) as StatusDto);
  }

  async speak(text: string, voiceId?: string): Promise<ArrayBuffer> {
    const response = await this.fetchImpl("/api/backend/v1/assistant/voice", {
      method: "POST",
      headers: { "content-type": "application/json", accept: "audio/mpeg" },
      body: JSON.stringify({ text, voice_id: voiceId ?? null }),
      cache: "no-store",
    });
    if (response.status === 503) throw new VoiceUnavailableError();
    if (!response.ok) throw new Error(sentenceFrom(await response.text(), response.statusText));
    const type = response.headers.get("content-type") || "";
    if (!type.includes("audio")) throw new VoiceUnavailableError();
    return response.arrayBuffer();
  }
}

/** The server answers {"detail": "..."}. Keep only the sentence. */
export function sentenceFrom(raw: string, fallback: string): string {
  try {
    const parsed = JSON.parse(raw) as { detail?: unknown };
    if (typeof parsed.detail === "string" && parsed.detail) return parsed.detail;
  } catch {
    // not JSON
  }
  return fallback || "Voice failed";
}
