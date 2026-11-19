import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: './tests', testMatch: ['poc-workspace.spec.ts', 'benchmark-panel.spec.ts', 'maintenance-workspace.spec.ts', 'document-navigation.spec.ts'], fullyParallel: false,
  workers: 1, timeout: 60_000, expect: { timeout: 8_000 }, retries: 0,
  reporter: [['list'], ['json', { outputFile: '../output/poc-checks/browser-results.json' }]],
  outputDir: '../output/poc-checks/browser-artifacts',
  use: { browserName: 'chromium', viewport: { width: 1440, height: 900 }, screenshot: 'only-on-failure', trace: 'off' },
});
