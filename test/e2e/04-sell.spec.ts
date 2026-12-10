import { expect, test } from '@playwright/test';
import { numValue, openApp, tid, trade, uiQty, waitForNumValue } from './helpers';

test('sell shares: cash increases, position quantity decreases', async ({ page }) => {
  const TICKER = 'AAPL';
  await openApp(page);

  if ((await uiQty(page, TICKER)) < 2) {
    await trade(page, TICKER, 2, 'buy');
    await expect.poll(() => uiQty(page, TICKER)).toBeGreaterThanOrEqual(2);
  }
  const qtyBefore = await uiQty(page, TICKER);
  const cashBefore = await numValue(page, 'cash-balance');
  const price = await waitForNumValue(page, `price-${TICKER}`);

  await trade(page, TICKER, 1, 'sell');

  await expect.poll(() => uiQty(page, TICKER)).toBeCloseTo(qtyBefore - 1, 4);
  await expect
    .poll(async () => (await numValue(page, 'cash-balance')) - cashBefore)
    .toBeGreaterThan(price * 0.95);
  expect((await numValue(page, 'cash-balance')) - cashBefore).toBeLessThan(price * 1.05);
});

test('selling a whole position removes it', async ({ page }) => {
  const TICKER = 'MSFT';
  await openApp(page);

  if ((await uiQty(page, TICKER)) === 0) {
    await trade(page, TICKER, 1, 'buy');
    await expect(tid(page, `position-row-${TICKER}`)).toBeVisible();
  }
  const held = await uiQty(page, TICKER);
  const cashBefore = await numValue(page, 'cash-balance');

  await trade(page, TICKER, held, 'sell');

  await expect(tid(page, `position-row-${TICKER}`)).toHaveCount(0);
  await expect.poll(() => numValue(page, 'cash-balance')).toBeGreaterThan(cashBefore);
  // Still on the watchlist, so still priced.
  await expect(tid(page, `watchlist-row-${TICKER}`)).toBeVisible();
});

test('selling more than held shows an inline error', async ({ page }) => {
  const TICKER = 'GOOGL';
  await openApp(page);
  const held = await uiQty(page, TICKER);

  await tid(page, 'trade-ticker').fill(TICKER);
  await tid(page, 'trade-quantity').fill(String(held + 5));
  await tid(page, 'trade-sell').click();
  await expect(tid(page, 'trade-error')).toContainText('Insufficient shares');
});
