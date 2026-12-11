const usd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function fmtUsd(n: number | null | undefined): string {
  if (n == null || !Number.isFinite(n)) return "—";
  return usd.format(n);
}

export function fmtPrice(n: number | null | undefined): string {
  if (n == null || !Number.isFinite(n)) return "—";
  return n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function fmtSignedUsd(n: number): string {
  const s = usd.format(Math.abs(n));
  if (Math.abs(n) < 0.005) return usd.format(0);
  return n > 0 ? `+${s}` : `−${s}`;
}

export function fmtPct(n: number | null | undefined): string {
  if (n == null || !Number.isFinite(n)) return "—";
  const abs = Math.abs(n).toFixed(2);
  if (Number(abs) === 0) return "0.00%";
  return n > 0 ? `+${abs}%` : `−${abs}%`;
}

export function fmtQty(n: number): string {
  return n.toLocaleString("en-US", { maximumFractionDigits: 4 });
}

/** Tailwind text class for a signed value. */
export function signClass(n: number | null | undefined): string {
  if (n == null || Math.abs(n) < 1e-9) return "text-muted";
  return n > 0 ? "text-up" : "text-down";
}
