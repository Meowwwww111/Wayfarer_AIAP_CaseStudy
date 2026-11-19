import { chromium, expect } from '@playwright/test';
import { strict as assert } from 'node:assert';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const errors = []; page.on('pageerror', error => errors.push(error.message));
let fixture;
let port = process.argv[2];
if (!port) {
  fixture = spawn('python', [fileURLToPath(new URL('./payment_fixture_server.py', import.meta.url))], { cwd: fileURLToPath(new URL('../../../', import.meta.url)), stdio: ['ignore', 'pipe', 'inherit'] });
  port = await new Promise((resolve, reject) => {
    let output = ''; const timeout = setTimeout(() => reject(new Error('Fixture startup timed out')), 15000);
    fixture.stdout.on('data', chunk => { output += chunk; if (output.includes('\n')) { clearTimeout(timeout); resolve(JSON.parse(output.split('\n')[0]).port); } });
    fixture.on('exit', code => { clearTimeout(timeout); reject(new Error(`Fixture exited ${code}`)); });
  });
}
const base = `http://127.0.0.1:${port}`;
try {
  await page.goto(base);
  console.log((await page.locator('body').innerText()).slice(0, 500));
  await page.getByRole('button', { name: /finance/i }).click();
  await page.getByRole('button', { name: 'Excel export', exact: true }).click();
  await page.getByRole('heading', { name: 'Export approved claims' }).waitFor();
  await expect(page.getByRole('button', { name: 'Finance tutorial', exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Start tutorial', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Claims', exact: true }).click();
  await page.getByRole('button', { name: /^To review/ }).click();
  await page.getByRole('textbox', { name: 'Search claims' }).fill('');
  await page.getByRole('button', { name: /^Review C-/ }).first().click();
  await page.getByRole('button', { name: 'Approve', exact: true }).click();
  await expect(page.getByRole('table', { name: 'Claims queue' })).toBeVisible();
  await page.getByRole('button', { name: 'Excel export', exact: true }).click();
  await page.getByRole('button', { name: 'Recoveries (1)', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Approved claims to export as Excel', exact: true })).toBeVisible();
  await expect(page.getByLabel('Payment date', { exact: true })).toHaveCount(0);
  await page.getByRole('checkbox', { name: /Include/ }).check();
  // A failed file download must remain recoverable without creating another export.
  await page.route('**/api/poc/payment-run-file?**', route => route.abort(), { times: 1 });
  await page.getByRole('button', { name: 'Export selected as Excel', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Retry the download below');
  const dl = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Retry Excel download', exact: true }).click();
  const download = await dl; assert.match(download.suggestedFilename(), /claim-back/);
  const overview = await (await page.request.get(base + '/api/poc/payments')).json();
  assert.equal(overview.runs.length, 1, 'Retry reuses the existing Excel export');
  assert.equal(overview.runs[0].snapshot.purpose, 'accounting_handoff');
  assert.equal(overview.accounts[0].net_paid, '1000.00', 'Excel export must not confirm money movement');
  await expect(page.getByRole('status').filter({ hasText: 'Excel downloaded' })).toHaveText('Excel downloaded.');
  await page.screenshot({ path: '/tmp/wayfarer-excel-export-desktop.png', fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: '/tmp/wayfarer-excel-export-mobile.png', fullPage: true });
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(page.getByText('Accounting follow-up (optional)', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Prepared Excel sheets' })).toHaveCount(0);
  await expect(page.getByText('Finance exports the Excel sheet', { exact: true })).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 844 });
  const fits = await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
  assert.equal(fits, true, 'No horizontal page overflow on mobile');
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ workflow: 'approve -> Excel export with retry', net_paid: '1000.00', browser_errors: errors, mobile_fits: fits }));
} finally { await browser.close(); fixture?.kill('SIGTERM'); }
