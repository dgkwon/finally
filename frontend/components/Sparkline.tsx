interface Props {
  values: number[];
  width?: number;
  height?: number;
  baseline?: number | null;
}

/** Inline SVG sparkline; colour follows the last value vs the baseline (session open). */
export function Sparkline({ values, width = 84, height = 24, baseline }: Props) {
  if (values.length < 2) {
    return (
      <svg width={width} height={height} aria-hidden="true" data-testid="sparkline">
        <line x1={0} x2={width} y1={height / 2} y2={height / 2} className="stroke-line" strokeDasharray="2 3" />
      </svg>
    );
  }
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const pad = 2;
  const step = (width - pad * 2) / (values.length - 1);
  const pts = values
    .map((v, i) => {
      const x = pad + i * step;
      const y = pad + (height - pad * 2) * (1 - (v - min) / span);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const last = values[values.length - 1];
  const ref = baseline ?? values[0];
  const color = last > ref ? "var(--color-up)" : last < ref ? "var(--color-down)" : "var(--color-muted)";
  return (
    <svg width={width} height={height} aria-hidden="true" data-testid="sparkline" data-points={values.length}>
      <polyline points={pts} fill="none" stroke={color} strokeWidth={1.25} strokeLinejoin="round" />
    </svg>
  );
}
