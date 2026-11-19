import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ArrowLeftRight, ChevronLeft, ChevronRight, FileText, Hand, Maximize2, Minus, Plus, RotateCcw, X } from 'lucide-react';
import { api, safeError } from './api';
import type { DocumentContent, DocumentManifest, DocumentPosition, DocumentWorkspaceProps, SourceDocument } from './contracts';
import ExtractedEvidence from './ExtractedEvidence';
import { useDocumentPan } from './useDocumentPan';
import './documents.css';
import './document-view-controls.css';
const OriginalDocument = lazy(() => import('./OriginalDocument'));

export default function DocumentWorkspace({ claimInput, runId, claimId, revisionToken, state, onStateChange, sourceTarget, onContentError }: DocumentWorkspaceProps) {
  const [manifest, setManifest] = useState<DocumentManifest | null>(null); const [contents, setContents] = useState<Record<string, DocumentContent>>({}); const [error, setError] = useState('');
  const [evidenceTarget, setEvidenceTarget] = useState<DocumentWorkspaceProps['sourceTarget']>();
  useEffect(() => setEvidenceTarget(undefined), [sourceTarget, claimId]);
  const current = useRef(state); current.current = state;
  const change = (patch: Partial<typeof state>) => { const next = { ...current.current, ...patch }; current.current = next; onStateChange(next); };
  useEffect(() => {
    const controller = new AbortController(); setManifest(null); setContents({}); setError('');
    void api.get<DocumentManifest>('documents', { run_id: runId, claim_id: claimId, expected_revision: revisionToken }, controller.signal).then(async value => {
      if (controller.signal.aborted) return; setManifest(value);
      const records = await Promise.all(value.documents.filter(doc => ['Available', 'Replaced'].includes(doc.state)).map(async doc => [doc.document_id, await api.get<DocumentContent>('document', { document_id: doc.document_id, expected_digest: doc.digest }, controller.signal)] as const));
      if (!controller.signal.aborted) setContents(Object.fromEntries(records));
    }).catch(failure => { if (!controller.signal.aborted) { const message = safeError(failure); setError(message); onContentError?.(message); } });
    return () => controller.abort();
  }, [runId, claimId, revisionToken]);
  const documents = manifest?.documents || []; const selected = documents.find(doc => doc.document_id === state.selectedId) || documents[0];
  const compareFields = !!claimInput && (!state.compareId || state.compareId === 'extracted-fields');
  const compareText = state.compareId === 'current-source-text';
  const compare = compareText || compareFields ? selected : documents.find(doc => doc.document_id === state.compareId && doc.document_id !== selected?.document_id) || documents.find(doc => doc.document_id !== selected?.document_id);
  const sourceKey = JSON.stringify(sourceTarget || null);
  useEffect(() => {
    if (!sourceTarget || !documents.length) return;
    const match = documents.find(doc => doc.document_id === sourceTarget.documentId) || documents.find(doc => contents[doc.document_id]?.pages.some(page => page.blocks.some(block => sourceTarget.field && block.fields.includes(sourceTarget.field) || sourceTarget.locator && block.locator === sourceTarget.locator)));
    if (match && match.document_id !== current.current.selectedId) change({ selectedId: match.document_id });
  }, [sourceKey, contents, manifest]);
  function move(offset: number) { if (!selected) return; const index = documents.findIndex(doc => doc.document_id === selected.document_id); const next = documents[index + offset]; if (next) change({ selectedId: next.document_id }); }
  const savePosition = (doc: SourceDocument, position: DocumentPosition, secondary = false) => { const key = `${doc.document_id}:${doc.digest}${secondary ? ":comparison" : ""}`; const previous = current.current.documents || {}; change({ documents: { ...previous, [key]: position } }); };
  return <section className="source-workspace" aria-label="Claim source documents">
    <div className="source-toolbar" data-tour="finance-sources"><div className="source-tabs" role="tablist" aria-label="Documents">{documents.map((doc, index) => <button key={doc.document_id} role="tab" id={`tab-${doc.document_id}`} aria-controls={selected?.document_id === doc.document_id ? `pane-${doc.document_id}` : undefined} aria-selected={selected?.document_id === doc.document_id} onClick={() => change({ selectedId: doc.document_id })}><span>{index + 1}</span>{doc.kind.replaceAll('_', ' ')}{doc.state !== 'Available' && <small data-state={doc.state}>{doc.state}</small>}</button>)}</div><button className={`icon-button ${state.comparison ? 'selected' : ''}`} aria-label={state.comparison ? 'Close source comparison' : 'Compare two sources'} aria-pressed={!!state.comparison} disabled={!documents.length} onClick={() => change({ comparison: !state.comparison })}>{state.comparison ? <X size={16} /> : <ArrowLeftRight size={16} />}</button></div>
    {error ? <div className="source-empty" role="alert">{error}</div> : !manifest ? <div className="source-empty" role="status">Loading source documents…</div> : !selected ? <div className="source-empty">No source documents are available.</div> : <div className={`source-stage ${state.comparison ? 'source-comparison' : ''}`}>
      <div className="source-primary"><button className="source-navigation source-previous" aria-label="Previous document" disabled={documents[0]?.document_id === selected.document_id} onClick={() => move(-1)}><ChevronLeft /></button><SourcePane key={selected.document_id} doc={selected} content={contents[selected.document_id]} position={state.documents?.[`${selected.document_id}:${selected.digest}`]} target={evidenceTarget || sourceTarget} onPosition={position => savePosition(selected, position)} /><button className="source-navigation source-next" aria-label="Next document" disabled={documents.at(-1)?.document_id === selected.document_id} onClick={() => move(1)}><ChevronRight /></button></div>
      {state.comparison && compare && <div className="source-secondary"><label className="source-compare-select">Compare with<select aria-label="Comparison document" value={compareFields ? 'extracted-fields' : compareText ? 'current-source-text' : compare.document_id} onChange={event => change({ compareId: event.target.value })}>{claimInput && <option value="extracted-fields">Extracted fields · Source evidence</option>}<option value="current-source-text">Current source · Extracted text</option>{documents.filter(doc => doc.document_id !== selected.document_id).map(doc => <option key={doc.document_id} value={doc.document_id}>{doc.kind} · {doc.state}</option>)}</select></label><>{compareFields && claimInput ? <ExtractedEvidence key={claimId} input={claimInput} documents={documents} onSource={target => { setEvidenceTarget(target); change({ selectedId: target.documentId }); }} /> : <SourcePane key={`${compare.document_id}:${compareText}`} paneId={`comparison-${compare.document_id}`} initialText={compareText} doc={compare} content={contents[compare.document_id]} position={state.documents?.[`${compare.document_id}:${compare.digest}:comparison`]} onPosition={position => savePosition(compare, position, true)} />}</></div>}
    </div>}
    <footer className="source-footer"><span><FileText size={12} />Claim source documents</span><span>{selected ? `${documents.findIndex(doc => doc.document_id === selected.document_id) + 1} / ${documents.length}` : '0 / 0'}</span></footer>
  </section>;
}

