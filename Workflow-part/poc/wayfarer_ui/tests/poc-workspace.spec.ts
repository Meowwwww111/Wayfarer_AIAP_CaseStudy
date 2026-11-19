import { test as base, expect, type Page } from '@playwright/test';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import AxeBuilder from '@axe-core/playwright';

type Fixture = { url: string; bootstrap_path: string; state: string };
const accounts = { finance: { username: 'finance', display_name: 'Demo Finance', password: 'fictional-fo-password' }, engineer: { username: 'engineer', display_name: 'Demo Engineer', password: 'fictional-ai-password' } };
const test = base.extend<{ fixture: Fixture; browserErrors: string[]; demoLogin: boolean }>({
  demoLogin: [false, { option: true }],
  fixture: async ({ demoLogin }, use) => {
    const server = spawn('python', [fileURLToPath(new URL('./poc_fixture_server.py', import.meta.url)), ...(demoLogin ? ['--demo-login'] : [])], { stdio: ['ignore', 'pipe', 'pipe'] });
    let errors = ''; server.stderr.on('data', data => { errors += String(data); });
    try {
      const fixture = await new Promise<Fixture>((resolve, reject) => {
        let output = ''; const timeout = setTimeout(() => reject(new Error('Fixture startup timed out')), 15_000);
        server.once('exit', code => { clearTimeout(timeout); reject(new Error(`Fixture exited ${code}: ${errors}`)); });
        server.stdout.on('data', data => { output += String(data); if (output.includes('\n')) { clearTimeout(timeout); resolve(JSON.parse(output.split('\n')[0])); } });
      });
      await use(fixture);
    } finally { if (server.exitCode === null && server.signalCode === null) { const closed = once(server, 'exit'); server.kill(); await closed; } }
  },
  browserErrors: [async ({ page }, use) => { const errors: string[] = []; page.on('pageerror', error => errors.push(error.message)); await use(errors); expect(errors).toEqual([]); }, { auto: true }],
});
async function setup(page: Page, fixture: Fixture) {
  const session = await (await page.request.get(fixture.url + 'api/poc/session')).json();
  const response = await page.request.post(fixture.url + 'api/poc/setup', { headers: { Origin: new URL(fixture.url).origin, 'X-CSRF-Token': session.csrf_token }, data: { setup_token: (await readFile(fixture.bootstrap_path, 'utf8')).trim(), ...accounts } });
  expect(response.ok()).toBeTruthy();
}
async function login(page: Page, fixture: Fixture, role: 'finance' | 'engineer' = 'finance') {
  await page.goto(fixture.url); await page.getByLabel('Username', { exact: true }).fill(accounts[role].username); await page.getByLabel('Password', { exact: true }).fill(accounts[role].password); await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Sign out', exact: true })).toBeVisible();
  if (role === 'engineer') await page.getByRole('button', { name: 'Advanced tools', exact: true }).click();
}
async function openClaim(page: Page, id: string) {
  await page.getByLabel('Search claims').fill(id); await page.getByRole('button', { name: `Review ${id}`, exact: true }).click(); await expect(page.locator('.review-heading h1')).toHaveText(id); await expect(page.getByRole('tab', { name: /claim/ }).first()).toBeVisible();
}
async function jsonGet(page: Page, fixture: Fixture, route: string) { const response = await page.request.get(fixture.url + 'api/poc/' + route); expect(response.ok()).toBeTruthy(); return response.json(); }
async function noPageScroll(page: Page) { expect(await page.evaluate(() => ({ x: document.documentElement.scrollWidth > innerWidth, y: document.documentElement.scrollHeight > innerHeight, body: document.body.scrollHeight > innerHeight }))).toEqual({ x: false, y: false, body: false }); }

