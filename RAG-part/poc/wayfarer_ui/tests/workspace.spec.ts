import { execFileSync } from 'node:child_process';
import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';
import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';
import { test, expect } from './fixtures';

async function signIn(page: Page, url: string, profile = 'finance') {
  await page.goto(url);
  await page.getByLabel('Demo profile', { exact: true }).selectOption(profile);
  await page.getByRole('button', { name: 'Enter demo workspace', exact: true }).last().click();
  await expect(page.getByRole('button', { name: 'C-TEST-A', exact: true })).toBeVisible();
}

// An unauthenticated session check on the sign-in screen is expected to return
// 401. Every other console error and every uncaught page error remains a failure.
function expectCleanConsole(errors: string[], allowedHttpRoutes: string[] = []) {
  expect(errors.filter(error => !(
    error.includes('Failed to load resource:') &&
    (error.includes('/api/harness/session') && error.includes('401') ||
      allowedHttpRoutes.some(route => error.includes(route)))
  ))).toEqual([]);
}

async function expectNoPageOverflow(page: Page) {
  const dimensions = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    page: document.documentElement.scrollWidth,
  }));
  expect(dimensions.page).toBeLessThanOrEqual(dimensions.viewport);
}

async function expectAccessible(page: Page, view: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(() => Promise.all(document.getAnimations().map(animation => animation.finished)));
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  expect.soft(results.violations.map(violation => ({
    id: violation.id, impact: violation.impact,
    nodes: violation.nodes.map(node => ({ target: node.target, failure: node.failureSummary })),
  })), view).toEqual([]);
}

async function correctAndValidate(page: Page, claimId: string, patch: Record<string, string>, reason: string) {
  return page.evaluate(async ({ claimId, patch, reason }) => {
    const queue = await (await fetch('/api/harness/queue')).json();
    const claim = queue.claims.find((item: { claim_id: string }) => item.claim_id === claimId);
    const headers = { 'Content-Type': 'application/json', 'X-Wayfarer-Token': document.querySelector<HTMLMetaElement>('meta[name="csrf-token"]')!.content };
    const post = async (route: string, body: object) => {
      const response = await fetch(`/api/harness/${route}`, { method: 'POST', headers, body: JSON.stringify(body) });
      if (!response.ok) throw new Error(`Fixture correction rejected: ${response.status}`);
      return response.json();
    };
    const corrected = await post('correct', { run_id: queue.run_id, claim_id: claimId, patch, expected_revision: claim.revision_token, reason_code: reason, operation_key: crypto.randomUUID() });
    return post('validate', { run_id: queue.run_id, claim_id: claimId, expected_revision: corrected.revision_token, operation_key: crypto.randomUUID() });
  }, { claimId, patch, reason });
}

