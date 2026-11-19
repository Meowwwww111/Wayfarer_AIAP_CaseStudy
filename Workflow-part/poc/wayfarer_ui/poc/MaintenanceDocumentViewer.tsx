import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { FileText, Hand, Maximize2, Minus, Plus, RefreshCw, RotateCcw } from 'lucide-react';
import { aborted, api, human, object, safeError, textValue } from './api';
import { authFailure, type PreferencesController } from './hooks';
import { useDocumentPan } from './useDocumentPan';
import './document-view-controls.css';
import './maintenance-document-viewer.css';

const OriginalDocument = lazy(() => import('./OriginalDocument'));

interface EvidenceDocument {
  document_id: string;
  name: string;
  kind: string;
  text: string;
  original_available: boolean;
}

interface Citation {
  document: string;
  page: number;
  quote: string;
  sequence: number;
}

interface Props {
  claimId: string;
  documents: EvidenceDocument[];
  preferences: PreferencesController;
  citation?: Citation | null;
}

type View = 'original' | 'text';
interface Position { zoom: number; fit: boolean; scrollTop: number; scrollLeft: number }

function finiteNumber(value: unknown, fallback: number) {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback;
}

function savedPosition(preferences: PreferencesController, key: string): Position {
  const saved = object(object(object(preferences.valueRef.current.panel_context).maintenance_document_positions)[key]);
  return {
    zoom: Math.min(3, Math.max(.5, finiteNumber(saved.zoom, 1))),
    fit: saved.fit !== false,
    scrollTop: Math.max(0, finiteNumber(saved.scrollTop, 0)),
    scrollLeft: Math.max(0, finiteNumber(saved.scrollLeft, 0)),
  };
}

export default function MaintenanceDocumentViewer({ claimId, documents, preferences, citation }: Props) {
  const saved = object(preferences.value.panel_context);
  const [documentId, setDocumentId] = useState(() => textValue(saved.maintenance_document_id, ''));
  const [view, setView] = useState<View>(() => saved.maintenance_document_view === 'text' ? 'text' : 'original');
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);
  const consumedCitation = useRef('');
  const [handTools, setHandTools] = useState({ original: true, text: false });
  const selected = documents.find(item => item.document_id === documentId) || documents[0];
  const citationSource = citation && documents.find(item => item.document_id === citation.document || item.name === citation.document);

  useEffect(() => { setActiveCitation(null); }, [claimId]);

  useEffect(() => {
    if (!selected) return;
    preferences.merge('panel_context', {
      maintenance_document_id: selected.document_id,
      maintenance_document_view: view,
    });
  }, [selected?.document_id, view, preferences.merge]);

  useEffect(() => {
    if (!citation || !citationSource) return;
    setDocumentId(citationSource.document_id);
    setActiveCitation(citation);
  }, [claimId, citation?.sequence, citationSource?.document_id]);

  const selectedCitation = selected && activeCitation &&
    (activeCitation.document === selected.document_id || activeCitation.document === selected.name) ? activeCitation : null;

  return <section className="maintenance-source-pane" aria-label="Original evidence">
    <div className="maintenance-source-controls">
      <label className="maintenance-field">Source document
        <select aria-label="Source document" value={selected?.document_id || ''} onChange={event => {
          setDocumentId(event.target.value);
          setActiveCitation(null);
        }}>
          {documents.map(item => <option key={item.document_id} value={item.document_id}>{item.name}</option>)}
        </select>
      </label>
      <div className="maintenance-source-views" role="group" aria-label="Source view">
        <button aria-pressed={view === 'original'} onClick={() => setView('original')}>Original PDF</button>
        <button aria-pressed={view === 'text'} onClick={() => setView('text')}>Extracted text</button>
      </div>
    </div>
    {selected ? <DocumentReader
      key={JSON.stringify([claimId, selected.document_id, view])}
      claimId={claimId} document={selected} view={view} preferences={preferences}
      citation={selectedCitation} handEnabled={handTools[view]}
      citationPending={!!selectedCitation && consumedCitation.current !== `${claimId}:${selectedCitation.sequence}`}
      onCitationApplied={() => { if (selectedCitation) consumedCitation.current = `${claimId}:${selectedCitation.sequence}`; }}
      onToggleHand={() => setHandTools(previous => ({ ...previous, [view]: !previous[view] }))}
      onShowText={() => setView('text')}
    /> : <div className="maintenance-source-unavailable"><FileText /><p>No source documents are available.</p></div>}
  </section>;
}

