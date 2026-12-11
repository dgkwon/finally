const money = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export const fmtMoney = (v: number) => money.format(v);

export const fmtPrice = (v: number | null | undefined) =>
  v == null ? "—" : v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const fmtPct = (v: number | null | undefined) =>
  v == null ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(2)}%`;

export const fmtSigned = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${money.format(Math.abs(v))}`;

export const fmtQty = (v: number) => {
  const s = v.toFixed(4).replace(/\.?0+$/, "");
  return s === "" || s === "-0" ? "0" : s;
};

export const signClass = (v: number | null | undefined) =>
  v == null || v === 0 ? "text-muted" : v > 0 ? "text-up" : "text-down";
