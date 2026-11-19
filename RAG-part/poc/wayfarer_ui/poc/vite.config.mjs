import { defineConfig } from 'vite';
import { fileURLToPath } from 'node:url';
import { readFileSync } from 'node:fs';

// PDF.js imports these codec names dynamically when displaying scanned pages.
const pdfCodecs = {
  name: 'local-pdf-image-codecs',
  generateBundle() {
    const directory = new URL('../node_modules/pdfjs-dist/wasm/', import.meta.url);
    for (const [codec, license] of [['jbig2', 'JBIG2'], ['openjpeg', 'OPENJPEG']]) {
      const name = `${codec}_nowasm_fallback.js`;
      const notices = [`LICENSE_PDFJS_${license}`, `LICENSE_${license}`]
        .map(file => readFileSync(new URL(file, directory), 'utf8')).join('\n\n');
      this.emitFile({ type: 'asset', fileName: `assets/${name}`,
        source: `/*!\n${notices.replaceAll('*/', '* /')}\n*/\n${readFileSync(new URL(name, directory), 'utf8')}` });
    }
  },
};

export default defineConfig({ root: fileURLToPath(new URL('.', import.meta.url)), base: '/', envDir: false, plugins: [pdfCodecs], build: { outDir: fileURLToPath(new URL('../../output/poc-web', import.meta.url)), emptyOutDir: true, assetsInlineLimit: 0 } });
