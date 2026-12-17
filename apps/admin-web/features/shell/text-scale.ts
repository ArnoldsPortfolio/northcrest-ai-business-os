/** Text size for the whole app. Tailwind sizes are in rem, so changing the root size scales everything. */
export const SCALE_KEY = "nc-text-scale";
export const SCALE_MIN = 0.75;
export const SCALE_MAX = 1.75;
export const SCALE_STEP = 0.1;
export const SCALE_DEFAULT = 1;

export function clampScale(value: number): number {
  if (!Number.isFinite(value)) return SCALE_DEFAULT;
  const stepped = Math.round(value * 100) / 100;
  return Math.min(SCALE_MAX, Math.max(SCALE_MIN, stepped));
}

export function readScale(storage: Pick<Storage, "getItem">): number {
  return clampScale(Number.parseFloat(storage.getItem(SCALE_KEY) ?? ""));
}

/** What a key press does to the scale. Null means the key is not ours. */
export function scaleAfterKey(key: string, current: number): number | null {
  if (key === "+" || key === "=") return clampScale(current + SCALE_STEP);
  if (key === "-" || key === "_") return clampScale(current - SCALE_STEP);
  if (key === "0") return SCALE_DEFAULT;
  return null;
}
