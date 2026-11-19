import { test as base, expect, type Locator, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

type Fixture = { url: string; bootstrap_path: string };
const accounts = {
  finance: { username: 'viewer-finance', display_name: 'Viewer Finance', password: 'fictional-finance-password' },
  engineer: { username: 'viewer-engineer', display_name: 'Viewer Engineer', password: 'fictional-engineer-password' },
};

const test = base.extend<{ fixture: Fixture; browserErrors: string[] }>({
  fixture: async ({}, use) => {
    const server = spawn('python', [fileURLToPath(new URL('./poc_fixture_server.py', import.meta.url))], { stdio: ['ignore', 'pipe', 'pipe'] });
    let stderr = '';
    server.stderr.on('data', data => { stderr += String(data); });
    try {
      const fixture = await new Promise<Fixture>((resolve, reject) => {
        let output = '';
        const timer = setTimeout(() => reject(new Error(`Fixture startup timed out: ${stderr}`)), 15_000);
        server.once('error', error => { clearTimeout(timer); reject(error); });
        server.once('exit', code => { clearTimeout(timer); reject(new Error(`Fixture exited ${code}: ${stderr}`)); });
        server.stdout.on('data', data => {
          output += String(data);
          if (output.includes('\n')) { clearTimeout(timer); resolve(JSON.parse(output.split('\n')[0])); }
        });
      });
      await use(fixture);
    } finally {
      if (server.exitCode === null && server.signalCode === null) {
        const exited = once(server, 'exit');
        server.kill();
        await exited;
      }
    }
  },
  browserErrors: [async ({ page }, use) => {
    const errors: string[] = [];
    page.on('pageerror', error => errors.push(error.message));
    await use(errors);
    expect(errors).toEqual([]);
  }, { auto: true }],
});

async function signIn(page: Page, fixture: Fixture, role: keyof typeof accounts) {
  const session = await (await page.request.get(fixture.url + 'api/poc/session')).json();
  const headers = { Origin: new URL(fixture.url).origin, 'X-CSRF-Token': session.csrf_token };
  const setup = await page.request.post(fixture.url + 'api/poc/setup', {
    headers, data: { setup_token: (await readFile(fixture.bootstrap_path, 'utf8')).trim(), ...accounts },
  });
  expect(setup.ok()).toBeTruthy();
  const login = await page.request.post(fixture.url + 'api/poc/login', {
    headers, data: { username: accounts[role].username, password: accounts[role].password },
  });
  expect(login.ok()).toBeTruthy();
  await page.goto(fixture.url);
}

async function panUpAndLeft(page: Page, source: Locator) {
  const before = await source.evaluate(node => ({ left: node.scrollLeft, top: node.scrollTop }));
  const bounds = await source.boundingBox();
  expect(bounds).not.toBeNull();
  await page.mouse.move(bounds!.x + bounds!.width * .75, bounds!.y + bounds!.height * .75);
  await page.mouse.down();
  await expect(source).toHaveClass(/document-is-panning/);
  // Leave the pane while dragging to exercise pointer capture as well as both axes.
  await page.mouse.move(Math.max(1, bounds!.x - 20), bounds!.y + bounds!.height * .25, { steps: 12 });
  await page.mouse.up();
  await expect(source).not.toHaveClass(/document-is-panning/);
  await expect.poll(() => source.evaluate(node => node.scrollLeft)).toBeGreaterThan(before.left + 30);
  await expect.poll(() => source.evaluate(node => node.scrollTop)).toBeGreaterThan(before.top + 30);
  return source.evaluate(node => ({ left: node.scrollLeft, top: node.scrollTop }));
}

async function expectPosition(source: Locator, expected: { left: number; top: number }) {
  await expect.poll(() => source.evaluate((node, saved) => Math.abs(node.scrollLeft - saved.left), expected)).toBeLessThan(3);
  await expect.poll(() => source.evaluate((node, saved) => Math.abs(node.scrollTop - saved.top), expected)).toBeLessThan(3);
}

test('Finance can zoom and drag originals, restore both axes, and compare independently', async ({ page, fixture }) => {
  await signIn(page, fixture, 'finance');
  await page.getByLabel('Search claims').fill('C-DEMO-0002');
  await page.getByRole('button', { name: 'Review C-DEMO-0002', exact: true }).click();
  const primary = page.locator('.source-primary');
  const source = primary.locator('.source-scroll');
  await expect(primary.locator('.source-original-page')).toHaveCount(2);
  await expect(primary.locator('.source-original-page[data-rendered="true"]').first()).toBeVisible();
  await expect(primary.getByRole('button', { name: 'Hand tool for claim', exact: true })).toHaveAttribute('aria-pressed', 'true');
  for (let step = 0; step < 10; step += 1) await primary.getByRole('button', { name: 'Zoom in claim', exact: true }).click();
  await expect(primary.getByLabel('claim zoom', { exact: true })).toHaveText('200%');
  const panned = await panUpAndLeft(page, source);
  await page.getByRole('tab', { name: /manifest/ }).click();
  await page.getByRole('tab', { name: /claim/ }).first().click();
  await expect(primary.locator('.source-original-page')).toHaveCount(2);
  await expect(primary.locator('.source-original-page[data-rendered="true"]').first()).toBeVisible();
  await expect(primary.getByLabel('claim zoom', { exact: true })).toHaveText('200%');
  await expectPosition(source, panned);

  await page.getByRole('button', { name: 'Compare two sources' }).click();
  await page.getByLabel('Comparison document').selectOption({ label: 'rooming · Available' });
  const secondary = page.locator('.source-secondary');
  await expect(secondary.locator('.source-original-page[data-rendered="true"]')).toHaveCount(1);
  await primary.getByRole('button', { name: 'Zoom in claim', exact: true }).click();
  await expect(primary.getByLabel('claim zoom', { exact: true })).toHaveText('210%');
  await expect(secondary.getByLabel('rooming zoom', { exact: true })).toHaveText('100%');
  await primary.getByRole('button', { name: 'Fit claim to width', exact: true }).click();
  await expect(primary.getByLabel('claim zoom', { exact: true })).toHaveText('100%');
  await expect.poll(() => source.evaluate(node => node.scrollWidth - node.clientWidth)).toBeLessThanOrEqual(1);
  await primary.getByRole('button', { name: 'Reset claim view', exact: true }).click();
  await expectPosition(source, { left: 0, top: 0 });
  await page.getByLabel('Comparison document').selectOption('current-source-text');
  await expect(secondary.locator('.source-paper-heading')).toContainText('EXTRACTED TEXT');
  await expect(primary.locator('.source-original-page')).toHaveCount(2);
  await secondary.getByRole('button', { name: 'Zoom in claim', exact: true }).click();
  await expect(secondary.getByLabel('claim zoom', { exact: true })).toHaveText('110%');
  await expect(primary.getByLabel('claim zoom', { exact: true })).toHaveText('100%');
  expect(await page.locator('.source-pane').evaluateAll(nodes => new Set(nodes.map(node => node.id)).size)).toBe(2);
  await page.getByRole('tab', { name: /manifest/ }).click();
  await expect(secondary.locator('.source-paper-heading')).toContainText('manifest');
  await page.getByRole('tab', { name: /claim/ }).first().click();
  await expect(secondary.getByLabel('claim zoom', { exact: true })).toHaveText('110%');
  await primary.getByRole('button', { name: 'Show extracted text for claim', exact: true }).click();
  await expect(primary.getByRole('button', { name: 'Hand tool for claim', exact: true })).toHaveAttribute('aria-pressed', 'false');
  await primary.locator('.source-block p').first().dblclick();
  await expect.poll(() => page.evaluate(() => window.getSelection()?.toString().length || 0)).toBeGreaterThan(0);
});

test('Finance compares recorded evidence and values with source-page navigation', async ({ page, fixture }) => {
  await signIn(page, fixture, 'finance');
  await page.getByLabel('Search claims').fill('C-DEMO-0002');
  await page.getByRole('button', { name: 'Review C-DEMO-0002', exact: true }).click();
  await page.getByRole('button', { name: 'Compare two sources' }).click();
  const evidence = page.getByRole('region', { name: 'Extracted field comparison' });
  await expect(evidence).toBeVisible();
  await expect(evidence.getByText('Review status: Not recorded').first()).toBeVisible();
  const queue = await (await page.request.get(fixture.url + 'api/poc/queue')).json();
  const claim = queue.claims.find((item: { claim_id: string }) => item.claim_id === 'C-DEMO-0002');
  await expect(evidence.locator('.evidence-field').filter({ has: page.getByRole('heading', { name: 'Tour days', exact: true }) }).locator('.evidence-value strong')).toHaveText(String(claim.input.days));
  await expect(evidence.locator('.evidence-location').first()).toBeVisible();
  await evidence.locator('.evidence-location').first().click();
  await expect(evidence.locator('[data-active="true"]')).toHaveCount(1);
  await expect(page.locator('.source-primary .source-original-page[data-rendered="true"]').first()).toBeVisible();
  const summary = page.locator('.amount-summary');
  await expect(summary).toContainText('Claimed');
  await expect(summary).toContainText('Calculated');
  await expect(summary).toContainText('Difference');
  expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze()).violations).toEqual([]);
  await page.getByRole('button', { name: 'Switch to dark mode' }).click();
  expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze()).violations).toEqual([]);
  await page.screenshot({ path: '../output/poc-checks/claim-evidence-desktop.png' });
  for (const width of [1024, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    expect((await evidence.boundingBox())!.height).toBeGreaterThan(100);
    await expect(page.locator('.decision-footer')).toBeVisible();
  }
  await page.screenshot({ path: '../output/poc-checks/claim-evidence-mobile.png' });
});

