import type { VoiceStatus } from "./types";

export interface VoicePort {
  status(): Promise<VoiceStatus>;
  speak(text: string, voiceId?: string): Promise<ArrayBuffer>;
}
