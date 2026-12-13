/** Short gain ramps so a reply starts and stops softly. */
export const FADE_SECONDS = 0.08;

export type FadePoint = { at: number; gain: number };

export type GainParam = {
  value: number;
  setValueAtTime(value: number, time: number): void;
  linearRampToValueAtTime(value: number, time: number): void;
  cancelScheduledValues(time: number): void;
};

export function fadePoints(duration: number, fadeSeconds = FADE_SECONDS): FadePoint[] {
  const safe = Math.max(0, duration);
  const fade = safe === 0 ? 0 : Math.min(fadeSeconds, safe / 2);
  const hold = Math.max(fade, safe - fade);
  return [
    { at: 0, gain: 0 },
    { at: fade, gain: 1 },
    { at: hold, gain: 1 },
    { at: safe, gain: 0 },
  ];
}

export function scheduleFade(gain: GainParam, startTime: number, points: FadePoint[]): void {
  const first = points[0];
  if (!first) {
    gain.setValueAtTime(0, startTime);
    return;
  }
  gain.setValueAtTime(first.gain, startTime + first.at);
  for (const point of points.slice(1)) {
    gain.linearRampToValueAtTime(point.gain, startTime + point.at);
  }
}

export function scheduleStop(gain: GainParam, time: number, fadeSeconds = FADE_SECONDS): number {
  gain.cancelScheduledValues(time);
  gain.setValueAtTime(gain.value, time);
  const end = time + fadeSeconds;
  gain.linearRampToValueAtTime(0, end);
  return end;
}