test('Finance reviews real evidence and exports only the personally approved selection', async ({ page, harnessUrl, browserErrors }, testInfo) => {
  await signIn(page, harnessUrl);
  await expect(page.getByRole('button', { name: 'C-TEST-B', exact: true })).toBeVisible();
  await expect(page.getByText('AS-TEST-A', { exact: true })).toBeVisible();
  await mkdir(resolve('../output/ui-checks'), { recursive: true });
  await page.screenshot({ animations: 'disabled', path: resolve('../output/ui-checks/desktop-1440.png') });

  const search = page.getByRole('searchbox', { name: 'Search claims' });
  await search.fill('AS-TEST-A');
  await expect(page.getByRole('button', { name: 'C-TEST-A', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'C-TEST-B', exact: true })).toHaveCount(0);
  await search.fill('no-such-fixture');
  await expect(page.getByText('No claims match this view', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Clear claim search', exact: true }).click();
  await page.getByRole('button', { name: /^Needs attention/ }).click();
  await expect(page.getByText('No claims match this view', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: /^Ready to review/ }).click();
  await expect(page.getByRole('button', { name: 'C-TEST-B', exact: true })).toBeVisible();

  const openClaim = page.getByRole('button', { name: 'View C-TEST-A', exact: true });
  await openClaim.click();
  const detail = page.getByRole('dialog', { name: 'C-TEST-A', exact: true });
  await expect(detail.getByRole('heading', { name: 'Source evidence' })).toBeVisible();
  await expect(detail.getByText('claims/C-TEST-A/claim.pdf', { exact: true })).toBeVisible();
  await expect(detail.getByText('Total claimed S$350.00', { exact: true })).toBeVisible();
  await expect(detail.getByText('Scheduled departure: 09:00', { exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(detail).toHaveCount(0);
  await expect(openClaim).toBeFocused();

  await page.getByRole('checkbox', { name: 'Select C-TEST-A', exact: true }).check();
  await expect(page.getByRole('checkbox', { name: 'Select C-TEST-B', exact: true })).not.toBeChecked();
  const snapshotResponse = page.waitForResponse(response => response.url().endsWith('/api/harness/snapshot') && response.request().method() === 'POST');
  await page.getByRole('button', { name: /^Review selected/ }).click();
  const snapshot = await snapshotResponse;
  expect(snapshot.status()).toBe(200);
  expect(snapshot.request().postDataJSON().claim_ids).toEqual(['C-TEST-A']);
  expect(Object.keys(snapshot.request().postDataJSON().expected_revisions)).toEqual(['C-TEST-A']);
  const batch = await snapshot.json();
  expect(batch.members.map((member: { claim_id: string }) => member.claim_id)).toEqual(['C-TEST-A']);
  const review = page.getByRole('dialog');
  await expect(review.getByText('C-TEST-A', { exact: true })).toBeVisible();
  await expect(review.getByText('C-TEST-B', { exact: true })).toHaveCount(0);
  const consent = review.getByRole('checkbox', { name: 'I personally approve this exact batch', exact: true });
  const approve = review.getByRole('button', { name: 'Approve exact batch', exact: true });
  await expect(consent).not.toBeChecked();
  await expect(approve).toBeDisabled();
  await page.screenshot({ animations: 'disabled', path: resolve('../output/ui-checks/exact-batch-review-1440.png') });
  await consent.check();
  await expect(approve).toBeEnabled();
  const decisionResponse = page.waitForResponse(response => response.url().endsWith('/api/harness/decision'));
  await approve.click();
  const decision = await decisionResponse;
  expect(decision.status()).toBe(200);
  expect(decision.request().postDataJSON()).toMatchObject({ batch_id: batch.batch_id, digest: batch.digest, consent: true, decision: 'approve' });

  const downloadEvent = page.waitForEvent('download');
  await review.getByRole('button', { name: 'Download approved XLSX', exact: true }).click();
  const download = await downloadEvent;
  expect(download.suggestedFilename()).toMatch(/\.xlsx$/);
  const workbook = testInfo.outputPath('approved-fictional-selection.xlsx');
  await download.saveAs(workbook);
  const sheet = execFileSync('python', ['-c', 'import sys,zipfile; print(zipfile.ZipFile(sys.argv[1]).read("xl/worksheets/sheet1.xml").decode())', workbook], { encoding: 'utf8' });
  expect(sheet).toContain('C-TEST-A');
  expect(sheet).not.toContain('C-TEST-B');
  expectCleanConsole(browserErrors);
});

test('changing to a read-only identity clears selection and the API denies mutation', async ({ page, harnessUrl, browserErrors }) => {
  await signIn(page, harnessUrl);
  await page.getByRole('checkbox', { name: 'Select C-TEST-A', exact: true }).check();
  const snapshotResponse = page.waitForResponse(response => response.url().endsWith('/api/harness/snapshot'));
  await page.getByRole('button', { name: /^Review selected/ }).click();
  const batch = await (await snapshotResponse).json();
  await page.keyboard.press('Escape');
  await page.getByRole('checkbox', { name: 'Select C-TEST-B', exact: true }).check();
  await expect(page.getByRole('checkbox', { name: 'Select C-TEST-B', exact: true })).toBeChecked();
  await page.getByLabel('Demo profile', { exact: true }).selectOption('auditor');
  await page.getByRole('button', { name: 'Switch profile', exact: true }).click();
  await expect(page.getByText('Read-only review', { exact: true })).toBeVisible();
  await expect(page.getByRole('checkbox', { name: 'Select C-TEST-A', exact: true })).not.toBeChecked();
  await expect(page.getByRole('checkbox', { name: 'Select C-TEST-B', exact: true })).not.toBeChecked();
  await expect(page.getByRole('checkbox', { name: 'Select C-TEST-B', exact: true })).toBeDisabled();
  await expect(page.getByRole('button', { name: /^Review selected/ })).toHaveCount(0);
  expectCleanConsole(browserErrors);

  const statuses = await page.evaluate(async ({ batchId, digest }) => {
    const queue = await (await fetch('/api/harness/queue')).json();
    const claim = queue.claims[1];
    const headers = { 'Content-Type': 'application/json', 'X-Wayfarer-Token': document.querySelector<HTMLMetaElement>('meta[name="csrf-token"]')!.content };
    const snapshot = await fetch('/api/harness/snapshot', { method: 'POST', headers, body: JSON.stringify({ run_id: queue.run_id, claim_ids: [claim.claim_id], expected_revisions: { [claim.claim_id]: claim.revision_token }, operation_key: crypto.randomUUID() }) });
    const decision = await fetch('/api/harness/decision', { method: 'POST', headers, body: JSON.stringify({ batch_id: batchId, digest, decision: 'approve', consent: true, reason_code: null, operation_key: crypto.randomUUID() }) });
    return [snapshot.status, decision.status];
  }, { batchId: batch.batch_id, digest: batch.digest });
  expect(statuses).toEqual([403, 403]);
  expectCleanConsole(browserErrors, ['/api/harness/snapshot', '/api/harness/decision']);
});

test('mobile workspace and keyboard dialogs fit the viewport', async ({ page, harnessUrl, browserErrors }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, harnessUrl);
  await mkdir(resolve('../output/ui-checks'), { recursive: true });
  await page.screenshot({ animations: 'disabled', path: resolve('../output/ui-checks/mobile-390.png') });
  await expectNoPageOverflow(page);
  await page.setViewportSize({ width: 375, height: 812 });
  await expectNoPageOverflow(page);
  await page.screenshot({ animations: 'disabled', path: resolve('../output/ui-checks/mobile-375.png') });
  const runPicker = page.locator('.run-picker > summary');
  await runPicker.click();
  await expect(page.getByRole('textbox', { name: 'Run reference', exact: true })).toBeVisible();
  await expectNoPageOverflow(page);
  await runPicker.click();
  await page.getByRole('button', { name: 'C-TEST-A', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'C-TEST-A', exact: true });
  await expect(dialog.getByRole('heading', { name: 'Source evidence' })).toBeVisible();
  await expectNoPageOverflow(page);
  for (let index = 0; index < 12; index++) {
    await page.keyboard.press('Tab');
    expect(await dialog.evaluate(element => element.contains(document.activeElement))).toBe(true);
  }
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'C-TEST-A', exact: true })).toBeFocused();
  await page.getByRole('checkbox', { name: 'Select C-TEST-A', exact: true }).check();
  await page.getByRole('button', { name: /^Review selected/ }).click();
  const batchDialog = page.getByRole('dialog');
  await expect(batchDialog.getByRole('checkbox', { name: 'I personally approve this exact batch', exact: true })).toBeVisible();
  await expectNoPageOverflow(page);
  await page.screenshot({ animations: 'disabled', path: resolve('../output/ui-checks/exact-batch-review-mobile-375.png') });
  for (let index = 0; index < 12; index++) {
    await page.keyboard.press('Tab');
    expect(await batchDialog.evaluate(element => element.contains(document.activeElement))).toBe(true);
  }
  await page.keyboard.press('Escape');
  await expect(batchDialog).toHaveCount(0);
  await expect.poll(() => page.evaluate(() => document.activeElement?.tagName)).not.toBe('BODY');
  await expect(page.locator(':focus')).toBeInViewport();
  expectCleanConsole(browserErrors);
});

test('unapproved policy revisions appear as attention items and cannot enter a batch', async ({ page, harnessUrl, browserErrors }) => {
  await mkdir(resolve('../output/ui-checks'), { recursive: true });
  await signIn(page, harnessUrl);
  const states = await page.evaluate(async () => {
    const headers = { 'Content-Type': 'application/json', 'X-Wayfarer-Token': document.querySelector<HTMLMetaElement>('meta[name="csrf-token"]')!.content };
    const post = async (route: string, body: object) => {
      const response = await fetch(`/api/harness/${route}`, { method: 'POST', headers, body: JSON.stringify(body) });
      if (!response.ok) throw new Error(`Fixture setup rejected: ${response.status}`);
      return response.json();
    };
    const before = await (await fetch('/api/harness/queue')).json();
    await post('context', { run_id: before.run_id, patch: { policy_approved: false }, operation_key: crypto.randomUUID() });
    const unverified = await (await fetch('/api/harness/queue')).json();
    const result: string[] = [];
    for (const claim of unverified.claims) {
      const validated = await post('validate', { run_id: unverified.run_id, claim_id: claim.claim_id, expected_revision: claim.revision_token, operation_key: crypto.randomUUID() });
      result.push(validated.state);
    }
    return result;
  });
  expect(states).toEqual(['PolicyBlocked', 'PolicyBlocked']);
  await page.getByRole('button', { name: 'Refresh workspace', exact: true }).click();
  await expect(page.getByText('2 claims need your attention.', { exact: true })).toBeVisible();
  await expect(page.getByText('Your current run is up to date.', { exact: true })).toHaveCount(0);
  await expect(page.locator('.metric-card').filter({ has: page.getByText('Needs attention', { exact: true }) }).locator('.metric-value')).toHaveText('2');
  await expect(page.locator('.metric-card').filter({ has: page.getByText('Ready to review', { exact: true }) }).locator('.metric-value')).toHaveText('0');
  await page.getByRole('button', { name: /^Needs attention/ }).click();
  await expect(page.getByRole('button', { name: /^Needs attention/ })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('.status-pill[data-tone="warning"]').filter({ hasText: 'Policy blocked' })).toHaveCount(2);
  await expect(page.getByRole('checkbox', { name: 'Select C-TEST-A', exact: true })).toBeDisabled();
  await expect(page.getByRole('checkbox', { name: 'Select C-TEST-B', exact: true })).toBeDisabled();
  await page.screenshot({ animations: 'disabled', path: resolve('../output/ui-checks/policy-blocked-1440.png') });
  await expectAccessible(page, 'Actual policy-blocked claims');
  await page.getByRole('button', { name: /^Ready to review/ }).click();
  await expect(page.getByText('No claims match this view', { exact: true })).toBeVisible();
  expectCleanConsole(browserErrors);
});

test('financial differences and zero-delta Ops amendments need attention while remaining eligible', async ({ page, harnessUrl, browserErrors }) => {
  await mkdir(resolve('../output/ui-checks'), { recursive: true });
  await signIn(page, harnessUrl);
  const mismatch = await correctAndValidate(page, 'C-TEST-A', { claimed_amount: '360.00' }, 'EVIDENCE_CORRECTION');
  expect(mismatch.state).toBe('ReviewReady');
  expect(mismatch.calculation).toMatchObject({ calculated_amount: '350.00', delta: '-10.00' });
  expect(mismatch.calculation.reasons).toContain('CLAIM_AMOUNT_MISMATCH');
  await page.getByRole('button', { name: 'Refresh workspace', exact: true }).click();
  const attentionMetric = page.locator('.metric-card').filter({ has: page.getByText('Needs attention', { exact: true }) }).locator('.metric-value');
  await expect(attentionMetric).toHaveText('1');
  await page.getByRole('button', { name: /^Needs attention/ }).click();
  const mismatchRow = page.getByRole('row').filter({ has: page.getByRole('button', { name: 'C-TEST-A', exact: true }) });
  await expect(mismatchRow.getByRole('cell', { name: '-10.00', exact: true })).toBeVisible();
  await expect(mismatchRow.locator('.status-pill[data-tone="warning"]')).toHaveText('Review difference');
  await expect(page.getByRole('button', { name: 'C-TEST-B', exact: true })).toHaveCount(0);
  await expect(page.getByRole('checkbox', { name: 'Select C-TEST-A', exact: true })).toBeEnabled();

  const ops = await correctAndValidate(page, 'C-TEST-B', { ops_daily_rate: '70.00' }, 'OPS_REVIEW');
  expect(ops.state).toBe('ReviewReady');
  expect(ops.calculation).toMatchObject({ calculated_amount: '420.00', delta: '0.00' });
  expect(ops.calculation.reasons).toContain('OPS_AMENDMENT_REVIEW');
  await page.getByRole('button', { name: 'Refresh workspace', exact: true }).click();
  await expect(attentionMetric).toHaveText('2');
  const opsRow = page.getByRole('row').filter({ has: page.getByRole('button', { name: 'C-TEST-B', exact: true }) });
  await expect(opsRow.getByRole('cell', { name: '0.00', exact: true })).toBeVisible();
  await expect(opsRow.locator('.status-pill[data-tone="warning"]')).toHaveText('Review needed');
  await expect(page.getByRole('checkbox', { name: 'Select C-TEST-B', exact: true })).toBeEnabled();
  await page.screenshot({ animations: 'disabled', path: resolve('../output/ui-checks/financial-differences-1440.png') });
  await expectAccessible(page, 'Actual financial-difference and Ops-review claims');
  await page.getByRole('checkbox', { name: 'Select C-TEST-A', exact: true }).check();
  await page.getByRole('checkbox', { name: 'Select C-TEST-B', exact: true }).check();
  const snapshotResponse = page.waitForResponse(response => response.url().endsWith('/api/harness/snapshot'));
  await page.getByRole('button', { name: /^Review selected/ }).click();
  const snapshot = await snapshotResponse;
  expect(snapshot.status()).toBe(200);
  const batch = await snapshot.json();
  expect(batch.members.map((member: { claim_id: string }) => member.claim_id)).toEqual(['C-TEST-A', 'C-TEST-B']);
  const review = page.getByRole('dialog');
  await expect(review.getByRole('button', { name: 'Approve exact batch', exact: true })).toBeDisabled();
  await expect(attentionMetric).toHaveText('2');
  await review.getByRole('checkbox', { name: 'I personally approve this exact batch', exact: true }).check();
  await review.getByRole('button', { name: 'Approve exact batch', exact: true }).click();
  await expect(attentionMetric).toHaveText('0');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByText('No claims match this view', { exact: true })).toBeVisible();
  const afterApproval = await (await page.context().request.get(`${harnessUrl}/api/harness/queue`)).json();
  expect(afterApproval.claims.map((claim: { state: string }) => claim.state)).toEqual(['Approved', 'Approved']);
  expect(afterApproval.claims[0].calculation.reasons).toContain('CLAIM_AMOUNT_MISMATCH');
  expect(afterApproval.claims[1].calculation.reasons).toContain('OPS_AMENDMENT_REVIEW');
  expectCleanConsole(browserErrors);
});