test.describe('quick demonstration sign-in', () => {
  test.use({ demoLogin: true });

  test('FO and Engineer buttons open their own workspaces without entered credentials', async ({ page, fixture }) => {
    await setup(page, fixture); await page.goto(fixture.url);
    await expect(page.getByLabel('Username', { exact: true })).toBeEmpty();
    await expect(page.getByLabel('Password', { exact: true })).toBeEmpty();
    await page.getByRole('button', { name: 'FO Finance officer' }).click();
    await expect(page.getByLabel('Search claims')).toBeVisible();
    expect((await jsonGet(page, fixture, 'session')).user.role).toBe('finance');
    await page.reload(); await expect(page.getByLabel('Search claims')).toBeVisible();
    await page.getByRole('button', { name: 'Sign out', exact: true }).click();
    await page.getByRole('button', { name: 'Engineer AI workspace' }).click();
    await expect(page.getByRole('heading', { name: 'AI maintenance', exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Advanced tools', exact: true }).click();
    await expect(page.locator('.engineering-tile')).toHaveCount(10);
    expect((await jsonGet(page, fixture, 'session')).user.role).toBe('engineer');
    expect((await page.request.get(fixture.url + 'api/poc/queue')).status()).toBe(403);
    await page.getByRole('button', { name: 'Sign out', exact: true }).click();
    await expect(page.getByRole('button', { name: 'FO Finance officer' })).toBeVisible();
    const axe = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(axe.violations).toEqual([]);
    await page.screenshot({ path: '../output/poc-checks/quick-demo-sign-in.png' });
  });

  test('failed quick sign-in stays on the form and password sign-in remains usable', async ({ page, fixture }) => {
    await setup(page, fixture); await page.goto(fixture.url);
    await page.route('**/api/poc/demo-login', route => route.fulfill({ status: 403, json: { error: 'DEMO_LOGIN_DISABLED' } }));
    await page.getByRole('button', { name: 'FO Finance officer' }).click();
    await expect(page.getByRole('alert')).toContainText('demo sign-in');
    await page.getByLabel('Username', { exact: true }).fill(accounts.finance.username);
    await page.getByLabel('Password', { exact: true }).fill(accounts.finance.password);
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    await expect(page.getByLabel('Search claims')).toBeVisible();
  });
});

test('ordinary password sign-in does not offer demonstration shortcuts', async ({ page, fixture }) => {
  await setup(page, fixture); await page.goto(fixture.url);
  await expect(page.getByLabel('Username', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: /^(FO Finance officer|Engineer AI workspace)$/ })).toHaveCount(0);
});

test('protected setup creates real accounts and the 400-claim queue is compact and accessible', async ({ page, fixture }) => {
  const token = (await readFile(fixture.bootstrap_path, 'utf8')).trim(); await page.goto(fixture.url + '#setup_token=' + token);
  await expect(page.getByRole('heading', { name: 'Set up your two accounts' })).toBeVisible(); expect(new URL(page.url()).hash).toBe('');
  for (const role of ['finance', 'engineer'] as const) for (const field of ['username', 'display_name', 'password'] as const) await page.getByLabel(`${role === 'finance' ? 'Finance' : 'Engineer'} ${field.replace('_', ' ')}`, { exact: true }).fill(accounts[role][field]);
  await page.getByRole('button', { name: 'Create accounts' }).click(); await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  await login(page, fixture); await expect(page.getByRole('button', { name: 'To review 400' })).toBeVisible();
  await noPageScroll(page); const axe = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze(); expect(axe.violations).toEqual([]);
  expect(await page.evaluate(() => ({ local: localStorage.length, session: sessionStorage.length }))).toEqual({ local: 0, session: 0 });
  await page.screenshot({ path: '../output/poc-checks/finance-queue.png' });
  await page.getByRole('button', { name: 'Switch to dark mode' }).click();
  const queue = await jsonGet(page, fixture, 'queue');
  const difference = queue.claims.find((item: { calculation?: { delta: string | null } }) => item.calculation?.delta && /[1-9]/.test(item.calculation.delta));
  await page.getByLabel('Search claims').fill(difference.claim_id);
  const row = page.locator('.queue-row');
  await expect(row).toHaveCount(1);
  await expect(row).toHaveAttribute('data-amount-difference', 'true');
  const displayedDelta = await row.locator('.queue-delta').innerText();
  expect(displayedDelta.replace(/Difference:|S\$|,|\s|\+/g, '')).toBe(difference.calculation.delta);
  await page.getByLabel('Search claims').fill('');
  const darkAxe = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  expect(darkAxe.violations).toEqual([]);
  await page.screenshot({ path: '../output/poc-checks/finance-queue-dark.png' });
  await page.locator('.claim-link').first().focus();
  await page.keyboard.press('Tab');
  await page.keyboard.press('Shift+Tab');
  expect(await page.locator('.claim-link').first().evaluate(node => getComputedStyle(node).outlineStyle)).toBe('solid');
  for (const width of [1024, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await noPageScroll(page);
    expect(await page.locator('.queue-row').first().locator('.cell-calculated').evaluate(node => node.scrollWidth <= node.clientWidth)).toBe(true);
  }
  await page.screenshot({ path: '../output/poc-checks/finance-queue-mobile.png' });

});

test('personal approval exports the checked workbook and held flag-and-return moves next', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture); await openClaim(page, 'C-DEMO-0001');
  await page.getByRole('button', { name: 'Approve S$480.00', exact: true }).click(); await expect(page.getByRole('heading', { name: 'Approve exact claim' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve & next' })).toBeDisabled(); await page.getByRole('checkbox').check(); await page.getByRole('button', { name: 'Approve & next' }).click(); await expect(page.getByRole('dialog')).not.toBeVisible();
  const queue = await jsonGet(page, fixture, 'queue'); expect(queue.claims.find((c: any) => c.claim_id === 'C-DEMO-0001').handoff).toBe('Exported');
  await page.getByRole('button', { name: 'Claims', exact: true }).first().click(); await page.getByRole('button', { name: /Reviewed 1/ }).click(); await openClaim(page, 'C-DEMO-0001');
  const downloadEvent = page.waitForEvent('download'); await page.getByRole('button', { name: 'Checked XLSX' }).click(); expect((await downloadEvent).suggestedFilename()).toBe('wayfarer-approved.xlsx');
  await page.getByRole('button', { name: 'Claims', exact: true }).first().click(); await page.getByRole('button', { name: /To review 399/ }).click(); await page.getByLabel('Search claims').fill(''); await openClaim(page, 'C-DEMO-0003');
  await page.getByRole('button', { name: 'Flag to Check', exact: true }).click(); await page.getByLabel('Flag type').selectOption('incorrect_warning'); await page.getByLabel('Flag details').fill('Check the missing rooming evidence classification.'); await page.getByRole('checkbox').check(); await page.getByLabel('Flag and return reason').selectOption('EVIDENCE_REQUIRED'); await page.getByRole('button', { name: 'Flag & return', exact: true }).click(); await expect(page.getByRole('dialog')).not.toBeVisible();
  const after = await jsonGet(page, fixture, 'queue'); expect(after.claims.find((c: any) => c.claim_id === 'C-DEMO-0003').state).toBe('Returned'); expect((await jsonGet(page, fixture, 'flags')).length).toBe(1); await noPageScroll(page);
  await page.getByRole('button', { name: 'Claims', exact: true }).first().click(); await page.getByRole('button', { name: 'Reviewed 2', exact: true }).click(); await page.getByLabel('Search claims').fill('');
  await expect(page.getByLabel('Select C-DEMO-0003 for export', { exact: true })).toBeDisabled();
  await expect(page.getByLabel('Select all matching (1)', { exact: true })).toBeVisible();
});

test('sources restore scroll and zoom, compare independently, and respect keyboard and themes', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture); await openClaim(page, 'C-DEMO-0001');
  const source = page.locator('.source-primary .source-scroll'); await expect(page.locator('.source-primary .source-page')).toHaveCount(4);
  await page.getByRole('button', { name: 'Zoom in claim', exact: true }).click(); await source.evaluate(node => { node.scrollTop = 420; }); await expect.poll(() => source.evaluate(node => node.scrollTop)).toBeGreaterThan(400);
  await page.getByRole('button', { name: 'Next document', exact: true }).click({ position: { x: 4, y: 50 } }); await expect(page.getByRole('tab', { selected: true })).toContainText('manifest'); await page.getByRole('button', { name: 'Previous document', exact: true }).click();
  await expect(page.getByLabel('claim zoom', { exact: true })).toHaveText('110%'); await expect.poll(() => source.evaluate(node => node.scrollTop)).toBeGreaterThan(400);
  await page.getByRole('button', { name: 'Compare two sources' }).click(); await expect(page.getByRole('region', { name: 'Extracted field comparison' })).toBeVisible(); await page.getByLabel('Comparison document').selectOption({ label: 'rooming · Available' }); await expect(page.locator('.source-pane')).toHaveCount(2);
  await noPageScroll(page); await page.getByRole('button', { name: 'Switch to dark mode' }).click(); await page.screenshot({ path: '../output/poc-checks/finance-dossier-dark.png' });
  const axe = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze(); expect(axe.violations).toEqual([]);
  await page.getByRole('button', { name: 'Close source comparison' }).click(); await page.keyboard.press('a'); await expect(page.getByRole('heading', { name: 'Approve exact claim' })).toBeVisible(); await expect(page.getByRole('button', { name: 'Approve & next' })).toBeDisabled(); await page.getByRole('button', { name: 'Keep reviewing' }).click();
  await page.getByRole('button', { name: 'Switch to light mode' }).click(); await page.screenshot({ path: '../output/poc-checks/finance-dossier-light.png' });
  await page.getByRole('button', { name: 'Workspace preferences' }).click(); await page.getByLabel('Queue density').selectOption('compact'); await page.getByLabel('Text size').selectOption('large'); await page.getByRole('button', { name: 'Done', exact: true }).click(); await page.waitForTimeout(1100); await page.reload(); await expect(page.getByRole('button', { name: /Resume C-DEMO-0001/ })).toBeVisible(); await page.getByRole('button', { name: /Resume C-DEMO-0001/ }).click();
  await expect(page.getByLabel('claim zoom', { exact: true })).toHaveText('110%'); await noPageScroll(page);
});

test('original documents render inside both comparison panes with independent reading controls', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture); await openClaim(page, 'C-DEMO-0002');
  const primary = page.locator('.source-primary');
  await expect(primary.locator('.source-original-page')).toHaveCount(2);
  await primary.locator('.source-original-page').last().scrollIntoViewIfNeeded();
  await expect(primary.locator('.source-original-page[data-rendered="true"]')).toHaveCount(2);
  await expect(primary.locator('.source-sheet')).toHaveCount(0);
  await expect(primary.getByRole('img', { name: /claim.pdf, page 2/ })).toBeVisible();
  await page.getByRole('button', { name: 'Compare two sources' }).click();
  await page.getByLabel('Comparison document').selectOption({ label: 'rooming · Available' });
  const secondary = page.locator('.source-secondary');
  await expect(secondary.locator('.source-original-page[data-rendered="true"]')).toHaveCount(1);
  await primary.getByRole('button', { name: 'Zoom in claim', exact: true }).click();
  await expect(primary.getByLabel('claim zoom', { exact: true })).toHaveText('110%');
  await expect(secondary.getByLabel('rooming zoom', { exact: true })).toHaveText('100%');
  const source = primary.locator('.source-scroll');
  await source.evaluate(node => { node.scrollTop = 300; });
  await page.getByRole('tab', { name: /manifest/ }).click();
  await page.getByRole('tab', { name: /claim/ }).first().click();
  await expect(primary.locator('.source-original-page[data-rendered="true"]')).toHaveCount(2);
  await expect.poll(() => source.evaluate(node => node.scrollTop)).toBeGreaterThan(250);
  await primary.getByRole('button', { name: 'Show extracted text for claim' }).click();
  await expect(primary.locator('.source-sheet')).toBeVisible();
  await primary.getByRole('button', { name: 'Show original document for claim' }).click();
  await expect(primary.locator('.source-original-page[data-rendered="true"]')).toHaveCount(2);
  await noPageScroll(page);
  const axe = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  expect(axe.violations).toEqual([]);
  await page.screenshot({ path: '../output/poc-checks/original-document-comparison.png' });
});

