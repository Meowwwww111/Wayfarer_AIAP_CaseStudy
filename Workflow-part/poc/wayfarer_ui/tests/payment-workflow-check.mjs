import { chromium } from '@playwright/test';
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
  await page.getByRole('button', { name: 'Payments', exact: true }).click();
  await page.getByRole('heading', { name: 'Payments & corrections' }).waitFor();
  await page.getByRole('checkbox', { name: /personally approve/i }).check();
  await page.getByRole('button', { name: 'Approve adjustment', exact: true }).click();
  await page.getByRole('cell', { name: 'Claim back', exact: false }).first().waitFor();
  await page.getByRole('button', { name: 'Payment runs & spreadsheets' }).click();
  await page.getByLabel('Payment date', { exact: true }).fill('2026-11-25');
  await page.getByLabel('Cutoff (Singapore time)', { exact: true }).fill('2026-11-24T17:00');
  await page.getByRole('checkbox', { name: /Include/ }).check();
  await page.getByRole('button', { name: 'Freeze selected instructions' }).click();
  const dl = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Claim back', exact: true }).click();
  const download = await dl; assert.match(download.suggestedFilename(), /claim-back/);
  await page.getByRole('button', { name: 'Claim balances', exact: true }).click();
  await page.getByRole('row').filter({ hasText: 'Claim back' }).getByRole('button', { name: 'Record confirmation' }).click();
  await page.getByLabel('Actual amount (SGD)', { exact: true }).fill('100.00');
  await page.getByLabel('Accounting reference', { exact: true }).fill('browser-recovery-100');
  await page.getByRole('checkbox', { name: /supported by Accounting evidence/ }).check();
  await page.getByRole('button', { name: 'Save confirmation' }).click();
  await page.waitForFunction(() => Array.from(document.querySelectorAll('.payment-metrics > div')).some(el => el.querySelector('span')?.textContent === 'Net paid' && el.querySelector('strong')?.textContent === 'S$900.00'));
  const metrics = await page.locator('.payment-metrics').innerText();
  assert.match(metrics, /Net paid\s+S\$900\.00/);
  await page.screenshot({ path: '/tmp/wayfarer-payment-desktop.png', fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: '/tmp/wayfarer-payment-mobile.png', fullPage: true });
  const fits = await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
  assert.equal(fits, true, 'No horizontal page overflow on mobile');
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ workflow: 'approve recovery -> separate workbook -> confirm recovery', net_paid: '900.00', browser_errors: errors, mobile_fits: fits }));
} finally { await browser.close(); fixture?.kill('SIGTERM'); }
