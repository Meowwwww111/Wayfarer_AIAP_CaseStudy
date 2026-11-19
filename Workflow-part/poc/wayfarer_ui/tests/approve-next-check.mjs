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
  fixture = spawn('python', [fileURLToPath(new URL('./payment_fixture_server.py', import.meta.url)), '--review-queue'], { cwd: fileURLToPath(new URL('../../../', import.meta.url)), stdio: ['ignore', 'pipe', 'inherit'] });
  port = await new Promise((resolve, reject) => {
    let output = ''; const timeout = setTimeout(() => reject(new Error('Fixture startup timed out')), 15000);
    fixture.stdout.on('data', chunk => { output += chunk; if (output.includes('\n')) { clearTimeout(timeout); resolve(JSON.parse(output.split('\n')[0]).port); } });
    fixture.on('exit', code => { clearTimeout(timeout); reject(new Error(`Fixture exited ${code}`)); });
  });
}
const base = `http://127.0.0.1:${port}`;
try {
  await page.goto(base);
  await page.getByRole('button', { name: /finance/i }).click();
  await expect(page.getByRole('table', { name: 'Claims queue' })).toBeVisible();
  await expect(page.locator('.cell-status')).not.toContainText(['Awaiting payment approval']);
  const links = page.getByRole('button', { name: /^Review C-/ });
  await expect(links).toHaveCount(2);
  const first = await links.first().innerText();
  await links.first().click();
  await expect(page.locator('.review-heading h1')).toHaveText(first);
  await expect(page.getByText('Approval for Excel export', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Approve', exact: true }).click();
  await expect(page.locator('.review-heading h1')).not.toHaveText(first);
  await expect(page.getByRole('button', { name: 'Approve', exact: true })).toBeEnabled();
  await page.getByRole('button', { name: 'Approve', exact: true }).click();
  await expect(page.getByRole('table', { name: 'Claims queue' })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Review C-/ })).toHaveCount(0);
  await page.getByRole('button', { name: 'Excel export', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Approved claims to export as Excel' })).toBeVisible();
  await page.getByRole('checkbox', { name: 'Select all approved claims' }).check();
  await expect(page.locator('.payment-export-action')).toContainText('1 selected · S$500.00');
  await page.getByRole('button', { name: 'Recoveries (1)', exact: true }).click();
  await page.getByRole('checkbox', { name: 'Select all approved claims' }).check();
  await expect(page.locator('.payment-export-action')).toContainText('1 selected · S$100.00');
  const overview = await (await page.request.get(base + '/api/poc/payments')).json();
  assert.equal(overview.runs.length, 0, 'Approval must not export automatically');
  assert.deepEqual(errors, []);
  await page.screenshot({ path: '/tmp/wayfarer-approve-next-export.png', fullPage: true });
  console.log('PASS: approve -> next outstanding claim -> empty queue -> selectable Excel payment and recovery');
} finally { await browser.close(); fixture?.kill('SIGTERM'); }
