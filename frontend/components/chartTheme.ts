import { ColorType, type DeepPartial, type ChartOptions, type Time } from "lightweight-charts";

const pad = (n: number) => String(n).padStart(2, "0");
const localTime = (t: Time, withSeconds: boolean) => {
  const d = new Date((t as number) * 1000);
  return `${pad(d.getHours())}:${pad(d.getMinutes())}${withSeconds ? `:${pad(d.getSeconds())}` : ""}`;
};

/** Dark terminal look. attributionLogo stays at its default (enabled), as the licence requires. */
export const chartOptions: DeepPartial<ChartOptions> = {
  autoSize: true,
  layout: {
    background: { type: ColorType.Solid, color: "#131a24" },
    textColor: "#7d8794",
    fontFamily: 'ui-monospace, "SF Mono", "Cascadia Mono", Menlo, Consolas, monospace',
    fontSize: 11,
  },
  grid: {
    vertLines: { color: "rgba(42, 52, 65, 0.5)" },
    horzLines: { color: "rgba(42, 52, 65, 0.5)" },
  },
  rightPriceScale: { borderColor: "#2a3441" },
  timeScale: {
    borderColor: "#2a3441",
    timeVisible: true,
    secondsVisible: true,
    tickMarkFormatter: (t: Time) => localTime(t, false),
  },
  localization: { timeFormatter: (t: Time) => localTime(t, true) },
  crosshair: { vertLine: { color: "#ecad0a55" }, horzLine: { color: "#ecad0a55" } },
};
