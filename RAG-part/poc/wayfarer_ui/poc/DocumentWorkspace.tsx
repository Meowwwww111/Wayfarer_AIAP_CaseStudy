import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ArrowLeftRight, ChevronLeft, ChevronRight, FileText, Maximize2, Minus, Plus, X } from 'lucide-react';
import { api, safeError } from './api';
import type { DocumentContent, DocumentManifest, DocumentPosition, DocumentWorkspaceProps, SourceDocument } from './contracts';
import './documents.css';
const OriginalDocument = lazy(() => import('./OriginalDocument'));

export default function DocumentWorkspace({ runId, claimId, revisionToken, state, onStateChange, sourceTarget, onContentError }: DocumentWorkspaceProps) {
  const [manifest, setManifest] = useState<DocumentManifest | null>(null); const [contents, setContents] = useState<Record<string, DocumentContent>>({}); const [error, setError] = useState('');
  const current = useRef(state); current.current = state;
  const change = (patch: Partial<typeof state>) => onStateChange({ ...current.current, ...patch });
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
  const compare = documents.find(doc => doc.document_id === state.compareId && doc.document_id !== selected?.document_id) || documents.find(doc => doc.document_id !== selected?.document_id);
  const sourceKey = JSON.stringify(sourceTarget || null);
  useEffect(() => {
    if (!sourceTarget || !documents.length) return;
    const match = documents.find(doc => doc.document_id === sourceTarget.documentId) || documents.find(doc => contents[doc.document_id]?.pages.some(page => page.blocks.some(block => sourceTarget.field && block.fields.includes(sourceTarget.field) || sourceTarget.locator && block.locator === sourceTarget.locator)));
    if (match && match.document_id !== current.current.selectedId) change({ selectedId: match.document_id });
  }, [sourceKey, contents, manifest]);
  function move(offset: number) { if (!selected) return; const index = documents.findIndex(doc => doc.document_id === selected.document_id); const next = documents[index + offset]; if (next) change({ selectedId: next.document_id }); }
  const savePosition = (doc: SourceDocument, position: DocumentPosition) => { const key = `${doc.document_id}:${doc.digest}`; const previous = current.current.documents || {}; change({ documents: { ...previous, [key]: position } }); };
  return <section className="source-workspace" aria-label="Claim source documents">
    <div className="source-toolbar"><div className="source-tabs" role="tablist" aria-label="Documents">{documents.map((doc, index) => <button key={doc.document_id} role="tab" id={`tab-${doc.document_id}`} aria-controls={selected?.document_id === doc.document_id ? `pane-${doc.document_id}` : undefined} aria-selected={selected?.document_id === doc.document_id} onClick={() => change({ selectedId: doc.document_id })}><span>{index + 1}</span>{doc.kind.replaceAll('_', ' ')}{doc.state !== 'Available' && <small data-state={doc.state}>{doc.state}</small>}</button>)}</div><button className={`icon-button ${state.comparison ? 'selected' : ''}`} aria-label={state.comparison ? 'Close source comparison' : 'Compare two sources'} aria-pressed={!!state.comparison} disabled={documents.length < 2} onClick={() => change({ comparison: !state.comparison })}>{state.comparison ? <X size={16} /> : <ArrowLeftRight size={16} />}</button></div>
    {error ? <div className="source-empty" role="alert">{error}</div> : !manifest ? <div className="source-empty" role="status">Loading source documents…</div> : !selected ? <div className="source-empty">No source documents are available.</div> : <div className={`source-stage ${state.comparison ? 'source-comparison' : ''}`}>
      <div className="source-primary"><button className="source-navigation source-previous" aria-label="Previous document" disabled={documents[0]?.document_id === selected.document_id} onClick={() => move(-1)}><ChevronLeft /></button><SourcePane key={selected.document_id} doc={selected} content={contents[selected.document_id]} position={state.documents?.[`${selected.document_id}:${selected.digest}`]} target={sourceTarget} onPosition={position => savePosition(selected, position)} /><button className="source-navigation source-next" aria-label="Next document" disabled={documents.at(-1)?.document_id === selected.document_id} onClick={() => move(1)}><ChevronRight /></button></div>
      {state.comparison && compare && <div className="source-secondary"><label className="source-compare-select">Compare with<select aria-label="Comparison document" value={compare.document_id} onChange={event => change({ compareId: event.target.value })}>{documents.filter(doc => doc.document_id !== selected.document_id).map(doc => <option key={doc.document_id} value={doc.document_id}>{doc.kind} · {doc.state}</option>)}</select></label><SourcePane key={compare.document_id} doc={compare} content={contents[compare.document_id]} position={state.documents?.[`${compare.document_id}:${compare.digest}`]} onPosition={position => savePosition(compare, position)} /></div>}
    </div>}
    <footer className="source-footer"><span><FileText size={12} />Claim source documents</span><span>{selected ? `${documents.findIndex(doc => doc.document_id === selected.document_id) + 1} / ${documents.length}` : '0 / 0'}</span></footer>
  </section>;
}

