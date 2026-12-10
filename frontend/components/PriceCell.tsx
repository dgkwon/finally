"use client";

import { useEffect, useRef, useState } from "react";
import { fmtPrice } from "@/lib/format";

interface Props {
  ticker: string;
  price: number | null;
}

/**
 * Price that flashes green/red only when the value differs from the last value
 * this component received — not on every SSE event, and not from `direction`.
 */
export function PriceCell({ ticker, price }: Props) {
  const last = useRef<number | null>(price);
  const [flash, setFlash] = useState<{ dir: "up" | "down"; n: number } | null>(null);

  useEffect(() => {
    const prev = last.current;
    last.current = price;
    if (prev == null || price == null || prev === price) return;
    const dir = price > prev ? "up" : "down";
    setFlash((f) => ({ dir, n: (f?.n ?? 0) + 1 }));
    const t = setTimeout(() => setFlash(null), 600);
    return () => clearTimeout(t);
  }, [price]);

  // Two identical keyframe names alternate so back-to-back flashes restart the animation.
  const cls = flash ? `flash-${flash.dir}-${flash.n % 2}` : "";
  return (
    <span
      data-testid={`price-${ticker}`}
      data-value={price ?? ""}
      data-flash={flash?.dir ?? ""}
      className={`tabular rounded-sm px-1 py-0.5 text-right text-fg ${cls}`}
    >
      {fmtPrice(price)}
    </span>
  );
}