function DocumentReader({ claimId, document, view, preferences, citation, citationPending, onCitationApplied, handEnabled, onToggleHand, onShowText }: {
  claimId: string;
  document: EvidenceDocument;
  view: View;
  preferences: PreferencesController;
  citation: Citation | null;
  citationPending: boolean;
  onCitationApplied: () => void;
  handEnabled: boolean;
  onToggleHand: () => void;
  onShowText: () => void;
}) {
  const positionKey = JSON.stringify([claimId, document.document_id, view]);
  const [display, setDisplay] = useState(() => savedPosition(preferences, positionKey));
  const position = useRef(display);
  const { zoom, fit } = display;
  const scroller = useRef<HTMLDivElement>(null);
  const { panHandlers, isPanning } = useDocumentPan(scroller, handEnabled);
  const [pdf, setPdf] = useState<Uint8Array | null>(null);
  const [pdfError, setPdfError] = useState('');
  const [pdfLoading, setPdfLoading] = useState(false);
  const [pdfRetry, setPdfRetry] = useState(0);
  const ready = useRef(false);
  const initialized = useRef(false);
  const restoring = useRef(true);
  const restoreFrame = useRef<number | null>(null);
  const appliedCitation = useRef<number | null>(null);
  const latest = useRef({ preferences, citation, citationPending, onCitationApplied });
  latest.current = { preferences, citation, citationPending, onCitationApplied };
  const pendingZoom = useRef<{ top: number; left: number; page?: { number: string; x: number; y: number } } | null>(null);

  function persist(next: Position) {
    position.current = next;
    const controller = latest.current.preferences;
    const previous = object(object(controller.valueRef.current.panel_context).maintenance_document_positions);
    // Refresh insertion order so the bounded map retains the most recently read sources.
    const entries = Object.entries(previous).filter(([key]) => key !== positionKey);
    entries.push([positionKey, next]);
    controller.merge('panel_context', { maintenance_document_positions: Object.fromEntries(entries.slice(-40)) });
  }

  function saveScroll() {
    const node = scroller.current;
    if (!node || !ready.current || restoring.current) return;
    const previous = position.current;
    if (Math.abs(node.scrollTop - previous.scrollTop) > 1 || Math.abs(node.scrollLeft - previous.scrollLeft) > 1) {
      persist({ ...previous, scrollTop: node.scrollTop, scrollLeft: node.scrollLeft });
    }
  }

  function settleScroll() {
    if (restoreFrame.current !== null) cancelAnimationFrame(restoreFrame.current);
    restoreFrame.current = requestAnimationFrame(() => {
      restoreFrame.current = null;
      restoring.current = false;
      saveScroll();
    });
  }

  function jumpToCitation() {
    const node = scroller.current;
    const target = latest.current.citation;
    if (!node || !ready.current || view !== 'original' || !target || !latest.current.citationPending || appliedCitation.current === target.sequence) return false;
    const page = node.querySelector<HTMLElement>(`.source-original-page[data-page="${Math.max(1, Math.floor(target.page))}"]`);
    if (!page) return false;
    appliedCitation.current = target.sequence;
    latest.current.onCitationApplied();
    restoring.current = true;
    const top = page.getBoundingClientRect().top - node.getBoundingClientRect().top + node.scrollTop - 12;
    node.scrollTo({ top: Math.max(0, top), left: 0, behavior: 'instant' });
    settleScroll();
    return true;
  }

  function restorePosition() {
    const node = scroller.current;
    if (!node) return;
    ready.current = true;
    if (jumpToCitation()) { initialized.current = true; return; }
    if (initialized.current) return;
    initialized.current = true;
    restoring.current = true;
    node.scrollTo({ top: position.current.scrollTop, left: position.current.scrollLeft, behavior: 'instant' });
    settleScroll();
  }

  useEffect(() => {
    if (view !== 'original' || !document.original_available) return;
    const controller = new AbortController();
    ready.current = false;
    initialized.current = false;
    restoring.current = true;
    setPdf(null);
    setPdfError('');
    setPdfLoading(true);
    void api.maintenanceDocument(claimId, document.document_id, controller.signal).then(data => {
      if (!controller.signal.aborted) setPdf(data);
    }).catch(failure => {
      if (!controller.signal.aborted && !aborted(failure)) {
        authFailure(failure);
        setPdfError(safeError(failure));
      }
    }).finally(() => { if (!controller.signal.aborted) setPdfLoading(false); });
    return () => controller.abort();
  }, [claimId, document.document_id, document.original_available, view, pdfRetry]);

  useLayoutEffect(() => {
    if (view === 'text') restorePosition();
  }, [view]);

  useEffect(() => { jumpToCitation(); }, [citation?.sequence, citation?.page]);

  useLayoutEffect(() => () => {
    saveScroll();
    if (restoreFrame.current !== null) cancelAnimationFrame(restoreFrame.current);
  }, []);

  function changeZoom(nextZoom: number, nextFit = false, reset = false) {
    const node = scroller.current;
    const previous = position.current;
    const ratio = (nextFit ? 1 : nextZoom) / (previous.fit ? 1 : previous.zoom);
    const anchor: NonNullable<typeof pendingZoom.current> = {
      top: reset ? 0 : node && ready.current ? Math.max(0, (node.scrollTop + node.clientHeight / 2) * ratio - node.clientHeight / 2) : previous.scrollTop,
      left: reset ? 0 : node && ready.current ? Math.max(0, (node.scrollLeft + node.clientWidth / 2) * ratio - node.clientWidth / 2) : previous.scrollLeft,
    };
    if (node && ready.current && !reset && view === 'original') {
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
    if (previous.zoom === nextZoom && previous.fit === nextFit) {
      if (reset) {
        node?.scrollTo({ top: 0, left: 0, behavior: 'instant' });
        persist({ ...previous, scrollTop: 0, scrollLeft: 0 });
      }
      return;
    }
    if (ready.current) {
      pendingZoom.current = anchor;
      restoring.current = true;
    }
    const next = { ...previous, zoom: nextZoom, fit: nextFit, ...(reset ? { scrollTop: 0, scrollLeft: 0 } : {}) };
    persist(next);
    setDisplay(next);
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
    node.scrollTo({ top: Math.max(0, top), left: Math.max(0, left), behavior: 'instant' });
    settleScroll();
  }, [zoom, fit]);

  return <>
    <div className="maintenance-document-tools document-view-controls" role="group" aria-label="Source reading controls">
      <button className="icon-button" aria-label="Zoom out source" title="Zoom out" disabled={zoom <= .5} onClick={() => changeZoom(Math.max(.5, Math.round((zoom - .1) * 10) / 10))}><Minus size={14} /></button>
      <output aria-label="source zoom">{Math.round(zoom * 100)}%</output>
      <button className="icon-button" aria-label="Zoom in source" title="Zoom in" disabled={zoom >= 3} onClick={() => changeZoom(Math.min(3, Math.round((zoom + .1) * 10) / 10))}><Plus size={14} /></button>
      <button className="icon-button" aria-label="Fit source to width" title="Fit to width" aria-pressed={fit} onClick={() => changeZoom(1, true)}><Maximize2 size={14} /></button>
      <button className="icon-button" aria-label="Reset source view" title="Reset zoom and position" onClick={() => changeZoom(1, false, true)}><RotateCcw size={14} /></button>
      <button className="icon-button" aria-label="Hand tool for source" title={handEnabled ? 'Turn off drag to move' : 'Turn on drag to move'} aria-pressed={handEnabled} onClick={onToggleHand}><Hand size={14} /></button>
    </div>
    <div className="maintenance-source-caption"><FileText /><span>{human(document.kind)} · {document.name}</span>{citation && <strong>Page {citation.page}</strong>}</div>
    {citation?.quote && <blockquote className="maintenance-citation-quote"><strong>Cited source · page {citation.page}</strong><p>{citation.quote}</p></blockquote>}
    <div className={`maintenance-source-scroll source-scroll${handEnabled ? ' document-pan-enabled' : ''}${isPanning ? ' document-is-panning' : ''}`}
      ref={scroller} role="region" tabIndex={0} aria-label="Scroll source document" {...panHandlers} onScroll={saveScroll}>
      {view === 'text' ? <pre className="maintenance-source-text" style={{ fontSize: `${11 * zoom}px`, width: fit ? '100%' : `${Math.max(100, zoom * 100)}%` }}>{document.text || 'Extracted text is unavailable for this source.'}</pre>
        : !document.original_available ? <div className="maintenance-source-unavailable"><FileText /><p>The original PDF is unavailable for this source.</p><button className="button" onClick={onShowText}>Read extracted text</button></div>
          : pdfError ? <div className="maintenance-source-unavailable" role="alert"><p>{pdfError}</p><button className="button" onClick={() => setPdfRetry(value => value + 1)}>Retry original PDF</button><button className="button subtle" onClick={onShowText}>Read extracted text</button></div>
            : pdf ? <Suspense fallback={<div className="maintenance-source-unavailable" role="status">Loading original PDF…</div>}><OriginalDocument data={pdf} name={document.name} zoom={zoom} fit={fit} targetPage={citation?.page}
              onReady={restorePosition} onError={() => { ready.current = false; setPdfError('The original PDF could not be displayed. Retry it or read the extracted text.'); }} /></Suspense>
              : <div className="maintenance-source-unavailable" role="status"><RefreshCw /><p>{pdfLoading ? 'Loading original PDF…' : 'Opening source…'}</p></div>}
    </div>
    <small className="maintenance-source-reading-hint">{handEnabled ? 'Drag to move · Scroll to read' : 'Select text · Scroll to read'}</small>
  </>;
}
