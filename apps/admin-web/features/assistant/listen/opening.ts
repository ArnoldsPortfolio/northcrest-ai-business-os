/** Voice starts only when the owner presses a button or the listen shortcut. */

export type ListenPhase = "off" | "listening" | "needs-gesture" | "unsupported" | "no-device";

export function isListenShortcut(event: { altKey: boolean; metaKey: boolean; ctrlKey: boolean; key: string; targetTag: string }): boolean {
  if (!event.altKey || event.metaKey || event.ctrlKey) return false;
  if (event.key.toLowerCase() !== "l") return false;
  const tag = event.targetTag.toUpperCase();
  if (tag === "INPUT" || tag === "TEXTAREA") return false;
  return true;
}