test('an unavailable original is explained and extracted text remains reviewable in the pane', async ({ page, fixture }) => {
  await page.route('**/api/poc/document-file?**', route => route.fulfill({ status: 409, json: { error: 'DOCUMENT_UNAVAILABLE' } }));
  await setup(page, fixture); await login(page, fixture); await openClaim(page, 'C-DEMO-0002');
  const primary = page.locator('.source-primary');
  await expect(primary.getByRole('alert')).toContainText('Original document unavailable');
  await primary.getByRole('button', { name: 'Show extracted text for claim' }).click();
  await expect(primary.locator('.source-sheet')).toContainText('Fictional claim C-DEMO-0002');
  await page.getByRole('tab', { name: /manifest/ }).click();
  await expect(primary).toContainText('Original file unavailable');
  await expect(primary.locator('.source-sheet')).toBeVisible();
});

test('a scanned original displays its image content rather than a blank PDF page', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture); await openClaim(page, 'C-DEMO-0002');
  await page.getByRole('tab', { name: /boarding/ }).click();
  const source = page.locator('.source-primary .source-original-page[data-rendered="true"]');
  await expect(source).toHaveCount(1);
  const pixels = await source.locator('canvas').evaluate(canvas => {
    const context = canvas.getContext('2d')!;
    return [[.3, .3], [.5, .3], [.5, .5]].map(([x, y]) =>
      Array.from(context.getImageData(Math.floor(canvas.width * x), Math.floor(canvas.height * y), 1, 1).data));
  });
  expect(pixels).toEqual([[0, 0, 0, 255], [255, 255, 255, 255], [0, 0, 0, 255]]);
});

