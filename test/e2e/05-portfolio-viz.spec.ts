import { expect, test } from '@playwright/test';
import { openApp, parseRgb, tid, trade, uiQty } from './helpers';

test('portfolio visualisation: heatmap tiles coloured by P&L, P&L chart has points', async ({ page }) => {
  await openApp(page);

  // Relative: hold at least two positions so the heatmap has tiles.
  for (const t of ['NVDA', 'TSLA']) {
    if ((await uiQty(page, t)) === 0) await trade(page, t, 1, 'buy');
  }

  const heatmap = tid(page, 'heatmap');
  await expect(heatmap).toBeVisible();
  const tiles = heatmap.locator('[data-testid^="heatmap-tile-"]');
  await expect.poll(() => tiles.count()).toBeGreaterThanOrEqual(2);

  // Every held position has a tile.
  const held = await tid(page, 'positions-table')
    .locator('[data-testid^="position-row-"]')
    .evaluateAll((els) => els.map((e) => e.getAttribute('data-testid')!.replace('position-row-', '')));
  for (const t of held) await expect(tid(page, `heatmap-tile-${t}`)).toBeVisible();

  // Let prices move away from cost so at least one tile is profit or loss.
  await expect
    .poll(async () => {
      const states = await tiles.evaluateAll((els) => els.map((e) => e.getAttribute('data-pnl')));
      return states.some((s) => s === 'profit' || s === 'loss');
    }, { timeout: 20_000 })
    .toBe(true);

  // Colours: profit tiles are green-dominant, loss tiles red-dominant. Tiles animate their background,
  // and near-zero P&L can flip state, so poll until every tile's colour has settled on its state.
  // data-pnl and the colour are read in one evaluate so a tick cannot change one between the reads.
  await expect
    .poll(
      async () => {
        const samples = await tiles.evaluateAll((els) =>
          els.map((e) => ({
            id: e.getAttribute('data-testid'),
            pnl: e.getAttribute('data-pnl'),
            bg: getComputedStyle(e).backgroundColor,
          })),
        );
        const problems: string[] = [];
        for (const s of samples) {
          if (!['profit', 'loss', 'flat'].includes(s.pnl ?? '')) problems.push(`${s.id} data-pnl=${s.pnl}`);
          const c = parseRgb(s.bg);
          if (!c) problems.push(`${s.id} bg=${s.bg}`);
          else if (s.pnl === 'profit' && !(c.g > c.r)) problems.push(`${s.id} profit but ${s.bg}`);
          else if (s.pnl === 'loss' && !(c.r > c.g)) problems.push(`${s.id} loss but ${s.bg}`);
        }
        return problems;
      },
      { message: 'heatmap tile colours should match data-pnl', timeout: 20_000, intervals: [250] },
    )
    .toEqual([]);

  // P&L chart: snapshots are recorded after every trade, so there are points to plot.
  const pnl = tid(page, 'pnl-chart');
  await expect(pnl).toBeVisible();
  await expect.poll(async () => Number(await pnl.getAttribute('data-points'))).toBeGreaterThanOrEqual(1);
  await expect(pnl.locator('canvas').first()).toBeVisible();

  // A further trade adds a snapshot, which the chart picks up after its post-trade refetch.
  const before = Number(await pnl.getAttribute('data-points'));
  await page.waitForTimeout(1100); // keep the new snapshot out of the previous one's second
  await trade(page, 'NVDA', 1, 'buy');
  await expect.poll(async () => Number(await pnl.getAttribute('data-points'))).toBeGreaterThan(before);
});
