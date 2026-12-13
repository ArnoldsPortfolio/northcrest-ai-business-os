/** Auto-activate runs once, when the desk opens and the user is not already listening. */

export type ListenPhase = "off" | "listening" | "needs-gesture" | "unsupported" | "no-device";

export function openingShouldListen(autoActivate: boolean, phase: ListenPhase): boolean {
  return autoActivate && phase === "off";
}

export function isListenShortcut(event: { altKey: boolean; metaKey: boolean; ctrlKey: boolean; key: string; targetTag: string }): boolean {
  if (!event.altKey || event.metaKey || event.ctrlKey) return false;
  if (event.key.toLowerCase() !== "l") return false;
  const tag = event.targetTag.toUpperCase();
  if (tag === "INPUT" || tag === "TEXTAREA") return false;
  return true;
}