function SourcePane({ doc, content, position, target, onPosition }: { doc: SourceDocument; content?: DocumentContent; position?: DocumentPosition; target?: DocumentWorkspaceProps['sourceTarget']; onPosition: (position: DocumentPosition) => void }) {
  const scroller = useRef<HTMLDivElement>(null); const sheet = useRef<HTMLDivElement>(null); const current = useRef(position); current.current = position;
  const [showText, setShowText] = useState(!doc.original);
  const [original, setOriginal] = useState<Uint8Array | null>(null);
  const [originalError, setOriginalError] = useState('');
  const restoring = useRef(true);
  const textScroll = useRef(0);
  const zoom = position?.zoom || 1; const fit = position?.fit !== false;
  useEffect(() => {
    if (!doc.original) return;
    const controller = new AbortController(); setOriginal(null); setOriginalError('');
    void api.document(doc.document_id, doc.digest, controller.signal).then(data => {
      if (!controller.signal.aborted) setOriginal(data);
    }).catch(failure => { if (!controller.signal.aborted) setOriginalError(safeError(failure)); });
    return () => controller.abort();
  }, [doc.document_id, doc.digest, doc.original?.digest]);
  const targetPage = target && content?.pages.find(page => page.blocks.some(block => target.locator ? target.locator === block.locator : !!target.field && block.fields.includes(target.field)))?.page;
  function scrollToTarget() {
    if (!target || !scroller.current) return;
    const block = showText ? sheet.current?.querySelector<HTMLElement>('[data-highlight="true"]') : scroller.current.querySelector<HTMLElement>(`.source-original-page[data-page="${targetPage}"]`);
    if (block) scroller.current.scrollTo({ top: Math.max(0, block.getBoundingClientRect().top - scroller.current.getBoundingClientRect().top + scroller.current.scrollTop - 20), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
  }
  function restorePosition() {
    if (scroller.current) scroller.current.scrollTop = showText && doc.original ? textScroll.current : current.current?.scrollTop || 0;
    restoring.current = false;
    scrollToTarget();
  }
  function switchView(text: boolean) {
    if (text === showText) return;
    if (showText) textScroll.current = scroller.current?.scrollTop || 0;
    restoring.current = true;
    setShowText(text);
  }
  useLayoutEffect(() => { if (showText && content) restorePosition(); }, [doc.document_id, content, showText]);
  useEffect(scrollToTarget, [content, JSON.stringify(target), showText]);
  const update = (next: Partial<DocumentPosition>) => onPosition({ zoom, fit, scrollTop: showText && doc.original ? current.current?.scrollTop || 0 : scroller.current?.scrollTop || 0, ...next });
  return <div className="source-pane" id={`pane-${doc.document_id}`} role="tabpanel" aria-label={`${doc.kind} source`}>
    <div className="source-page-tools"><span title={doc.name}>{doc.kind} <small>{doc.state}</small></span><div><button className="icon-button" aria-label={`Zoom out ${doc.kind}`} disabled={zoom <= .6} onClick={() => update({ zoom: Math.max(.6, Math.round((zoom - .1) * 10) / 10), fit: false })}><Minus size={14} /></button><output aria-label={`${doc.kind} zoom`}>{Math.round(zoom * 100)}%</output><button className="icon-button" aria-label={`Zoom in ${doc.kind}`} disabled={zoom >= 2} onClick={() => update({ zoom: Math.min(2, Math.round((zoom + .1) * 10) / 10), fit: false })}><Plus size={14} /></button><button className="icon-button" aria-label={`Fit ${doc.kind} to width`} onClick={() => update({ zoom: 1, fit: true })}><Maximize2 size={14} /></button></div></div>
    <div className="source-format-tools"><span className="source-filename" title={doc.name}>{doc.name.split('/').at(-1)}</span>{doc.original ? <div role="group" aria-label={`${doc.kind} document view`}><button aria-label={`Show original document for ${doc.kind}`} aria-pressed={!showText} onClick={() => switchView(false)}>Original document</button><button aria-label={`Show extracted text for ${doc.kind}`} aria-pressed={showText} disabled={!content} onClick={() => switchView(true)}>Extracted text</button></div> : <small>Original file unavailable · Extracted text</small>}</div>
    <div className="source-scroll" ref={scroller} tabIndex={0} aria-label={`Scroll ${doc.kind} document`} onScroll={() => { const top = scroller.current?.scrollTop || 0; if (showText && doc.original) { textScroll.current = top; return; } if (!restoring.current && Math.abs(top - (current.current?.scrollTop || 0)) > 3) update({ scrollTop: top }); }}>
      {!showText && doc.original ? originalError ? <div className="source-empty" role="alert"><FileText /><strong>Original document unavailable</strong><p>{originalError}</p>{content && <p>Choose Extracted text above to review the available passages.</p>}</div> : !original ? <div className="source-empty" role="status">Loading original document…</div> : <Suspense fallback={<div className="source-empty" role="status">Loading original document…</div>}><OriginalDocument data={original} name={doc.name} zoom={zoom} fit={fit} targetPage={targetPage || undefined} onReady={restorePosition} onError={() => setOriginalError('The original file could not be displayed. Review the available extracted text.')} /></Suspense> : doc.state === 'Missing' || doc.state === 'Unreadable' ? <div className="source-empty"><FileText /><strong>{doc.state === 'Missing' ? 'Source missing' : 'Source unreadable'}</strong><p>This source requires attention. Content has not been inferred.</p></div> : !content ? <div className="source-empty" role="status">Loading extracted text…</div> : <div ref={sheet} className="source-sheet" style={{ fontSize: `${zoom}em`, width: fit ? '100%' : `${Math.max(100, zoom * 100)}%` }}><div className="source-paper-heading"><span>EXTRACTED TEXT</span><strong>{doc.kind.replaceAll('_', ' ')}</strong><small>Text passages from the source document</small></div>{content.pages.map(page => <article className="source-page" key={page.page}><header>Page {page.page}</header>{page.blocks.map(block => { const highlighted = !!target && (target.locator ? target.locator === block.locator : !!target.field && block.fields.includes(target.field)); return <div className="source-block" key={block.locator} data-highlight={highlighted}><small>{block.locator}{block.fields.length ? ` · ${block.fields.map(field => field.replaceAll('_', ' ')).join(', ')}` : ''}</small><p>{block.text}</p></div>; })}</article>)}<p className="source-projection-label">{content.projection}</p></div>}
    </div>
  </div>;
}
