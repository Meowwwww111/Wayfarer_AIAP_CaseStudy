import { useEffect, useId, useRef, useState } from 'react';
import { getDocument, GlobalWorkerOptions, type PDFPageProxy, type RenderTask } from 'pdfjs-dist';
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import './original-document.css';

GlobalWorkerOptions.workerSrc = workerUrl;

interface OriginalDocumentProps {
  data: Uint8Array;
  name: string;
  zoom: number;
  fit: boolean;
  targetPage?: number;
  onReady?: () => void;
  onError: () => void;
}

/** Paint the admitted PDF itself; the enclosing SourcePane owns scrolling. */
export default function OriginalDocument({ data, name, zoom, fit, targetPage, onReady, onError }: OriginalDocumentProps) {
  const container = useRef<HTMLDivElement>(null);
  const callbacks = useRef({ onReady, onError });
  callbacks.current = { onReady, onError };
  const [loaded, setLoaded] = useState<{ data: Uint8Array; pages: PDFPageProxy[] } | null>(null);
  const [width, setWidth] = useState(0);
  const pages = loaded?.data === data ? loaded.pages : [];

  useEffect(() => {
    const node = container.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(1, Math.floor(entry.contentRect.width))));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    let active = true;
    // PDF.js transfers its input to the worker. Keep the cached source intact.
    const task = getDocument({ data: data.slice(), useSystemFonts: true, useWasm: false,
      wasmUrl: new URL('/assets/', window.location.href).href,
      enableXfa: false, stopAtErrors: true, maxImageSize: 16_000_000, canvasMaxAreaInBytes: 32_000_000 });
    void task.promise.then(async pdf => {
      if (!active) return;
      if (pdf.numPages > 500) throw new Error('Document exceeds the preview page limit.');
      const next = await Promise.all(Array.from({ length: pdf.numPages }, (_, index) => pdf.getPage(index + 1)));
      if (active) setLoaded({ data, pages: next });
    }).catch(() => { if (active) callbacks.current.onError(); });
    return () => { active = false; void task.destroy().catch(() => undefined); };
  }, [data]);

  useEffect(() => {
    if (!pages.length || !width) return;
    const frame = requestAnimationFrame(() => callbacks.current.onReady?.());
    return () => cancelAnimationFrame(frame);
  }, [loaded, !!width]);

  return <div className="source-original-document" ref={container} role="group" aria-label={`Original document: ${name}`}>
    {!pages.length || !width ? <div className="source-empty" role="status">Loading original document…</div> : pages.map(page => {
      const base = page.getViewport({ scale: 1 });
      const scale = width / base.width * (fit ? 1 : zoom);
      return <OriginalPage key={page.pageNumber} page={page} name={name} scale={scale}
        highlighted={targetPage === page.pageNumber} onError={() => callbacks.current.onError()} />;
    })}
  </div>;
}

function OriginalPage({ page, name, scale, highlighted, onError }: {
  page: PDFPageProxy;
  name: string;
  scale: number;
  highlighted: boolean;
  onError: () => void;
}) {
  const article = useRef<HTMLElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const failure = useRef(onError); failure.current = onError;
  const description = useId();
  const [text, setText] = useState('');
  const [visible, setVisible] = useState(page.pageNumber === 1);
  const [renderedScale, setRenderedScale] = useState<number | null>(null);
  const viewport = page.getViewport({ scale });

  useEffect(() => {
    const node = article.current;
    if (!node) return;
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) { setVisible(true); observer.disconnect(); }
    }, { root: node.closest('.source-scroll'), rootMargin: '600px' });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    let active = true;
    void page.getTextContent().then(content => {
      if (active) setText(content.items.map(item => 'str' in item ? item.str : '').join(' '));
    }).catch(() => undefined);
    return () => { active = false; };
  }, [page]);

  useEffect(() => {
    const node = canvas.current;
    if (!node || !visible) return;
    let active = true;
    let task: RenderTask | undefined;
    const display = page.getViewport({ scale });
    const density = Math.min(window.devicePixelRatio || 1, 2, Math.sqrt(8_000_000 / (display.width * display.height)));
    node.width = Math.max(1, Math.floor(display.width * density));
    node.height = Math.max(1, Math.floor(display.height * density));
    try {
      task = page.render({ canvas: node, viewport: display, transform: [density, 0, 0, density, 0, 0] });
      void task.promise.then(() => { if (active) setRenderedScale(scale); }).catch(error => {
        if (active && error?.name !== 'RenderingCancelledException') failure.current();
      });
    } catch { if (active) failure.current(); }
    return () => { active = false; task?.cancel(); };
  }, [page, scale, visible]);

  return <article className="source-original-page" ref={article} data-page={page.pageNumber}
    data-highlight={highlighted} data-rendered={renderedScale === scale} role="img"
    aria-label={`${name}, page ${page.pageNumber}`} aria-describedby={text ? description : undefined}
    style={{ width: viewport.width, height: viewport.height }}>
    <canvas ref={canvas} aria-hidden="true" />
    {text && <p className="source-original-accessible" id={description}>{text}</p>}
  </article>;
}
