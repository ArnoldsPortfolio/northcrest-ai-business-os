import type { FleetUpdate } from "@/features/fleet/types";
import type { VolumePoint, VolumeRange } from "./types";

const HOUR = 3_600_000;
const DAY = 24 * HOUR;

const RANGES: Record<VolumeRange, { buckets: number; size: number }> = {
  "24h": { buckets: 24, size: HOUR },
  "7d": { buckets: 7, size: DAY },
  "30d": { buckets: 30, size: DAY },
};

export function bucketCount(range: VolumeRange): number {
  return RANGES[range].buckets;
}

function labelFor(range: VolumeRange, start: number): string {
  const date = new Date(start);
  if (range === "24h") return `${String(date.getUTCHours()).padStart(2, "0")}:00`;
  return `${date.getUTCMonth() + 1}/${date.getUTCDate()}`;
}

/** Turns activity rows into one point per bucket, oldest first. Rows outside the range are ignored. */
export function bucketActivity(updates: FleetUpdate[], range: VolumeRange, now: number): VolumePoint[] {
  const { buckets, size } = RANGES[range];
  const end = Math.ceil(now / size) * size;
  const start = end - buckets * size;
  const points: VolumePoint[] = Array.from({ length: buckets }, (_, index) => ({
    label: labelFor(range, start + index * size),
    completed: 0,
    failed: 0,
  }));
  for (const update of updates) {
    const at = Date.parse(update.createdAt);
    if (Number.isNaN(at) || at < start || at >= end) continue;
    const point = points[Math.floor((at - start) / size)];
    if (update.status === "error") point.failed += 1;
    else point.completed += 1;
  }
  return points;
}
