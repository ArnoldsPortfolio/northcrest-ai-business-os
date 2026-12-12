import type { ActivityStatus } from "@/features/shared/activity";
import type { NodeStatus } from "./types";

/** Glow fades linearly to nothing after this much idle time. */
export const GLOW_FADE_MS = 90_000;
/** Errors hold their red longer so a person walking past still sees them. */
export const ERROR_FADE_MS = 300_000;

export function fadeWindow(status: ActivityStatus): number {
  return status === "error" ? ERROR_FADE_MS : GLOW_FADE_MS;
}

/** 1 at the moment of activity, 0 once the fade window has passed. */
export function glowIntensity(status: ActivityStatus, lastActivityMs: number, nowMs: number): number {
  if (Number.isNaN(lastActivityMs)) return 0;
  const age = Math.max(0, nowMs - lastActivityMs);
  return Math.max(0, 1 - age / fadeWindow(status));
}

export function nodeStatus(status: ActivityStatus, intensity: number): NodeStatus {
  if (intensity <= 0 || status === "ok") return "ok";
  return status;
}

export const GLOW_COLORS = {
  indigo: "#818cf8",
  teal: "#2dd4bf",
  error: "#f87171",
  attention: "#fbbf24",
} as const;

export function glowColor(status: NodeStatus, accent: "indigo" | "teal"): string {
  if (status === "error") return GLOW_COLORS.error;
  if (status === "attention") return GLOW_COLORS.attention;
  return GLOW_COLORS[accent];
}
