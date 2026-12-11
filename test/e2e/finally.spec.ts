import { expect, test } from "@playwright/test";
import { cash, money, openApp, positionQty, tradeViaBar } from "./helpers";

const DEFAULT_WATCHLIST = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"];

test.describe.configure({ mode: "serial" });

test("fresh start: default watchlist, $10k cash, prices streaming", async ({ page }) => {
  await openApp(page);
  for (const t of DEFAULT_WATCHLIST) {
    await expect(page.getByTestId(`watch-row-${t}`)).toBeVisible();
  }
  await expect(page.locator('[data-testid^="watch-row-"]')).toHaveCount(10);
  await expect(page.getByTestId("cash-balance")).toHaveText("$10,000.00");
  await expect(page.getByTestId("total-value")).toContainText("$10,");

  // Streaming: some watchlist price changes within a few seconds.
  const snapshot = async () =>
    (await page.locator('[data-testid^="price-"]').allTextContents()).join("|");
  const first = await snapshot();
  await expect.poll(snapshot, { timeout: 15_000 }).not.toBe(first);
});

test("add and remove a ticker from the watchlist", async ({ page }) => {
  await openApp(page);
  await page.getByTestId("watch-add-input").fill("pypl");
  await page.getByTestId("watch-add-button").click();
  const row = page.getByTestId("watch-row-PYPL");
  await expect(row).toBeVisible();
  await expect(page.getByTestId("price-PYPL")).not.toHaveText("—");

  await page.getByTestId("watch-add-input").fill("not a ticker");
  await page.getByTestId("watch-add-button").click();
  await expect(page.getByTestId("watch-error")).toHaveText("Invalid ticker: NOT A TICKER");

  await row.hover();
  await page.getByTestId("remove-PYPL").click();
  await expect(row).toHaveCount(0);
});

test("buy shares: cash decreases and the position appears", async ({ page }) => {
  await openApp(page);
  const before = await cash(page);
  const qtyBefore = await positionQty(page, "AAPL");
  const trade = await tradeViaBar(page, "AAPL", 3, "buy");
  await expect(page.getByTestId("trade-success")).toContainText("Bought 3 AAPL");
  await expect.poll(() => cash(page)).toBeCloseTo(before - 3 * trade.price, 1);
  await expect(page.getByTestId("position-AAPL")).toBeVisible();
  await expect.poll(() => positionQty(page, "AAPL")).toBeCloseTo(qtyBefore + 3, 4);
});

test("sell shares: cash increases, position updates then disappears", async ({ page }) => {
  await openApp(page);
  const held = await positionQty(page, "AAPL");
  expect(held).toBeGreaterThan(1);

  const before = await cash(page);
  const trade = await tradeViaBar(page, "AAPL", 1, "sell");
  await expect.poll(() => cash(page)).toBeCloseTo(before + trade.price, 1);
  await expect.poll(() => positionQty(page, "AAPL")).toBeCloseTo(held - 1, 4);

  await tradeViaBar(page, "AAPL", held - 1, "sell");
  await expect(page.getByTestId("position-AAPL")).toHaveCount(0);

  // Business-rule errors are shown inline next to the bar.
  await page.getByTestId("trade-ticker").fill("AAPL");
  await page.getByTestId("trade-qty").fill("1");
  await page.getByTestId("sell-button").click();
  await expect(page.getByTestId("trade-error")).toHaveText("Insufficient shares: hold 0");
});

test("portfolio visualisation: heatmap colours and P&L chart data", async ({ page }) => {
  await openApp(page);
  await tradeViaBar(page, "MSFT", 2, "buy");
  await tradeViaBar(page, "TSLA", 2, "buy");

  for (const t of ["MSFT", "TSLA"]) {
    const tile = page.getByTestId(`heat-${t}`);
    await expect(tile).toBeVisible();
    // Wait for a non-flat P&L, then check the colour matches its sign.
    await expect(tile).not.toHaveAttribute("data-pnl", "flat", { timeout: 20_000 });
    // Colour fades over 500 ms, so wait until it settles, then check which channel dominates.
    await expect
      .poll(() =>
        tile.evaluate((el) => {
          const [r, g] = getComputedStyle(el).backgroundColor.match(/[\d.]+/g)!.map(Number);
          const pnl = el.getAttribute("data-pnl");
          return pnl === "flat" || (pnl === "profit" ? g > r : r > g);
        }),
      )
      .toBe(true);
  }

  const chart = page.getByTestId("pnl-chart");
  await expect.poll(async () => Number(await chart.getAttribute("data-points"))).toBeGreaterThan(1);
  await expect(chart.locator("canvas").first()).toBeVisible();
});

test("AI chat (mocked): executed trade and failed trade shown inline", async ({ page }) => {
  await openApp(page);
  await page.getByTestId("chat-input").fill("buy 1 AAPL");
  await page.getByTestId("chat-send").click();
  const reply = page.getByTestId("chat-msg-assistant").last();
  await expect(reply).toContainText("Mock: buying 1 AAPL");
  await expect(reply.getByTestId("chat-action")).toHaveAttribute("data-status", "executed");
  await expect(page.getByTestId("position-AAPL")).toBeVisible();

  await expect(page.getByTestId("position-NFLX")).toHaveCount(0); // watched but not held
  await page.getByTestId("chat-input").fill("sell 1 NFLX");
  await page.getByTestId("chat-send").click();
  const failed = page.getByTestId("chat-msg-assistant").last().getByTestId("chat-action");
  await expect(failed).toHaveAttribute("data-status", "failed");
  await expect(failed).toContainText("Insufficient shares: hold 0");

  // History survives a reload.
  await page.reload();
  await expect(page.getByTestId("chat-msg-assistant").last()).toContainText("Mock: selling 1 NFLX");
});

test("SSE resilience: status dot leaves green when the stream breaks and recovers", async ({ page }) => {
  await openApp(page);
  const dot = page.getByTestId("connection-dot");

  // Break the stream from the browser side: every connection attempt is aborted.
  await page.route("**/api/stream/prices", (r) => r.abort());
  await page.reload();
  await expect(page.getByTestId("cash-balance")).not.toHaveText("—"); // REST still works
  await expect(dot).not.toHaveAttribute("data-status", "connected");
  await page.waitForTimeout(4000); // through at least one EventSource retry
  await expect(dot).not.toHaveAttribute("data-status", "connected");

  // Restore: the client reconnects by itself and prices flow again.
  await page.unroute("**/api/stream/prices");
  await expect(dot).toHaveAttribute("data-status", "connected", { timeout: 20_000 });
  const prices = async () => (await page.locator('[data-testid^="price-"]').allTextContents()).join("|");
  const now = await prices();
  await expect.poll(prices, { timeout: 15_000 }).not.toBe(now);
  expect(money(await page.getByTestId("total-value").textContent())).toBeGreaterThan(0);
});
