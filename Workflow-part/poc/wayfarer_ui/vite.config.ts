import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

const portText = process.env.WAYFARER_UI_BACKEND_PORT ?? '8765';
if (!/^\d{1,5}$/.test(portText) || Number(portText) < 1 || Number(portText) > 65535) {
  throw new Error('WAYFARER_UI_BACKEND_PORT must be a valid local port.');
}
const backend = `http://127.0.0.1:${Number(portText)}`;

export default defineConfig({
  envDir: false,
  plugins: [
    react(),
    {
      name: 'wayfarer-local-harness',
      transformIndexHtml: {
        order: 'pre',
        async handler(html, context) {
          if (!context.server) return html;
          try {
            const response = await fetch(backend, { signal: AbortSignal.timeout(3000) });
            if (!response.ok) throw new Error('Backend unavailable.');
            const page = await response.text();
            const token = page.match(/name="csrf-token" content="([A-Za-z0-9_-]+)"/)?.[1];
            if (!token) throw new Error('Bootstrap unavailable.');
            return html.replace('__CSRF_TOKEN__', token);
          } catch {
            throw new Error('Start the local Finance harness before opening the React development server.');
          }
        },
      },
    },
  ],
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
    target: 'es2022',
    assetsInlineLimit: 0,
  },
  server: {
    host: '127.0.0.1',
    watch: {
      // This workspace shares a host watcher budget. Poll the small UI source
      // tree so development/HMR works without changing system limits.
      usePolling: true,
      interval: 250,
      ignored: ['**/tests/**', '**/dist/**'],
    },
    fs: {
      strict: true,
      allow: [fileURLToPath(new URL('.', import.meta.url))],
      deny: ['**/.env', '**/.env.*', '**/*.pem', '**/*.key', '**/.git/**'],
    },
    proxy: {
      '/api/harness': {
        target: backend,
        changeOrigin: true,
        configure(proxy) {
          proxy.on('proxyReq', (outgoing, request) => {
            // Translate only the dev server's own browser origin. Foreign
            // origins keep their value and are rejected by the harness.
            if (request.headers.origin === `http://${request.headers.host}`) {
              outgoing.setHeader('Origin', backend);
            }
          });
        },
      },
    },
  },
});
