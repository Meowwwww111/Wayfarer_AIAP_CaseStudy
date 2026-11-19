import { defineConfig } from 'vite';
import { fileURLToPath } from 'node:url';

export default defineConfig({
  root: fileURLToPath(new URL('.', import.meta.url)),
  base: './',
  envDir: false,
  build: {
    outDir: fileURLToPath(new URL('../../../output/fo-designs-preview/dossier', import.meta.url)),
    emptyOutDir: true,
  },
});
