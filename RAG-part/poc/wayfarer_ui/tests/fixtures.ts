import { test as base, expect } from '@playwright/test';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';

export const test = base.extend<{ harnessUrl: string; browserErrors: string[] }>({
  harnessUrl: async ({}, use) => {
    const server = spawn('python', [fileURLToPath(new URL('./fixture_server.py', import.meta.url))], {
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    let errors = '';
    server.stderr.on('data', data => { errors += String(data); });
    try {
      const url = await new Promise<string>((resolve, reject) => {
        let output = '';
        const timer = setTimeout(() => reject(new Error(`Fixture server startup timed out. ${errors}`)), 10_000);
        server.once('error', error => { clearTimeout(timer); reject(error); });
        server.once('exit', code => { clearTimeout(timer); reject(new Error(`Fixture server exited ${code}. ${errors}`)); });
        server.stdout.on('data', data => {
          output += String(data);
          if (!output.includes('\n')) return;
          try {
            const value = JSON.parse(output.split('\n')[0]) as { url: string };
            clearTimeout(timer);
            resolve(value.url);
          } catch (error) { clearTimeout(timer); reject(error); }
        });
      });
      await use(url);
    } finally {
      if (server.exitCode === null && server.signalCode === null) {
        const exited = once(server, 'exit');
        server.kill('SIGTERM');
        const timer = setTimeout(() => server.kill('SIGKILL'), 3_000);
        await exited;
        clearTimeout(timer);
      }
    }
  },
  browserErrors: [async ({ page }, use) => {
    const errors: string[] = [];
    page.on('pageerror', error => errors.push(`Page error: ${error.message}`));
    page.on('console', message => {
      if (message.type() === 'error') errors.push(`${message.location().url}: ${message.text()}`);
    });
    await use(errors);
  }, { auto: true }],
});

export { expect };