test('a real authenticated workspace renders the empty queue state', async ({ page, harnessUrl, browserErrors }) => {
  await page.route('**/api/harness/queue*', async route => {
    const response = await route.fetch();
    if (!response.ok()) { await route.fulfill({ response }); return; }
    const queue = await response.json();
    await route.fulfill({ response, json: { ...queue, claims: [], batches: [] } });
  });
  await page.goto(harnessUrl);
  await page.getByLabel('Demo profile', { exact: true }).selectOption('finance');
  await page.getByRole('button', { name: 'Enter demo workspace', exact: true }).last().click();
  await expect(page.getByText('No claims in this run', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Review selected/ })).toBeDisabled();
  expectCleanConsole(browserErrors);
});

test('an unavailable queue shows a bounded error without exposing server text', async ({ page, harnessUrl, browserErrors }) => {
  await page.route('**/api/harness/queue*', route => route.fulfill({ status: 409, contentType: 'application/json', json: { error: 'RUN_NOT_FOUND', detail: 'PRIVATE_SERVER_TRACE_NEVER_RENDER' } }));
  await page.goto(harnessUrl);
  await page.getByLabel('Demo profile', { exact: true }).selectOption('finance');
  await page.getByRole('button', { name: 'Enter demo workspace', exact: true }).last().click();
  await expect(page.getByText('No admitted claim run was found. Check the run reference or load the latest run.', { exact: true })).toBeVisible();
  await expect(page.getByText('PRIVATE_SERVER_TRACE_NEVER_RENDER')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'C-TEST-A', exact: true })).toHaveCount(0);
  expectCleanConsole(browserErrors, ['/api/harness/queue']);
});

