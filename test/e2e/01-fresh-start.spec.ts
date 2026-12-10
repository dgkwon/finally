import { expect, test } from '@playwright/test';
import { DEFAULT_TICKERS, expectPricesToMove, numValue, openApp, priceSnapshot, tid, waitForNumValue } from './helpers';

// The only scenario that asserts absolute values: it must run first, on a freshly seeded DB.
test('fresh start: default watchlist, $10k cash, prices streaming', async ({ page }) => {
  await openApp(page);

  expect(await numValue(page, 'cash-balance')).toBeCloseTo(10000, 2);
  expect(await waitForNumValue(page, 'total-value')).toBeCloseTo(10000, 2);

  const rows = tid(page, 'watchlist').locator('[data-testid^="watchlist-row-"]');
  await expect(rows).toHaveCount(DEFAULT_TICKERS.length);
  for (const t of DEFAULT_TICKERS) {
    await expect(tid(page, `watchlist-row-${t}`)).toBeVisible();
    const price = await waitForNumValue(page, `price-${t}`);
    expect(price).toBeGreaterThan(0);
  }

  // Row order follows the seed order.
  const ids = await rows.evaluateAll((els) => els.map((e) => e.getAttribute('data-testid')));
  expect(ids).toEqual(DEFAULT_TICKERS.map((t) => `watchlist-row-${t}`));

  await expect(tid(page, 'connection-status')).toHaveAttribute('data-status', 'connected');
  await expect(tid(page, 'positions-table').locator('[data-testid^="position-row-"]')).toHaveCount(0);

  const before = await priceSnapshot(page);
  await expectPricesToMove(page, before);
});