test('engineer grid opens all ten real panels and persists an executed comparison', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture, 'engineer'); await expect(page.locator('.engineering-tile')).toHaveCount(10); const positions = await page.locator('.engineering-tile').evaluateAll(nodes => nodes.map(node => ({ x: node.getBoundingClientRect().x, y: node.getBoundingClientRect().y }))); expect([...new Set(positions.map(p => p.y))].map(y => positions.filter(p => p.y === y).length)).toEqual([3, 4, 3]);
  await expect(page.locator('.engineering-header')).toHaveCount(0);
  const cards = page.locator('.engineering-tile');
  const bounds = await cards.evaluateAll(nodes => nodes.map(node => {
    const { x, y, width, height } = node.getBoundingClientRect();
    return { x, y, width, height };
  }));
  for (const card of bounds) {
    expect(card.width).toBeCloseTo(bounds[0].width, 1);
    expect(card.height).toBe(bounds[0].height);
  }
  for (const [first, last] of [[0, 2], [3, 6], [7, 9]]) {
    expect(bounds[first].x + bounds[last].x + bounds[last].width).toBeCloseTo(1440, 0);
  }
  const area = await page.locator('.engineering-overview').boundingBox();
  expect(bounds[0].y - area!.y).toBeCloseTo(area!.y + area!.height - bounds[9].y - bounds[9].height, 0);
  await cards.first().focus();
  await page.keyboard.press('Tab');
  await page.keyboard.press('Shift+Tab');
  await expect(cards.first()).toBeFocused();
  expect(await cards.first().evaluate(node => getComputedStyle(node).outlineStyle)).toBe('solid');
  for (const width of [1024, 768, 600, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.locator('.engineering-overview').evaluate(node => node.scrollWidth <= node.clientWidth)).toBe(true);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.screenshot({ path: '../output/poc-checks/engineer-home.png' });
  for (const label of ['Flags', 'Cost', 'Evaluations', 'Runs', 'Data quality', 'Datasets', 'Models', 'Policies', 'Privacy', 'Activity']) { await page.locator('.engineering-tile').filter({ has: page.locator('strong', { hasText: new RegExp(`^${label}$`) }) }).click(); await expect(page.locator('main h1')).toHaveText(label); await expect(page.locator('.poc-error')).toHaveCount(0); await page.getByRole('button', { name: 'Overview', exact: true }).first().click(); }
  await page.locator('.engineering-tile').filter({ hasText: 'Evaluations' }).click(); await page.getByRole('button', { name: 'Run controlled job' }).click(); await page.getByLabel('Job kind').selectOption('comparison'); await page.getByRole('button', { name: 'Execute local job' }).click(); await expect(page.getByRole('heading', { name: 'Measured job result' })).toBeVisible(); await expect(page.getByText('Passing result', { exact: true })).toBeVisible();
  const jobs = await jsonGet(page, fixture, 'jobs'); expect(jobs).toHaveLength(1); expect(jobs[0].result.baseline.metrics.correct_amounts).toBe(6); expect(jobs[0].result.candidate.metrics.correct_amounts).toBe(8); expect(jobs[0].result.usage.billing_usd).toBeNull();
  const unauthorized = await page.request.get(fixture.url + 'api/poc/queue'); expect(unauthorized.status()).toBe(403); await page.getByRole('button', { name: 'Close job result' }).click(); await expect.poll(async () => (await jsonGet(page, fixture, 'preferences')).value.panel_context.panel).toBe('runs'); await page.reload(); await expect(page.locator('main h1')).toHaveText('Runs');
});

test('Finance feedback reaches engineer investigation and actual source-bound verification', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture); await openClaim(page, 'C-DEMO-0011'); await page.locator('.detail-row').filter({ hasText: 'Hotel guests' }).getByRole('button').click(); await expect(page.getByRole('tab', { selected: true })).toContainText('rooming');
  await page.getByRole('button', { name: 'Flag to Check', exact: true }).click(); await page.getByLabel('Flag type').selectOption('incorrect_warning'); await page.getByLabel('Flag details').fill('The rooming source has 35 guests but extraction missed the count.'); await page.getByRole('button', { name: 'Submit flag', exact: true }).click(); await expect(page.getByRole('dialog')).not.toBeVisible(); await page.getByRole('button', { name: 'Sign out' }).click(); await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible();
  await login(page, fixture, 'engineer'); await page.locator('.engineering-tile').filter({ has: page.locator('strong', { hasText: /^Flags$/ }) }).click(); await expect(page.locator('.fp-detail .fp-status')).toHaveText('New'); await page.getByRole('button', { name: 'Start investigating' }).click(); await expect(page.locator('.fp-detail .fp-status')).toHaveText('Investigating');
  await page.getByLabel('Resolution note').fill('Reproduced the controlled omission against the rooming source.'); await page.getByLabel('Root cause', { exact: true }).selectOption('extraction'); await page.getByRole('button', { name: 'Confirm finding' }).click(); await expect(page.locator('.fp-detail .fp-status')).toHaveText('Confirmed');
  await page.getByLabel('Fix candidate configuration').selectOption('offline-candidate-v1'); await page.getByRole('button', { name: 'Start fixing' }).click(); await expect(page.locator('.fp-detail .fp-status')).toHaveText('Fixing'); await page.getByRole('button', { name: 'Queue evaluation candidate' }).click();
  await page.getByRole('button', { name: 'Run pinned reproduction / verification' }).click(); await expect(page.getByRole('heading', { name: 'Measured job result' })).toBeVisible(); await expect(page.getByText('Passing result', { exact: true })).toBeVisible(); await page.getByRole('button', { name: 'Close job result' }).click();
  const jobs = await jsonGet(page, fixture, 'jobs'); await page.getByLabel('Passing verification job').selectOption(jobs[0].job_id); await page.getByRole('button', { name: 'Verify with evidence' }).click(); await expect.poll(async () => (await jsonGet(page, fixture, 'flags?state=all'))[0]?.state).toBe('Verified');
  const candidates = await jsonGet(page, fixture, 'engineering-panel?panel=datasets'); expect(candidates.feedback_candidates).toHaveLength(1); expect(candidates.feedback_candidates[0].label).toBeNull();
});

