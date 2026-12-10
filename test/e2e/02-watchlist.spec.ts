import { expect, test } from '@playwright/test';
import { openApp, tid, waitForNumValue } from './helpers';

const TICKER = 'PYPL';

test('add and remove a ticker from the watchlist', async ({ page, request }) => {
  await openApp(page);

  // Relative: make sure the ticker is not watched before we start.
  if ((await tid(page, `watchlist-row-${TICKER}`).count()) > 0) {
    await tid(page, `watchlist-remove-${TICKER}`).click();
    await expect(tid(page, `watchlist-row-${TICKER}`)).toHaveCount(0);
  }
  const rows = tid(page, 'watchlist').locator('[data-testid^="watchlist-row-"]');
  const startCount = await rows.count();

  // Add (lowercase, with spaces: the backend normalises it).
  await tid(page, 'watchlist-add-input').fill(` ${TICKER.toLowerCase()} `);
  await tid(page, 'watchlist-add-button').click();
  await expect(tid(page, `watchlist-row-${TICKER}`)).toBeVisible();
  await expect(rows).toHaveCount(startCount + 1);
  expect(await waitForNumValue(page, `price-${TICKER}`)).toBeGreaterThan(0);

  const watchlist = await (await request.get('/api/watchlist')).json();
  expect(watchlist.map((w: { ticker: string }) => w.ticker)).toContain(TICKER);

  // An invalid symbol shows an inline error and adds nothing.
  await tid(page, 'watchlist-add-input').fill('123');
  await tid(page, 'watchlist-add-button').click();
  await expect(tid(page, 'watchlist-error')).toContainText('Invalid ticker');
  await expect(rows).toHaveCount(startCount + 1);

  // Remove.
  await tid(page, `watchlist-remove-${TICKER}`).click();
  await expect(tid(page, `watchlist-row-${TICKER}`)).toHaveCount(0);
  await expect(rows).toHaveCount(startCount);

  const after = await (await request.get('/api/watchlist')).json();
  expect(after.map((w: { ticker: string }) => w.ticker)).not.toContain(TICKER);
});
