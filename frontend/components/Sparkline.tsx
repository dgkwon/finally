import { SPARKLINE_CAP } from "@/lib/chart";

interface Props {
  values: number[];
  width?: number;
  height?: number;
}

/** Inline SVG polyline of the last SPARKLINE_CAP prices. No chart library. */
export default function Sparkline({ values, width = 72, height = 22 }: Props) {
  const pts = values.slice(-SPARKLINE_CAP);
  if (pts.length < 2) {
    return <svg width={width} height={height} data-testid="sparkline" aria-hidden />;
  }
  const min = Math.min(...pts);
  const max = Math.max(...pts);
  const span = max - min || 1;
  const step = width / (pts.length - 1);
  const points = pts
    .map((v, i) => `${(i * step).toFixed(1)},${(height - 1 - ((v - min) / span) * (height - 2)).toFixed(1)}`)
    .join(" ");
  const up = pts[pts.length - 1] >= pts[0];
  return (
    <svg width={width} height={height} data-testid="sparkline" aria-hidden>
      <polyline
        points={points}
        fill="none"
        stroke={up ? "var(--color-up)" : "var(--color-down)"}
        strokeWidth={1.25}
        strokeLinejoin="round"
      />
    </svg>
  );
}