test('engineer reprocess stages a candidate and Finance adopts it as a fresh review revision', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture, 'engineer'); const context = (await jsonGet(page, fixture, 'engineering')).context; const run = context.runs[0].run_id;
  await page.locator('.engineering-tile').filter({ has: page.locator('strong', { hasText: /^Runs$/ }) }).click(); await page.getByRole('button', { name: 'Run controlled job' }).click(); await page.getByLabel('Job kind').selectOption('reprocess'); await page.getByLabel('Run reference').fill(run); await page.getByLabel('Affected claim IDs').fill('C-DEMO-0011'); await page.getByRole('button', { name: 'Execute local job' }).click(); await expect(page.getByRole('heading', { name: 'Measured job result' })).toBeVisible();
  await page.getByRole('button', { name: 'Close job result' }).click(); await page.getByRole('button', { name: 'Sign out' }).click(); await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible(); await login(page, fixture); await openClaim(page, 'C-DEMO-0011'); await page.getByRole('button', { name: 'Calculation, changes & timeline' }).click(); await page.getByRole('button', { name: 'Adopt as a new revision' }).click(); await expect(page.getByRole('dialog')).not.toBeVisible(); await expect(page.locator('.claim-heading')).toContainText('revision 2');
  const queue = await jsonGet(page, fixture, 'queue'); const claim = queue.claims.find((c: any) => c.claim_id === 'C-DEMO-0011'); expect(claim.input.rooming_guests).toBe(35); expect(claim.state).toBe('ReviewReady'); expect(claim.active_batch).toBeNull();
});

test('a lost approval response checks the original receipt without repeating consent or export', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture); await openClaim(page, 'C-DEMO-0001');
  let calls = 0;
  await page.route('**/api/poc/review-decision', async route => { calls += 1; const committed = await route.fetch(); expect(committed.ok()).toBeTruthy(); await route.abort('connectionreset'); });
  await page.getByRole('button', { name: 'Approve S$480.00', exact: true }).click(); await page.getByRole('checkbox').check(); await page.getByRole('button', { name: 'Approve & next' }).click();
  await expect(page.getByRole('heading', { name: 'Check an operation' })).toBeVisible(); await page.getByRole('button', { name: 'Check outcome', exact: true }).click(); await expect(page.locator('.operation-outcome')).toContainText('Complete'); await page.getByRole('button', { name: 'Close operation recovery' }).click();
  await expect(page.getByRole('heading', { name: 'Approve exact claim' })).not.toBeVisible();
  const queue = await jsonGet(page, fixture, 'queue'); expect(queue.batches).toHaveLength(1); expect(queue.batches[0].state).toBe('Exported'); expect(calls).toBe(1);
  await expect.poll(async () => (await jsonGet(page, fixture, 'preferences')).value.queue.operations.find((item: any) => item.route === 'review-decision').state).toBe('Complete');
});

test('engineer registers explicit frozen labels and cannot overlap validation and holdout sources', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture, 'engineer');
  const context = (await jsonGet(page, fixture, 'engineering')).context;
  const cases = [{ case_id: 'manual-fictional-1', run_id: context.runs[0].run_id, claim_id: 'C-DEMO-0001', expected_amount: '480.00', expected_issue: false }];
  await page.locator('.engineering-tile').filter({ has: page.locator('strong', { hasText: /^Datasets$/ }) }).click();
  await page.getByRole('button', { name: 'Register labeled dataset' }).click(); await page.getByLabel('Dataset name').fill('Explicit fictional validation'); await page.getByRole('combobox', { name: 'Purpose', exact: true }).selectOption('validation'); await page.getByLabel('Labeled case records').fill(JSON.stringify(cases)); await page.getByRole('button', { name: 'Freeze dataset' }).click(); await expect(page.getByRole('dialog')).not.toBeVisible();
  let panel = await jsonGet(page, fixture, 'engineering-panel?panel=datasets'); expect(panel.records.find((record: any) => record.label === 'Explicit fictional validation')).toMatchObject({ purpose: 'validation', case_count: 1 });
  await page.getByRole('button', { name: 'Register labeled dataset' }).click(); await page.getByLabel('Dataset name').fill('Overlapping holdout'); await page.getByRole('combobox', { name: 'Purpose', exact: true }).selectOption('holdout'); await page.getByLabel('Labeled case records').fill(JSON.stringify(cases)); await page.getByRole('button', { name: 'Freeze dataset' }).click(); await expect(page.locator('[role="dialog"] .poc-error')).toContainText(/independent sources/i);
  panel = await jsonGet(page, fixture, 'engineering-panel?panel=datasets'); expect(panel.records).toHaveLength(2);
});

