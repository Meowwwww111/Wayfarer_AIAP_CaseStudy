import { test, expect } from '@playwright/test';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import AxeBuilder from '@axe-core/playwright';

test('published benchmark keeps training and retrospective test outcomes distinct from offline jobs', async ({ page }) => {
  const server = spawn('python', [fileURLToPath(new URL('./poc_fixture_server.py', import.meta.url))], { stdio: ['ignore', 'pipe', 'pipe'] });
  try {
    const fixture = await new Promise<{ url: string; bootstrap_path: string }>((resolve, reject) => {
      let output = '';
      const timer = setTimeout(() => reject(new Error('Disposable fixture startup timed out')), 15_000);
      server.once('error', error => { clearTimeout(timer); reject(error); });
      server.once('exit', code => { clearTimeout(timer); reject(new Error(`Disposable fixture exited ${code}`)); });
      server.stdout.on('data', data => { output += String(data); if (output.includes('\n')) { clearTimeout(timer); resolve(JSON.parse(output.split('\n')[0])); } });
    });
    const session = await (await page.request.get(fixture.url + 'api/poc/session')).json();
    const headers = { Origin: new URL(fixture.url).origin, 'X-CSRF-Token': session.csrf_token };
    const engineer = { username: 'fixture-engineer', display_name: 'Fixture Engineer', password: 'fictional-engineer-password' };
    expect((await page.request.post(fixture.url + 'api/poc/setup', { headers, data: { setup_token: (await readFile(fixture.bootstrap_path, 'utf8')).trim(), finance: { username: 'fixture-finance', display_name: 'Fixture Finance', password: 'fictional-finance-password' }, engineer } })).ok()).toBeTruthy();
    expect((await page.request.post(fixture.url + 'api/poc/login', { headers, data: { username: engineer.username, password: engineer.password } })).ok()).toBeTruthy();
    await page.route('**/api/poc/engineering-panel?**', async route => {
      if (new URL(route.request().url()).searchParams.get('panel') !== 'evaluations') return route.continue();
      const response = await route.fetch(); const data = await response.json();
      await route.fulfill({ response, json: { ...data, benchmark_evaluations: [{
        evaluation_id: 'benchmark-ui-fixture', run_id: 'fictional-source-run', created_at: '2026-11-19T00:00:00+00:00',
        state: 'Completed', measurement_kind: 'Frozen provider extraction and exact-cent scoring',
        prior_exposure: true, independent_holdout: false, model_weight_training: false,
        training: { dataset: { split: 'training', expectedClaimCount: 20 }, metrics: { correctCount: 19, totalExpected: 20, accuracy: .95, target: '0.99', observedTargetMet: false }, execution: { elapsed_ms: 1200 } },
        test: { dataset: { split: 'retrospective_test', expectedClaimCount: 10, accuracyPercentagePointsPerClaim: 10 }, metrics: { correctCount: 9, totalExpected: 10, accuracy: .9, target: '0.99', observedTargetMet: false }, execution: { elapsed_ms: 600 } },
        provider_usage: { external_calls: 30, model_input_tokens: 1234, model_output_tokens: 456, external_provider_spend_usd: null }, freeze: { partition_sha256: 'a'.repeat(64) },
      }] } });
    });
    await page.goto(fixture.url);
    await page.getByRole('button', { name: 'Advanced tools', exact: true }).click();
    await page.getByRole('button', { name: /^Evaluations/ }).click();
    const benchmark = page.getByRole('region', { name: 'Original claim benchmark' });
    await expect(benchmark).toBeVisible();
    await expect(benchmark.getByText('19 / 20', { exact: true })).toBeVisible();
    await expect(benchmark.getByText('9 / 10', { exact: true })).toBeVisible();
    await expect(benchmark.getByText('95.0%', { exact: true })).toBeVisible();
    await expect(benchmark.getByText('90.0%', { exact: true })).toBeVisible();
    await expect(benchmark.getByText('Observed target not met', { exact: true })).toHaveCount(2);
    await expect(benchmark).toContainText('not an unseen holdout');
    await expect(benchmark).toContainText('not establish 99%');
    await expect(benchmark.getByText('Unavailable', { exact: true })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Offline fixture jobs', exact: true })).toBeVisible();
    await expect(benchmark).not.toContainText('100.0%');
    const accessibility = await new AxeBuilder({ page }).include('.benchmark-section').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(accessibility.violations).toEqual([]);
    await page.getByRole('button', { name: 'Switch to dark mode' }).click();
    await page.setViewportSize({ width: 375, height: 812 });
    const bounds = await benchmark.boundingBox();
    expect(bounds).not.toBeNull(); expect(bounds!.x).toBeGreaterThanOrEqual(0); expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(375);
    const mobileAccessibility = await new AxeBuilder({ page }).include('.benchmark-section').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(mobileAccessibility.violations).toEqual([]);
  } finally {
    if (server.exitCode === null && server.signalCode === null) { const exited = once(server, 'exit'); server.kill('SIGTERM'); await exited; }
  }
});
