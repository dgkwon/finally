import { expect, test } from '@playwright/test';
import { expectPricesToMove, openApp, priceSnapshot, tid } from './helpers';

test('SSE resilience: status leaves green when the stream breaks and recovers', async ({ page, context }) => {
  await openApp(page);
  const dot = tid(page, 'connection-status');
  await expect(dot).toHaveAttribute('data-status', 'connected');

  // Break the stream from the browser side: block reconnects and drop the live connection.
  await page.route('**/api/stream/prices', (route) => route.abort());
  await context.setOffline(true);

  await expect
    .poll(() => dot.getAttribute('data-status'), { timeout: 20_000 })
    .toMatch(/^(reconnecting|disconnected)$/);

  // Restore the network.
  await page.unroute('**/api/stream/prices');
  await context.setOffline(false);

  await expect(dot).toHaveAttribute('data-status', 'connected', { timeout: 30_000 });
  const before = await priceSnapshot(page);
  await expectPricesToMove(page, before);
});
