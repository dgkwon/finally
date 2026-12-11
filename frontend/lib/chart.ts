// Helpers for Lightweight Charts, which needs strictly ascending, unique times in setData().

export interface Point {
  time: number; // whole Unix seconds
  value: number;
}

/** Floor to whole seconds, sort, and keep the LAST value for each second. */
export function toChartPoints(points: { time: number; value: number }[]): Point[] {
  const bySecond = new Map<number, number>();
  for (const p of points) bySecond.set(Math.floor(p.time), p.value);
  return [...bySecond.entries()].sort((a, b) => a[0] - b[0]).map(([time, value]) => ({ time, value }));
}

export function isoToSeconds(iso: string): number {
  return Date.parse(iso) / 1000;
}

/** Append to a buffer, dropping the oldest points beyond `cap`. Mutates and returns it. */
export function pushCapped<T>(buf: T[], item: T, cap: number): T[] {
  buf.push(item);
  if (buf.length > cap) buf.splice(0, buf.length - cap);
  return buf;
}

export const SPARKLINE_CAP = 200;
export const MAIN_CHART_CAP = 5000;
