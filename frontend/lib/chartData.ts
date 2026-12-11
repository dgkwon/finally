// Helpers for Lightweight Charts data, which must be strictly ascending in time.

export interface TimePoint {
  time: number; // unix seconds (may be fractional before flooring)
  value: number;
}

export const SPARKLINE_CAP = 200;
export const MAIN_CHART_CAP = 5000;

/**
 * Floor times to whole seconds, sort ascending, and de-duplicate keeping the
 * LAST value seen for each second (PLAN.md Section 10).
 */
export function floorAndDedupe(points: TimePoint[]): TimePoint[] {
  const bySecond = new Map<number, number>();
  // Stable sort by raw time first so "last" means the latest raw sample.
  const sorted = [...points].sort((a, b) => a.time - b.time);
  for (const p of sorted) {
    if (!Number.isFinite(p.time) || !Number.isFinite(p.value)) continue;
    bySecond.set(Math.floor(p.time), p.value);
  }
  return [...bySecond.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([time, value]) => ({ time, value }));
}

/** Convert an ISO timestamp to unix seconds (float). */
export function isoToSeconds(iso: string): number {
  return Date.parse(iso) / 1000;
}

/** Append to a buffer, dropping the oldest points beyond `cap`. Mutates and returns the array. */
export function pushCapped<T>(buf: T[], item: T, cap: number): T[] {
  buf.push(item);
  if (buf.length > cap) buf.splice(0, buf.length - cap);
  return buf;
}