function SourcePane({ doc, content, position, target, onPosition, paneId, initialText = false }: { paneId?: string; initialText?: boolean; doc: SourceDocument; content?: DocumentContent; position?: DocumentPosition; target?: DocumentWorkspaceProps['sourceTarget']; onPosition: (position: DocumentPosition) => void }) {
  const scroller = useRef<HTMLDivElement>(null); const sheet = useRef<HTMLDivElement>(null); const current = useRef(position); current.current = position;
  const [showText, setShowText] = useState(initialText || !doc.original);
  const [handTools, setHandTools] = useState({ original: true, text: false });
  const [original, setOriginal] = useState<Uint8Array | null>(null);
  const [originalError, setOriginalError] = useState('');
  const restoring = useRef(true);
  const textScroll = useRef({ top: 0, left: 0 });
  const pendingZoom = useRef<{ top: number; left: number; page?: { number: string; x: number; y: number } } | null>(null);
  const zoom = Math.min(3, Math.max(.5, position?.zoom || 1)); const fit = position?.fit !== false;
  const handEnabled = showText ? handTools.text : handTools.original;
  const { panHandlers, isPanning } = useDocumentPan(scroller, handEnabled);
  useEffect(() => {
    if (!doc.original) return;
    const controller = new AbortController(); setOriginal(null); setOriginalError('');
    void api.document(doc.document_id, doc.digest, controller.signal).then(data => {
      if (!controller.signal.aborted) setOriginal(data);
    }).catch(failure => { if (!controller.signal.aborted) setOriginalError(safeError(failure)); });
    return () => controller.abort();
  }, [doc.document_id, doc.digest, doc.original?.digest]);
  const targetPage = target?.page ?? (target && content?.pages.find(page => page.blocks.some(block => target.locator ? target.locator === block.locator : !!target.field && block.fields.includes(target.field)))?.page);
  function scrollToTarget() {
    if (!target || !scroller.current) return;
    const block = showText ? sheet.current?.querySelector<HTMLElement>('[data-highlight="true"]') : scroller.current.querySelector<HTMLElement>(`.source-original-page[data-page="${targetPage}"]`);
    if (block) scroller.current.scrollTo({ top: Math.max(0, block.getBoundingClientRect().top - scroller.current.getBoundingClientRect().top + scroller.current.scrollTop - 20), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
  }
  function restorePosition() {
    if (scroller.current) {
      scroller.current.scrollTop = showText && doc.original ? textScroll.current.top : current.current?.scrollTop || 0;
      scroller.current.scrollLeft = showText && doc.original ? textScroll.current.left : current.current?.scrollLeft || 0;
    }
    restoring.current = false;
    scrollToTarget();
  }
  function switchView(text: boolean) {
    if (text === showText) return;
    if (showText && scroller.current) textScroll.current = { top: scroller.current.scrollTop, left: scroller.current.scrollLeft };
    restoring.current = true;
    setShowText(text);
  }
  useLayoutEffect(() => { if (showText && content) restorePosition(); }, [doc.document_id, content, showText]);
  useEffect(scrollToTarget, [content, JSON.stringify(target), showText]);
  const update = (next: Partial<DocumentPosition>) => onPosition({ zoom, fit, scrollTop: showText && doc.original ? current.current?.scrollTop || 0 : scroller.current?.scrollTop || 0, scrollLeft: showText && doc.original ? current.current?.scrollLeft || 0 : scroller.current?.scrollLeft || 0, ...next });
  function saveScroll() {
    const node = scroller.current;
    if (!node || restoring.current) return;
    if (showText && doc.original) { textScroll.current = { top: node.scrollTop, left: node.scrollLeft }; return; }
    if (Math.abs(node.scrollTop - (current.current?.scrollTop || 0)) > 1 || Math.abs(node.scrollLeft - (current.current?.scrollLeft || 0)) > 1) update({ scrollTop: node.scrollTop, scrollLeft: node.scrollLeft });
  }
  function changeZoom(nextZoom: number, nextFit = false, reset = false) {
    const node = scroller.current;
    if (!node) return;
    const ratio = (nextFit ? 1 : nextZoom) / (fit ? 1 : zoom);
    const anchor: NonNullable<typeof pendingZoom.current> = {
      top: reset ? 0 : Math.max(0, (node.scrollTop + node.clientHeight / 2) * ratio - node.clientHeight / 2),
      left: reset ? 0 : Math.max(0, (node.scrollLeft + node.clientWidth / 2) * ratio - node.clientWidth / 2),
    };
    if (!reset && !showText) {
      const bounds = node.getBoundingClientRect();
      const center = bounds.top + node.clientHeight / 2;
      const page = Array.from(node.querySelectorAll<HTMLElement>('.source-original-page')).find(item => item.getBoundingClientRect().bottom >= center);
      const rect = page?.getBoundingClientRect();
      if (page && rect?.width && rect.height) anchor.page = {
        number: page.dataset.page || '1',
        x: (bounds.left + node.clientWidth / 2 - rect.left) / rect.width,
        y: (center - rect.top) / rect.height,
      };
    }
    if (nextZoom === zoom && nextFit === fit) {
      node.scrollTo({ top: anchor.top, left: anchor.left, behavior: 'instant' });
      saveScroll();
      return;
    }
    pendingZoom.current = anchor;
    restoring.current = true;
    update({ zoom: nextZoom, fit: nextFit });
  }
  useLayoutEffect(() => {
    const node = scroller.current;
    const anchor = pendingZoom.current;
    if (!node || !anchor) return;
    pendingZoom.current = null;
    let { top, left } = anchor;
    if (anchor.page) {
      const page = node.querySelector<HTMLElement>(`.source-original-page[data-page="${anchor.page.number}"]`);
      if (page) {
        const bounds = node.getBoundingClientRect();
        const rect = page.getBoundingClientRect();
        top = node.scrollTop + rect.top - bounds.top + rect.height * anchor.page.y - node.clientHeight / 2;
        left = node.scrollLeft + rect.left - bounds.left + rect.width * anchor.page.x - node.clientWidth / 2;
      }
    }
    node.scrollTo({ top, left, behavior: 'instant' });
    restoring.current = false;
    saveScroll();
  }, [zoom, fit]);
  return <div className="source-pane" id={paneId || `pane-${doc.document_id}`} role="tabpanel" aria-label={`${doc.kind} source`}>
    <div className="source-page-tools"><span title={doc.name}>{doc.kind} <small>{doc.state}</small></span><div className="document-view-controls" role="group" aria-label={`${doc.kind} reading controls`}><button className="icon-button" aria-label={`Zoom out ${doc.kind}`} title="Zoom out" disabled={zoom <= .5} onClick={() => changeZoom(Math.max(.5, Math.round((zoom - .1) * 10) / 10))}><Minus size={14} /></button><output aria-label={`${doc.kind} zoom`}>{Math.round(zoom * 100)}%</output><button className="icon-button" aria-label={`Zoom in ${doc.kind}`} title="Zoom in" disabled={zoom >= 3} onClick={() => changeZoom(Math.min(3, Math.round((zoom + .1) * 10) / 10))}><Plus size={14} /></button><button className="icon-button" aria-label={`Fit ${doc.kind} to width`} title="Fit to width" aria-pressed={fit} onClick={() => changeZoom(1, true)}><Maximize2 size={14} /></button><button className="icon-button" aria-label={`Reset ${doc.kind} view`} title="Reset to 100% and document start" onClick={() => changeZoom(1, false, true)}><RotateCcw size={14} /></button><button className="icon-button" aria-label={`Hand tool for ${doc.kind}`} title={handEnabled ? 'Turn off drag to move' : 'Turn on drag to move'} aria-pressed={handEnabled} onClick={() => setHandTools(previous => ({ ...previous, [showText ? 'text' : 'original']: !handEnabled }))}><Hand size={14} /></button></div></div>
    <div className="source-format-tools"><span className="source-filename" title={doc.name}>{doc.name.split('/').at(-1)}</span>{doc.original ? <div role="group" aria-label={`${doc.kind} document view`}><button aria-label={`Show original document for ${doc.kind}`} aria-pressed={!showText} onClick={() => switchView(false)}>Original document</button><button aria-label={`Show extracted text for ${doc.kind}`} aria-pressed={showText} disabled={!content} onClick={() => switchView(true)}>Extracted text</button></div> : <small>Original file unavailable · Extracted text</small>}</div>
    <div className={`source-scroll ${handEnabled ? 'document-pan-enabled' : ''} ${isPanning ? 'document-is-panning' : ''}`} ref={scroller} tabIndex={0} aria-label={`Scroll ${doc.kind} document`} {...panHandlers} onScroll={saveScroll}>
      {!showText && doc.original ? originalError ? <div className="source-empty" role="alert"><FileText /><strong>Original document unavailable</strong><p>{originalError}</p>{content && <p>Choose Extracted text above to review the available passages.</p>}</div> : !original ? <div className="source-empty" role="status">Loading original document…</div> : <Suspense fallback={<div className="source-empty" role="status">Loading original document…</div>}><OriginalDocument data={original} name={doc.name} zoom={zoom} fit={fit} targetPage={targetPage || undefined} onReady={restorePosition} onError={() => setOriginalError('The original file could not be displayed. Review the available extracted text.')} /></Suspense> : doc.state === 'Missing' || doc.state === 'Unreadable' ? <div className="source-empty"><FileText /><strong>{doc.state === 'Missing' ? 'Source missing' : 'Source unreadable'}</strong><p>This source requires attention. Content has not been inferred.</p></div> : !content ? <div className="source-empty" role="status">Loading extracted text…</div> : <div ref={sheet} className="source-sheet" style={{ fontSize: `${zoom}em`, width: fit ? '100%' : `${Math.max(100, zoom * 100)}%` }}><div className="source-paper-heading"><span>EXTRACTED TEXT</span><strong>{doc.kind.replaceAll('_', ' ')}</strong><small>Text passages from the source document</small></div>{content.pages.map(page => <article className="source-page" key={page.page}><header>Page {page.page}</header>{page.blocks.map(block => { const highlighted = !!target && (target.locator ? target.locator === block.locator : !!target.field && block.fields.includes(target.field)); return <div className="source-block" key={block.locator} data-highlight={highlighted}><small>{block.locator}{block.fields.length ? ` · ${block.fields.map(field => field.replaceAll('_', ' ')).join(', ')}` : ''}</small><p>{block.text}</p></div>; })}</article>)}<p className="source-projection-label">{content.projection}</p></div>}
    </div>
    <small className="source-reading-hint">{handEnabled ? 'Drag to move · Scroll to read' : showText ? 'Select text · Scroll to read' : 'Scroll to read · Use Hand to move'}</small>
  </div>;
}
