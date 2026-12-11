import { expect, type Page } from "@playwright/test";

export const money = (text: string | null) => Number((text ?? "").replace(/[^0-9.-]/g, ""));

export async function openApp(page: Page) {
  await page.goto("/");
  await expect(page.getByTestId("connection-dot")).toHaveAttribute("data-status", "connected");
  await expect(page.getByTestId("cash-balance")).not.toHaveText("—");
}

export async function cash(page: Page) {
  return money(await page.getByTestId("cash-balance").textContent());
}

export async function positionQty(page: Page, ticker: string) {
  const cell = page.getByTestId(`position-qty-${ticker}`);
  return (await cell.count()) ? Number(await cell.textContent()) : 0;
}

/** Trade through the trade bar; returns the API's trade record. */
export async function tradeViaBar(page: Page, ticker: string, qty: number, side: "buy" | "sell") {
  await page.getByTestId("trade-ticker").fill(ticker);
  await page.getByTestId("trade-qty").fill(String(qty));
  const response = page.waitForResponse((r) => r.url().endsWith("/api/portfolio/trade"));
  await page.getByTestId(side === "buy" ? "buy-button" : "sell-button").click();
  const res = await response;
  expect(res.status()).toBe(200);
  return (await res.json()).trade as { ticker: string; quantity: number; price: number };
}