test('populated claims, source drawer and personal-consent dialog pass WCAG A/AA checks', async ({ page, harnessUrl, browserErrors }) => {
  await mkdir(resolve('../output/ui-checks'), { recursive: true });
  await signIn(page, harnessUrl);
  await expectAccessible(page, 'Populated Finance workspace');
  await page.getByRole('button', { name: 'View C-TEST-A', exact: true }).click();
  await expect(page.getByRole('dialog').getByRole('heading', { name: 'Source evidence' })).toBeVisible();
  await page.screenshot({ animations: 'disabled', path: resolve('../output/ui-checks/claim-detail-1440.png') });
  await expectAccessible(page, 'Actual claim source-evidence drawer');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByRole('checkbox', { name: 'Select C-TEST-A', exact: true }).check();
  await page.getByRole('button', { name: /^Review selected/ }).click();
  await expect(page.getByRole('dialog').getByRole('checkbox', { name: 'I personally approve this exact batch', exact: true })).toBeVisible();
  await expectAccessible(page, 'Unchecked personal-consent dialog');
  expectCleanConsole(browserErrors);
});

test('an interrupted committed export recovers with the original key for the same identity', async ({ page, harnessUrl, browserErrors }, testInfo) => {
  await signIn(page, harnessUrl);
  await page.getByRole('checkbox', { name: 'Select C-TEST-A', exact: true }).check();
  await page.getByRole('button', { name: /^Review selected/ }).click();
  const review = page.getByRole('dialog');
  await review.getByRole('checkbox', { name: 'I personally approve this exact batch', exact: true }).check();
  await review.getByRole('button', { name: 'Approve exact batch', exact: true }).click();
  const exportBodies: { operation_key: string; batch_id: string; digest: string }[] = [];
  page.on('request', request => {
    if (request.url().endsWith('/api/harness/export')) exportBodies.push(request.postDataJSON());
  });
  let committedStatus = 0;
  await page.route('**/api/harness/export', async route => {
    // Commit the real isolated export, then simulate losing its HTTP response.
    committedStatus = (await route.fetch()).status();
    await route.abort('failed');
  });
  await review.getByRole('button', { name: 'Download approved XLSX', exact: true }).click();
  await expect(page.getByText('Check the recorded outcome before continuing.', { exact: true })).toBeAttached();
  expect(committedStatus).toBe(200);
  expect(exportBodies).toHaveLength(1);
  const original = exportBodies[0];
  await page.keyboard.press('Escape');
  await expect(page.getByText(original.operation_key, { exact: true })).toBeVisible();
  await page.unroute('**/api/harness/export');

  await page.getByLabel('Demo profile', { exact: true }).selectOption('auditor');
  await page.getByRole('button', { name: 'Switch profile', exact: true }).click();
  await expect(page.getByText('Read-only review', { exact: true })).toBeVisible();
  await expect(page.getByText(original.operation_key, { exact: true })).toHaveCount(0);
  await page.getByLabel('Demo profile', { exact: true }).selectOption('finance');
  await page.getByRole('button', { name: 'Switch profile', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'Operation key', exact: true })).toHaveValue(original.operation_key);
  await page.getByRole('button', { name: 'Check outcome', exact: true }).click();
  await expect(page.getByText('The operation completed. The workspace has the recorded result.', { exact: true })).toBeVisible();
  const downloadEvent = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download recorded export', exact: true }).click();
  await (await downloadEvent).saveAs(testInfo.outputPath('recovered-fictional-export.xlsx'));
  expect(exportBodies).toHaveLength(2);
  expect(exportBodies[1]).toEqual(original);
  expectCleanConsole(browserErrors, ['/api/harness/export']);
});
