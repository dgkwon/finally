import { expect, test } from '@playwright/test';
import { heldQty, openApp, tid } from './helpers';

async function send(page: import('@playwright/test').Page, text: string) {
  const assistant = tid(page, 'chat-panel').locator('[data-testid="chat-message"][data-role="assistant"]');
  const before = await assistant.count();
  await tid(page, 'chat-input').fill(text);
  const response = page.waitForResponse((r) => r.url().endsWith('/api/chat') && r.request().method() === 'POST');
  await tid(page, 'chat-send').click();
  expect((await response).status()).toBe(200);
  await expect(assistant).toHaveCount(before + 1);
  await expect(tid(page, 'chat-loading')).toHaveCount(0);
  return assistant.nth(before);
}

test('AI chat (mocked): buy executes inline, sell of an unheld watched ticker fails inline', async ({
  page,
  request,
}) => {
  await openApp(page);
  await expect(tid(page, 'chat-panel')).toBeVisible();

  const aaplBefore = await heldQty(request, 'AAPL');
  const reply = await send(page, 'buy 1 AAPL');
  await expect(reply).toContainText('Mock: buying 1 AAPL');
  const buyAction = reply.locator('[data-testid="chat-action"]');
  await expect(buyAction).toHaveCount(1);
  await expect(buyAction).toHaveAttribute('data-status', 'executed');
  await expect(buyAction).toContainText('AAPL');
  expect(await heldQty(request, 'AAPL')).toBeCloseTo(aaplBefore + 1, 4);
  // The UI refetches the portfolio after a chat trade.
  await expect(tid(page, 'position-row-AAPL')).toBeVisible();

  // NFLX is on the default watchlist; make sure it is not held.
  await expect(tid(page, 'watchlist-row-NFLX')).toBeVisible();
  expect(await heldQty(request, 'NFLX')).toBe(0);

  const fail = await send(page, 'sell 1 NFLX');
  const sellAction = fail.locator('[data-testid="chat-action"]');
  await expect(sellAction).toHaveCount(1);
  await expect(sellAction).toHaveAttribute('data-status', 'failed');
  await expect(sellAction).toContainText('Insufficient shares: hold 0');

  // History survives a reload, actions included.
  await page.reload();
  await expect(tid(page, 'chat-panel').locator('[data-testid="chat-message"][data-role="user"]').last()).toContainText(
    'sell 1 NFLX',
  );
  await expect(
    tid(page, 'chat-panel').locator('[data-testid="chat-action"][data-status="failed"]').last(),
  ).toContainText('Insufficient shares: hold 0');
});
