/** Spread the mic bars across a wider strip, with a gentle ripple so even quiet speech visibly moves. */
export function stripHeights(bars: number[], count: number, time = 0): number[] {
  const source = bars.length > 0 ? bars : [0];
  return Array.from({ length: count }, (_, index) => {
    const at = (index / Math.max(1, count - 1)) * (source.length - 1);
    const low = Math.floor(at);
    const high = Math.min(source.length - 1, low + 1);
    const level = (source[low] ?? 0) * (1 - (at - low)) + (source[high] ?? 0) * (at - low);
    const clamped = Math.max(0, Math.min(1, level));
    const ripple = clamped > 0.05 ? 0.12 * Math.sin(time * 9 + index * 0.9) * clamped : 0;
    return Math.max(0.1, Math.min(1, 0.1 + clamped * 0.9 + ripple));
  });
}

/** After a few quiet seconds, tell the person the mic is on but hearing nothing. */
export function noSoundHint(quietMs: number): string | null {
  if (quietMs >= 6000) return "No sound — check your mic";
  if (quietMs >= 3000) return "Listening… speak up";
  return null;
}