test('a long review session bounds saved source positions and keeps Finance actions available', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture); await expect(page.getByRole('button', { name: 'To review 400' })).toBeVisible();
  await expect.poll(async () => !!(await jsonGet(page, fixture, 'preferences')).value.queue).toBeTruthy();
  const preferences = await jsonGet(page, fixture, 'preferences');
  const documents: Record<string, unknown> = {};
  for (let i = 0; i < 17; i += 1) documents[`past-run:C-PAST-${i}:1`] = { selectedId: 'doc-' + 'a'.repeat(24), documents: Object.fromEntries(Array.from({ length: 6 }, (_, d) => [`doc-${String(d).padStart(24, '0')}:${'b'.repeat(64)}`, { zoom: 1.1, scrollTop: 900, fit: false }])) };
  const seeded = { ...preferences.value, documents };
  while (Buffer.byteLength(JSON.stringify(seeded)) > 14_000) delete documents[Object.keys(documents)[0]];
  expect(Buffer.byteLength(JSON.stringify(documents))).toBeGreaterThan(10_000);
  const session = await jsonGet(page, fixture, 'session'); const saved = await page.request.post(fixture.url + 'api/poc/preferences', { headers: { Origin: new URL(fixture.url).origin, 'X-CSRF-Token': session.csrf_token }, data: { expected_version: preferences.version, value: seeded, operation_key: crypto.randomUUID() } }); expect(saved.ok()).toBeTruthy();
  await page.reload(); await openClaim(page, 'C-DEMO-0001'); await page.getByRole('button', { name: 'Zoom in claim', exact: true }).click();
  await expect.poll(async () => Buffer.byteLength(JSON.stringify((await jsonGet(page, fixture, 'preferences')).value.documents))).toBeLessThanOrEqual(10_000);
  await page.getByRole('button', { name: 'Approve S$480.00', exact: true }).click(); await expect(page.getByRole('heading', { name: 'Approve exact claim' })).toBeVisible(); await expect(page.getByRole('button', { name: 'Approve & next' })).toBeDisabled();
});

test('live intake shows source health and requests a background scan without an approval operation', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture, 'engineer');
  let scans = 0;
  await page.route('**/api/poc/intake', route => route.fulfill({ json: { enabled: true, session: 'live-demo', worker: { running: false, last_poll_at: '2026-11-19T01:00:00+00:00', next_poll_at: '2026-11-19T01:00:30+00:00', last_error: null }, sources: [{ source: 'drive', configured: true, state: 'ready' }, { source: 'gmail', configured: false, state: 'not_configured' }], counts: { received: 3, processing: 0, review: 1, held: 1, waiting: 1, failed: 0 }, submissions: [{ source: 'drive', claim_id: 'C-0902', state: 'review', received_at: '2026-11-19T01:00:00+00:00' }, { source: 'drive', claim_id: 'C-0903', state: 'held', error: 'UNREADABLE_MANIFEST', received_at: '2026-11-19T00:59:00+00:00' }] } }));
  await page.route('**/api/poc/intake/poll', async route => { expect(route.request().method()).toBe('POST'); expect(route.request().headers()['x-csrf-token']).toBeTruthy(); expect(route.request().postDataJSON()).toEqual({}); scans += 1; await route.fulfill({ json: { requested: true } }); });
  await page.locator('.engineering-tile').filter({ has: page.locator('strong', { hasText: /^Runs$/ }) }).click();
  const intake = page.getByRole('region', { name: 'Live claim intake' });
  await expect(intake).toBeVisible(); await expect(intake).toContainText('Google Drive'); await expect(intake).toContainText('Not configured'); await expect(intake).toContainText('C-0902'); await expect(intake).toContainText('For Finance review'); await expect(intake).toContainText('Unreadable manifest');
  await intake.getByRole('button', { name: 'Scan now', exact: true }).click(); await expect(intake.getByRole('status')).toContainText('Scan requested'); expect(scans).toBe(1);
  expect((await jsonGet(page, fixture, 'preferences')).value.queue?.operations || []).toHaveLength(0);
  const axe = await new AxeBuilder({ page }).include('.live-intake').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze(); expect(axe.violations).toEqual([]);
  await page.setViewportSize({ width: 375, height: 812 }); const bounds = await intake.boundingBox(); expect(bounds!.x).toBeGreaterThanOrEqual(0); expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(375);
});

