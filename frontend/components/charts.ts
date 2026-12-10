import { ColorType, type DeepPartial, type ChartOptions } from "lightweight-charts";

/** Shared dark styling for both Lightweight Charts instances. */
export const baseChartOptions: DeepPartial<ChartOptions> = {
  autoSize: true,
  layout: {
    background: { type: ColorType.Solid, color: "transparent" },
    textColor: "#7d8a9a",
    fontSize: 11,
    fontFamily: "var(--font-ui)",
  },
  grid: {
    vertLines: { color: "rgba(36,48,65,0.55)" },
    horzLines: { color: "rgba(36,48,65,0.55)" },
  },
  rightPriceScale: { borderColor: "#243041" },
  timeScale: { borderColor: "#243041", timeVisible: true, secondsVisible: true },
  crosshair: {
    vertLine: { color: "#3a4a60", labelBackgroundColor: "#18202b" },
    horzLine: { color: "#3a4a60", labelBackgroundColor: "#18202b" },
  },
};
