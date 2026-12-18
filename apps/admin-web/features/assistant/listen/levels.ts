/** Turn a time-domain mic buffer into a 0–1 level and a few bars. No drawing here. */

export function levelFromTimeDomain(samples: Uint8Array): number {
  if (samples.length === 0) return 0;
  let sum = 0;
  for (const value of samples) {
    const delta = (value - 128) / 128;
    sum += delta * delta;
  }
  const rms = Math.sqrt(sum / samples.length);
  if (rms < 0) return 0;
  if (rms > 1) return 1;
  return rms;
}

export function barsFromTimeDomain(samples: Uint8Array, count: number): number[] {
  if (count <= 0) return [];
  if (samples.length === 0) return Array.from({ length: count }, () => 0);
  const size = Math.max(1, Math.floor(samples.length / count));
  const bars: number[] = [];
  for (let index = 0; index < count; index += 1) {
    const start = index * size;
    bars.push(levelFromTimeDomain(samples.subarray(start, start + size)));
  }
  return bars;
}

/** Speech is quiet on the raw scale (about 0.02 to 0.15). Gate the room noise, then lift the rest so the bars visibly move. */
export function boostLevel(level: number): number {
  if (!(level > 0.008)) return 0;
  return Math.min(1, Math.sqrt(level) * 3.4);
}

export function phaserMotion(reduced: boolean): "static" | "live" {
  return reduced ? "static" : "live";
}