test('an aggregate incoming queue uses each claim run for review and automatic next navigation', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture);
  const original = await jsonGet(page, fixture, 'queue'); const actualRun = original.run_id; const secondRun = 'fictional-second-arrival'; const seen: string[] = [];
  await page.route('**/api/poc/queue', async route => { const response = await route.fetch(); const value = await response.json(); await route.fulfill({ response, json: { ...value, run_id: 'live-demo', claims: value.claims.filter((item: any) => ['C-DEMO-0001', 'C-DEMO-0002'].includes(item.claim_id)).map((item: any) => ({ ...item, run_id: item.claim_id === 'C-DEMO-0002' ? secondRun : actualRun })) } }); });
  await page.route('**/api/poc/claim?**', async route => { const url = new URL(route.request().url()); const claimedRun = url.searchParams.get('run_id'); seen.push(String(claimedRun)); if (claimedRun !== secondRun) return route.continue(); url.searchParams.set('run_id', actualRun); const response = await route.fetch({ url: url.toString() }); const value = await response.json(); await route.fulfill({ response, json: { ...value, run_id: secondRun } }); });
  await page.route('**/api/poc/documents?**', async route => { const url = new URL(route.request().url()); if (url.searchParams.get('run_id') !== secondRun) return route.continue(); url.searchParams.set('run_id', actualRun); const response = await route.fetch({ url: url.toString() }); await route.fulfill({ response }); });
  const returns: string[] = [];
  await page.route('**/api/poc/return', async route => { const body = route.request().postDataJSON(); returns.push(body.run_id); if (body.run_id !== secondRun) return route.continue(); const response = await route.fetch({ postData: { ...body, run_id: actualRun } }); await route.fulfill({ response }); });
  await page.reload(); await expect(page.getByRole('button', { name: 'To review 2', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Review C-DEMO-0001', exact: true }).click(); await expect(page.locator('.review-heading h1')).toHaveText('C-DEMO-0001');
  await page.getByRole('button', { name: 'Return claim', exact: true }).click(); await page.getByLabel('Reason for return').selectOption('EVIDENCE_REQUIRED'); await page.getByRole('button', { name: 'Return & next', exact: true }).click();
  await expect(page.locator('.review-heading h1')).toHaveText('C-DEMO-0002'); await expect(page.getByRole('button', { name: 'Return claim', exact: true })).toBeVisible(); expect(seen).toContain(actualRun); expect(seen).toContain(secondRun); expect(seen).not.toContain('live-demo');
  await page.getByRole('button', { name: 'Return claim', exact: true }).click(); await page.getByLabel('Reason for return').selectOption('EVIDENCE_REQUIRED'); await page.getByRole('button', { name: 'Return & next', exact: true }).click(); await expect(page.getByRole('heading', { name: 'Claims', exact: true })).toBeVisible(); expect(returns).toEqual([actualRun, secondRun]); await page.unrouteAll({ behavior: 'wait' });
});

test('incoming claims refresh automatically while the current Finance flag draft stays open', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture);
  let arrived = false; let queueReads = 0;
  await page.route('**/api/poc/queue', async route => { queueReads += 1; const response = await route.fetch(); const value = await response.json(); await route.fulfill({ response, json: { ...value, run_id: 'live-demo', claims: value.claims.filter((item: any) => item.claim_id === 'C-DEMO-0001' || arrived && item.claim_id === 'C-DEMO-0002') } }); });
  await page.reload(); await expect(page.getByRole('button', { name: 'To review 1', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Review C-DEMO-0001', exact: true }).click(); await expect(page.getByRole('button', { name: 'Flag to Check', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Flag to Check', exact: true }).click(); await page.getByLabel('Flag type').selectOption('wrong_fact'); await page.getByLabel('Flag details').fill('Keep this note while another submission arrives.');
  const readsBefore = queueReads; arrived = true;
  await expect.poll(() => queueReads, { timeout: 14_000 }).toBeGreaterThan(readsBefore);
  await expect(page.getByRole('heading', { name: 'Flag to Check', exact: true })).toBeVisible(); await expect(page.getByLabel('Flag details')).toHaveValue('Keep this note while another submission arrives.'); await expect(page.locator('.review-heading h1')).toHaveText('C-DEMO-0001');
  await page.getByRole('button', { name: 'Close dialog', exact: true }).click(); await page.getByRole('button', { name: 'Back to claims', exact: true }).click(); await expect(page.getByRole('button', { name: 'To review 2', exact: true })).toBeVisible();
});

test('Cost separates observed intake tokens from offline jobs and keeps unknown billing unavailable', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture, 'engineer');
  let phase: 'observed' | 'enabled' | 'disabled' = 'observed';
  await page.route('**/api/poc/engineering-panel?**', async route => { if (new URL(route.request().url()).searchParams.get('panel') !== 'cost') return route.continue(); const response = await route.fetch(); const value = await response.json(); await route.fulfill({ response, json: { ...value, context: { ...value.context, live_intake_enabled: phase === 'enabled' }, metrics: { ...value.metrics, intake_provider_usage: { external_calls: phase === 'observed' ? 4 : 0, model_input_tokens: phase === 'observed' ? 2345 : 0, model_output_tokens: phase === 'observed' ? 456 : 0, billing_usd: null, scope: 'Retained provider responses only; interrupted outcomes may be unknown.' } } } }); });
  await page.locator('.engineering-tile').filter({ has: page.locator('strong', { hasText: /^Cost$/ }) }).click();
  const intake = page.getByRole('region', { name: 'Intake provider usage' });
  await expect(intake).toBeVisible(); await expect(intake.locator('dd')).toHaveText(['4', '2345', '456', 'Unavailable']); await expect(intake).toContainText('interrupted outcomes may be unknown'); await expect(page.getByRole('heading', { name: 'Controlled jobs', exact: true })).toBeVisible();
  const axe = await new AxeBuilder({ page }).include('.intake-provider-usage').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze(); expect(axe.violations).toEqual([]);
  phase = 'enabled'; await page.getByRole('button', { name: 'Refresh', exact: true }).click(); await expect(intake.locator('dd')).toHaveText(['0', '0', '0', 'Unavailable']);
  phase = 'disabled'; await page.getByRole('button', { name: 'Refresh', exact: true }).click(); await expect(intake).not.toBeVisible(); await page.unrouteAll({ behavior: 'wait' });
});