test('Maintenance can drag enlarged evidence and use citations within each desktop stage', async ({ page, fixture }) => {
  await signIn(page, fixture, 'engineer');
  await page.getByRole('button', { name: 'Seed 3 demo reports', exact: true }).click();
  const comparison = page.getByRole('region', { name: 'Source comparison for C-0911', exact: true });
  const source = comparison.locator('.maintenance-source-scroll');
  await expect(comparison.locator('.source-original-page[data-rendered="true"]').first()).toBeVisible();
  for (let step = 0; step < 10; step += 1) await comparison.getByRole('button', { name: 'Zoom in source', exact: true }).click();
  await expect(comparison.getByLabel('source zoom', { exact: true })).toHaveText('200%');
  const panned = await panUpAndLeft(page, source);

  const selector = comparison.getByLabel('Source document', { exact: true });
  const originalId = await selector.inputValue();
  const otherId = await selector.locator('option').evaluateAll((options, selected) => options.map(option => option.getAttribute('value')).find(value => value && value !== selected), originalId);
  expect(otherId).toBeTruthy();
  await selector.selectOption(otherId!);
  await expect(comparison.getByLabel('source zoom', { exact: true })).toHaveText('100%');
  await selector.selectOption(originalId);
  await expect(comparison.getByLabel('source zoom', { exact: true })).toHaveText('200%');
  await expectPosition(source, panned);
  await comparison.getByRole('button', { name: 'Fit source to width', exact: true }).click();
  await expect(comparison.getByLabel('source zoom', { exact: true })).toHaveText('100%');
  await expect.poll(() => source.evaluate(node => node.scrollWidth - node.clientWidth)).toBeLessThanOrEqual(1);
  await comparison.getByRole('button', { name: 'Reset source view', exact: true }).click();
  await expectPosition(source, { left: 0, top: 0 });
  await comparison.locator('.maintenance-citation').first().click();
  await expect(comparison.locator('.maintenance-citation-quote')).toContainText('Cited source · page');
  await expect(comparison.locator('.source-original-page[data-highlight="true"]').first()).toBeVisible();
  await comparison.getByRole('button', { name: 'Extracted text', exact: true }).click();
  await expect(comparison.getByRole('button', { name: 'Hand tool for source', exact: true })).toHaveAttribute('aria-pressed', 'false');

  for (const size of [{ width: 1440, height: 900 }, { width: 1366, height: 768 }]) {
    await page.setViewportSize(size);
    for (const stage of ['Flags', 'Improve', 'Evaluate', 'Releases']) {
      await page.getByRole('navigation', { name: 'Maintenance stages' }).getByRole('button', { name: new RegExp(stage) }).click();
      await expect.poll(() => page.locator('.maintenance-workspace').evaluate(node => ({
        pageFits: document.documentElement.scrollWidth <= innerWidth + 1 && document.documentElement.scrollHeight <= innerHeight + 1,
        workspaceFits: node.scrollWidth <= node.clientWidth + 1 && node.scrollHeight <= node.clientHeight + 1,
      })), `${stage} at ${size.width}×${size.height}`).toEqual({ pageFits: true, workspaceFits: true });
    }
  }
});
