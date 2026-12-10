import { expect, test } from '@playwright/test';
import { apiPortfolio, numValue, openApp, tid, trade, uiQty, waitForNumValue } from './helpers';

const TICKER = 'AAPL';
const QTY = 3;

test('buy shares: cash decreases, position appears, portfolio updates', async ({ page, request }) => {
  await openApp(page);

  const cashBefore = await numValue(page, 'cash-balance');
  const qtyBefore = await uiQty(page, TICKER);
  const price = await waitForNumValue(page, `price-${TICKER}`);

  await trade(page, TICKER, QTY, 'buy');

  // Position appears / grows by QTY.
  await expect(tid(page, `position-row-${TICKER}`)).toBeVisible();
  await expect.poll(() => uiQty(page, TICKER)).toBeCloseTo(qtyBefore + QTY, 4);

  // Cash decreases by about QTY x price (the fill price can drift a little from what we read).
  const expectedCost = QTY * price;
  await expect
    .poll(async () => cashBefore - (await numValue(page, 'cash-balance')))
    .toBeGreaterThan(expectedCost * 0.95);
  const spent = cashBefore - (await numValue(page, 'cash-balance'));
  expect(spent).toBeLessThan(expectedCost * 1.05);

  // Header total = cash + live value of all positions (compare with the backend's view).
  const portfolio = await apiPortfolio(request);
  await expect
    .poll(async () => (await numValue(page, 'total-value')) - (await numValue(page, 'cash-balance')))
    .toBeGreaterThan(portfolio.positions_value * 0.95);
  const shownPositions = (await numValue(page, 'total-value')) - (await numValue(page, 'cash-balance'));
  expect(shownPositions).toBeLessThan(portfolio.positions_value * 1.05);
});

test('buy with insufficient cash shows an inline error', async ({ page }) => {
  await openApp(page);
  const cashBefore = await numValue(page, 'cash-balance');

  await tid(page, 'trade-ticker').fill(TICKER);
  await tid(page, 'trade-quantity').fill('1000000');
  await tid(page, 'trade-buy').click();
  await expect(tid(page, 'trade-error')).toContainText('Insufficient cash');
  expect(await numValue(page, 'cash-balance')).toBeCloseTo(cashBefore, 2);
});