test('archiving a preloaded claim exits its open approval and preserves training claims and saved notes', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture);
  const archivedIds = new Set([2, 3, 4, 10, 13, 14, 15, 23, 25, 26].map(number => `C-DEMO-${String(number).padStart(4, '0')}`));
  let archived = false; let decisions = 0;
  await page.route('**/api/poc/queue', async route => { const response = await route.fetch(); const value = await response.json(); await route.fulfill({ response, json: { ...value, claims: value.claims.filter((item: any) => Number(item.claim_id.split('-').at(-1)) <= 30 && (!archived || !archivedIds.has(item.claim_id))) } }); });
  await page.route('**/api/poc/review-decision', route => { decisions += 1; return route.continue(); });
  await page.reload(); await expect(page.getByRole('button', { name: 'To review 30', exact: true })).toBeVisible(); await openClaim(page, 'C-DEMO-0002');
  const original = await jsonGet(page, fixture, 'queue'); const run = original.run_id;
  await page.getByRole('button', { name: 'Calculation, changes & timeline', exact: true }).click(); await page.getByLabel('Private review note').fill('Retain this private review note after the preload is archived.');
  const draftRoute = `draft?kind=review_note&scope=${encodeURIComponent(run + ':C-DEMO-0002')}`;
  await expect.poll(async () => (await jsonGet(page, fixture, draftRoute)).value.note).toBe('Retain this private review note after the preload is archived.');
  await page.getByRole('button', { name: 'Close dialog', exact: true }).click(); await page.locator('.decision-footer .button.primary').click(); await expect(page.getByRole('heading', { name: 'Approve exact claim', exact: true })).toBeVisible(); await page.getByRole('checkbox').check();
  archived = true; await expect(page.getByRole('heading', { name: 'Claims', exact: true })).toBeVisible({ timeout: 14_000 }); await expect(page.getByRole('dialog')).not.toBeVisible(); await expect(page.getByRole('button', { name: 'To review 20', exact: true })).toBeVisible(); await expect(page.getByRole('button', { name: /Resume C-DEMO-0002/ })).not.toBeVisible(); expect(decisions).toBe(0);
  expect((await jsonGet(page, fixture, draftRoute)).value.note).toBe('Retain this private review note after the preload is archived.');
  await page.getByLabel('Search claims').fill('C-DEMO-0002'); await expect(page.getByRole('button', { name: 'Review C-DEMO-0002', exact: true })).not.toBeVisible();
  await openClaim(page, 'C-DEMO-0001'); await page.locator('.decision-footer .button.primary').click(); await expect(page.getByRole('button', { name: 'Approve & next', exact: true })).toBeDisabled(); await expect(page.getByRole('checkbox')).not.toBeChecked(); expect(decisions).toBe(0); await page.unrouteAll({ behavior: 'wait' });
});

test('reviewed claims export combines selection across pages and filters', async ({ page, fixture }) => {
  await setup(page, fixture); await login(page, fixture);
  const session = await jsonGet(page, fixture, 'session');
  const queue = await jsonGet(page, fixture, 'queue');
  const ready = queue.claims.filter((claim: any) => claim.assessment !== 'hold').slice(0, 24);
  const headers = { Origin: new URL(fixture.url).origin, 'X-CSRF-Token': session.csrf_token };
  for (const claim of ready) {
    const prepared = await page.request.post(fixture.url + 'api/poc/review-prepare', { headers, data: {
      run_id: claim.run_id, claim_id: claim.claim_id, expected_revision: claim.revision_token, operation_key: `bulk-prepare-${claim.claim_id}`,
    } });
    expect(prepared.ok()).toBeTruthy(); const { batch } = await prepared.json();
    const approved = await page.request.post(fixture.url + 'api/poc/review-decision', { headers, data: {
      batch_id: batch.batch_id, digest: batch.digest, decision: 'approve', consent: true, operation_key: `bulk-approve-${claim.claim_id}`,
    } });
    expect(approved.ok()).toBeTruthy();
  }
  await page.reload(); await page.getByRole('button', { name: 'Reviewed 24', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Export selected (0)', exact: true })).toBeDisabled();
  await page.getByLabel('Select all matching (24)', { exact: true }).check();
  await expect(page.getByRole('button', { name: 'Export selected (24)', exact: true })).toBeEnabled();
  await expect(page.getByLabel('Next page', { exact: true })).toBeEnabled();
  await page.getByLabel('Next page', { exact: true }).click();
  await expect(page.locator('.queue-row input[type=checkbox]').first()).toBeChecked();
  await page.getByLabel('Search claims').fill(ready[0].claim_id);
  await page.getByLabel(`Select ${ready[0].claim_id} for export`, { exact: true }).uncheck();
  await expect(page.getByRole('button', { name: 'Export selected (23)', exact: true })).toBeEnabled();
  await page.getByRole('button', { name: 'Clear selection', exact: true }).click();
  await page.getByLabel('Select all matching (1)', { exact: true }).check();
  await page.getByLabel('Search claims').fill('');
  await expect(page.getByLabel('Select all matching (24)', { exact: true })).toHaveJSProperty('indeterminate', true);
  await page.getByLabel('Select all matching (24)', { exact: true }).check();
  await page.route('**/api/poc/export-selection', route => route.fulfill({ status: 409, json: { error: 'STALE_SNAPSHOT' } }), { times: 1 });
  await page.getByRole('button', { name: 'Export selected (24)', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('out of date');
  const downloadEvent = page.waitForEvent('download');
  const requestEvent = page.waitForRequest(request => request.url().endsWith('/api/poc/export-selection'));
  await page.getByRole('button', { name: 'Export selected (24)', exact: true }).click();
  const download = await downloadEvent; expect(download.suggestedFilename()).toBe('wayfarer-approved-claims.xlsx');
  expect((await requestEvent).postDataJSON().claims).toHaveLength(24);
  expect((await readFile((await download.path())!)).subarray(0, 2).toString()).toBe('PK');
  await expect(page.getByRole('alert')).not.toBeVisible();
  await noPageScroll(page);
  await page.screenshot({ path: '../output/poc-checks/reviewed-claims-export.png' });
});
