import { expect, type APIRequestContext, type Locator, type Page } from '@playwright/test';

export const DEFAULT_TICKERS = ['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'TSLA', 'NVDA', 'META', 'JPM', 'V', 'NFLX'];

export const tid = (page: Page, id: string): Locator => page.getByTestId(id);

/** Read the raw numeric `data-value` attribute of a test-id element. */
export async function numValue(page: Page, id: string): Promise<number> {
  const raw = await tid(page, id).getAttribute('data-value');
  const n = Number(raw);
  if (raw === null || raw === '' || Number.isNaN(n)) throw new Error(`${id} has no numeric data-value (got ${raw})`);
  return n;
}

/** Poll until a test-id element exposes a numeric data-value, then return it. */
export async function waitForNumValue(page: Page, id: string): Promise<number> {
  let value = NaN;
  await expect
    .poll(async () => {
      const raw = await tid(page, id).getAttribute('data-value').catch(() => null);
      value = raw === null || raw === '' ? NaN : Number(raw);
      return Number.isFinite(value);
    }, { message: `${id} should show a numeric data-value` })
    .toBe(true);
  return value;
}

/** Load the app and wait until the stream is connected and the watchlist has prices. */
export async function openApp(page: Page): Promise<void> {
  await page.goto('/');
  await expect(tid(page, 'watchlist')).toBeVisible();
  await expect(tid(page, 'connection-status')).toHaveAttribute('data-status', 'connected', { timeout: 20_000 });
  await waitForNumValue(page, 'cash-balance');
}

export type Portfolio = {
  cash_balance: number;
  positions_value: number;
  total_value: number;
  positions: { ticker: string; quantity: number; avg_cost: number; current_price: number }[];
};

export async function apiPortfolio(request: APIRequestContext): Promise<Portfolio> {
  const res = await request.get('/api/portfolio');
  expect(res.status()).toBe(200);
  return res.json();
}

export async function heldQty(request: APIRequestContext, ticker: string): Promise<number> {
  const p = await apiPortfolio(request);
  return p.positions.find((x) => x.ticker === ticker)?.quantity ?? 0;
}

/** Quantity shown in the positions table, 0 when there is no row. */
export async function uiQty(page: Page, ticker: string): Promise<number> {
  const row = tid(page, `position-qty-${ticker}`);
  if ((await row.count()) === 0) return 0;
  return numValue(page, `position-qty-${ticker}`);
}

/** Place a market order through the trade bar. */
export async function trade(page: Page, ticker: string, quantity: number, side: 'buy' | 'sell'): Promise<void> {
  await tid(page, 'trade-ticker').fill(ticker);
  await tid(page, 'trade-quantity').fill(String(quantity));
  const responsePromise = page.waitForResponse(
    (r) => r.url().includes('/api/portfolio/trade') && r.request().method() === 'POST',
  );
  await tid(page, side === 'buy' ? 'trade-buy' : 'trade-sell').click();
  const response = await responsePromise;
  expect(response.status(), `trade ${side} ${quantity} ${ticker} should succeed`).toBe(200);
}

/** Snapshot of every watchlist price currently shown. */
export async function priceSnapshot(page: Page): Promise<Record<string, string | null>> {
  const els = page.locator('[data-testid^="price-"]');
  const out: Record<string, string | null> = {};
  for (const el of await els.all()) {
    const id = (await el.getAttribute('data-testid')) ?? '';
    out[id] = await el.getAttribute('data-value');
  }
  return out;
}

/** Wait until at least one watchlist price differs from the given snapshot. */
export async function expectPricesToMove(page: Page, before: Record<string, string | null>, timeout = 15_000) {
  await expect
    .poll(async () => {
      const now = await priceSnapshot(page);
      return Object.keys(now).some((k) => now[k] !== null && now[k] !== before[k]);
    }, { message: 'some watchlist price should update', timeout })
    .toBe(true);
}

/** Parse a CSS colour like rgb(1, 2, 3) / rgba(1, 2, 3, 0.5). */
export function parseRgb(color: string): { r: number; g: number; b: number } | null {
  const m = color.match(/rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/);
  return m ? { r: Number(m[1]), g: Number(m[2]), b: Number(m[3]) } : null;
}
