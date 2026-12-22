export type VoicePhase = "idle" | "listening" | "thinking" | "speaking" | "ended" | "capped";

export type TranscriptLine = { role: "owner" | "assistant"; text: string };

const DESK_ROLES = new Set(["owner", "admin", "dispatcher", "technician", "platform_admin"]);

export function canTalk(role: string): boolean {
  return DESK_ROLES.has(role);
}

export function refusedVoicePhase(status: number, message: string): VoicePhase {
  if (status === 429 || /voice minute/i.test(message)) return "capped";
  return "idle";
}

export function beginTalk(role: string, capped: boolean): VoicePhase {
  if (!canTalk(role)) return "idle";
  if (capped) return "capped";
  return "listening";
}

export function advance(phase: VoicePhase): VoicePhase {
  if (phase === "listening") return "thinking";
  if (phase === "thinking") return "speaking";
  if (phase === "speaking") return "listening";
  return phase;
}

export function hangUp(phase: VoicePhase): VoicePhase {
  if (phase === "idle" || phase === "capped") return phase;
  return "ended";
}

export function appendLine(lines: TranscriptLine[], line: TranscriptLine): TranscriptLine[] {
  return [...lines, line];
}
