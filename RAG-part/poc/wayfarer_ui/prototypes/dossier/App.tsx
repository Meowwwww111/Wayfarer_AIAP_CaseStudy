import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { ArrowLeft, ArrowRight, Check, ChevronLeft, ChevronRight, CircleAlert, FileText, Flag, LockKeyhole, Moon, Search, Sun, X } from 'lucide-react';
import { createExampleClaims } from './fixtures';
import { DOCUMENT_NAMES, DOCUMENT_ORDER, IllustrativeDocument } from './Documents';
import EngineeringWorkspace from './EngineeringWorkspace';
import { WorkspaceSwitcher } from './WorkspaceSwitcher';
import { createExampleFlags, createExampleEngineeringEvents, FLAG_CATEGORY_LABELS } from './engineeringData';
import type { AIFlag, ClaimStatus, DocumentId, ExampleClaim, ExampleDecision, FlagCategory, FlagUpdate, WorkspaceRole } from './types';

const CLAIMS = createExampleClaims();
const money = (value: number | null) => value === null ? '—' : 'S$' + value.toLocaleString('en-SG', { maximumFractionDigits: 2 });
const statusNames = { ready: 'Ready to review', difference: 'Check differences', hold: 'On hold', approved: 'Approved', returned: 'Returned' };
const received = (value: string) => new Intl.DateTimeFormat('en-SG', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Singapore', hour12: false }).format(new Date(value));
type Filter = 'all' | ClaimStatus;
type ListKind = 'pending' | 'reviewed';
type DialogMode = 'approve' | 'return' | 'calculation' | 'flag' | null;

function Status({ status }: { status: keyof typeof statusNames }) {
  return <span className={`status-pill status-${status}`}>{status === 'ready' || status === 'approved' ? <Check size={12} /> : status === 'hold' ? <LockKeyhole size={12} /> : <CircleAlert size={12} />}{statusNames[status]}</span>;
}

export default function App() {
  const [workspace, setWorkspace] = useState<WorkspaceRole>('finance');
  const [engineeringHomeVersion, setEngineeringHomeVersion] = useState(0);
  const [flags, setFlags] = useState<AIFlag[]>(() => createExampleFlags(CLAIMS));
  const [engineeringEvents, setEngineeringEvents] = useState(() => createExampleEngineeringEvents());
  const [screen, setScreen] = useState<'inbox' | 'review'>('inbox');
  const [listKind, setListKind] = useState<ListKind>('pending');
  const [filter, setFilter] = useState<Filter>('all');
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState('oldest');
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(10);
  const [selectedId, setSelectedId] = useState('C-1042');
  const [documentId, setDocumentId] = useState<DocumentId>('claim');
  const [direction, setDirection] = useState<'forward' | 'backward'>('forward');
  const [documentVersion, setDocumentVersion] = useState(0);
  const [highlight, setHighlight] = useState('');
  const [decisions, setDecisions] = useState<Record<string, ExampleDecision>>({});
  const [theme, setTheme] = useState<'light' | 'dark'>(() => matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  const [notice, setNotice] = useState('');
  const [dialogMode, setDialogMode] = useState<DialogMode>(null);
  const [target, setTarget] = useState<ExampleClaim | null>(null);
  const [consent, setConsent] = useState(false);
  const [reason, setReason] = useState('');
  const [flagCategory, setFlagCategory] = useState<FlagCategory | ''>('');
  const [flagNote, setFlagNote] = useState('');
  const [flagDocument, setFlagDocument] = useState<DocumentId>('claim');
  const reviewOrder = useRef<string[]>([]);
  const queueTable = useRef<HTMLDivElement>(null);
  const documentScroll = useRef<HTMLDivElement>(null);
  const claimHeading = useRef<HTMLHeadingElement>(null);
  const dialogLauncher = useRef<HTMLElement | null>(null);
  const pending = useMemo(() => CLAIMS.filter(claim => !decisions[claim.id]), [decisions]);
  const reviewed = useMemo(() => CLAIMS.filter(claim => decisions[claim.id]), [decisions]);
  const claim = CLAIMS.find(item => item.id === selectedId)!;
  const disposition = decisions[claim.id];

  const orderedQueue = useMemo(() => {
    const records = (listKind === 'pending' ? pending : reviewed).filter(item =>
      listKind === 'reviewed' || filter === 'all' || item.status === filter
    );
    return records.sort((a, b) => sort === 'amount' ? b.claimed - a.claimed || a.id.localeCompare(b.id) : sort === 'newest' ? Date.parse(b.receivedAt) - Date.parse(a.receivedAt) : Date.parse(a.receivedAt) - Date.parse(b.receivedAt));
  }, [sort, filter, listKind, pending, reviewed]);
  const filtered = useMemo(() => {
    const search = query.trim().toLowerCase();
    return orderedQueue.filter(item => !search || [item.id, item.destination, item.guide, item.tourCode].some(value => value.toLowerCase().includes(search)));
  }, [orderedQueue, query]);
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const actualPage = Math.min(page, pageCount - 1);
  const rows = filtered.slice(actualPage * pageSize, (actualPage + 1) * pageSize);

  useLayoutEffect(() => {
    if (workspace !== 'finance' || screen !== 'inbox' || !queueTable.current) return;
    const node = queueTable.current;
    const measure = () => {
      const style = getComputedStyle(node);
      const row = parseFloat(style.getPropertyValue('--queue-row-height')) || 44;
      const header = parseFloat(style.getPropertyValue('--queue-header-height')) || 36;
      setPageSize(Math.max(1, Math.floor((node.clientHeight - header - 2) / row)));
    };
    const observer = new ResizeObserver(measure);
    observer.observe(node); measure();
    return () => observer.disconnect();
  }, [screen, workspace]);

  useLayoutEffect(() => {
    const node = documentScroll.current;
    if (!node || workspace !== 'finance' || screen !== 'review') return;
    const source = highlight ? node.querySelector<HTMLElement>(`[data-source="${highlight}"]`) : null;
    const top = source ? source.getBoundingClientRect().top - node.getBoundingClientRect().top + node.scrollTop - 28 : 0;
    node.scrollTo({ top, behavior: 'instant' });
  }, [documentId, documentVersion, selectedId, highlight, screen, workspace]);

  useEffect(() => { document.documentElement.style.colorScheme = theme; }, [theme]);

  function resetDocument() {
    setDocumentId('claim'); setHighlight(''); setDirection('forward'); setDocumentVersion(value => value + 1);
  }
  function openClaim(item: ExampleClaim) {
    reviewOrder.current = orderedQueue.map(value => value.id);
    setSelectedId(item.id); resetDocument(); setNotice(''); setScreen('review');
  }
  function openList(kind: ListKind) {
    setListKind(kind); setScreen('inbox'); setQuery(''); setPage(0); setNotice('');
  }
  function navigateDocument(step: -1 | 1) {
    const index = DOCUMENT_ORDER.indexOf(documentId);
    setDocumentId(DOCUMENT_ORDER[(index + step + DOCUMENT_ORDER.length) % DOCUMENT_ORDER.length]);
    setDirection(step === 1 ? 'forward' : 'backward'); setHighlight(''); setDocumentVersion(value => value + 1);
  }
  function showSource(id: DocumentId, field: string) {
    setDirection('forward'); setDocumentId(id); setHighlight(field); setDocumentVersion(value => value + 1);
  }
  function navigateClaim(step: -1 | 1) {
    const order = reviewOrder.current.filter(id => listKind === 'reviewed' || !decisions[id]);
    if (!order.length) return;
    const index = order.indexOf(selectedId);
    setSelectedId(order[(index + step + order.length) % order.length]); resetDocument(); setNotice('');
  }
  function closeDialog() {
    setDialogMode(null); setConsent(false); setReason(''); setTarget(null); setFlagCategory(''); setFlagNote('');
  }
  function openDialog(mode: Exclude<DialogMode, null>) {
    if (workspace !== 'finance') return;
    if ((mode === 'approve' || mode === 'return') && (disposition || mode === 'approve' && claim.calculated === null)) return;
    dialogLauncher.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setTarget({ ...claim }); setConsent(false); setReason(''); setFlagCategory(''); setFlagNote(''); setFlagDocument(documentId); setDialogMode(mode);
  }
  function recordDecision(outcome: ExampleDecision['outcome']) {
    if (workspace !== 'finance' || !target || decisions[target.id] || (outcome === 'approved' && (!consent || target.calculated === null)) || (outcome === 'returned' && !reason.trim())) return;
    const updated = { ...decisions, [target.id]: { outcome, amount: outcome === 'approved' ? target.calculated : null, reason: outcome === 'returned' ? reason.trim() : '', revision: target.revision } };
    setDecisions(updated);
    const order = reviewOrder.current;
    const index = order.indexOf(target.id);
    const ordered = [...order.slice(index + 1), ...order.slice(0, index + 1)];
    const nextId = ordered.find(id => !updated[id]);
    const message = target.id + (outcome === 'approved' ? ` approved for ${money(target.calculated)}.` : ' returned for clarification.');
    closeDialog();
    if (nextId) { setSelectedId(nextId); resetDocument(); setNotice(message); }
    else { setScreen('inbox'); setNotice(message + ' End of this review queue.'); }
  }

  function addEngineeringEvent(title: string, detail: string, unread: boolean) {
    setEngineeringEvents(current => [{ id: crypto.randomUUID(), at: new Date().toISOString(), title, detail, unread }, ...current]);
  }
  function switchWorkspace(role: WorkspaceRole) {
    closeDialog(); setWorkspace(role); setNotice('');
    if (role === 'engineer') setEngineeringHomeVersion(version => version + 1);
  }
  function submitFlag() {
    if (workspace !== 'finance' || !target || !flagCategory || !flagNote.trim()) return;
    const existing = flags.find(item => item.claimId === target.id && item.claimRevision === target.revision && (item.status === 'open' || item.status === 'in_review'));
    if (existing) { closeDialog(); setNotice(`${existing.id} is already awaiting engineer review.`); return; }
    const sequence = Math.max(100, ...flags.map(item => Number(item.id.replace(/\D/g, '')) || 0)) + 1;
    const id = `FL-${String(sequence).padStart(4, '0')}`;
    const sourceSummary = flagDocument === 'flight' ? `Scheduled departure ${target.scheduled} SGT; actual departure ${target.actual} SGT.` : flagDocument === 'passengers' ? target.guests === null ? 'Passenger list missing; group size not verified.' : `Aggregate passenger count: ${target.guests}.` : `Claimed ${money(target.claimed)}; calculated ${money(target.calculated)}.`;
    setFlags(current => [{ id, claimId: target.id, claimRevision: target.revision, originalStatus: target.status, category: flagCategory, note: flagNote.trim(), document: flagDocument, sourceSummary, claimed: target.claimed, calculated: target.calculated, createdAt: new Date().toISOString(), status: 'open', resolution: '', queuedForEvaluation: false }, ...current]);
    addEngineeringEvent('Finance submitted a flag', `${id} · ${target.id} · revision ${target.revision}`, true);
    closeDialog(); setNotice(`${id} logged for AI Engineer review.`);
  }
  function updateFlag(id: string, update: FlagUpdate) {
    if (workspace !== 'engineer') return;
    const item = flags.find(flag => flag.id === id);
    if (!item) return;
    let patch: FlagUpdate;
    let title: string;
    if (update.queuedForEvaluation === true) {
      if (item.status !== 'confirmed' || item.queuedForEvaluation || update.status) return;
      patch = { queuedForEvaluation: true }; title = 'Confirmed flag queued for evaluation';
    } else if (update.status === 'in_review') {
      if (item.status !== 'open') return;
      patch = { status: 'in_review' }; title = 'Engineer started reviewing a flag';
    } else if (update.status === 'confirmed' || update.status === 'dismissed') {
      if (!['open', 'in_review'].includes(item.status) || !update.resolution?.trim()) return;
      patch = { status: update.status, resolution: update.resolution.trim() }; title = update.status === 'confirmed' ? 'Engineer confirmed an AI error' : 'Engineer dismissed a flag';
    } else return;
    setFlags(current => current.map(flag => flag.id === id ? { ...flag, ...patch } : flag));
    addEngineeringEvent(title, `${id} · ${item.claimId} · revision ${item.claimRevision}`, false);
  }

  const delta = claim.calculated === null ? null : claim.calculated - claim.claimed;
  const order = reviewOrder.current.filter(id => listKind === 'reviewed' || !decisions[id]);
  const position = order.indexOf(claim.id);
  const status = disposition?.outcome || claim.status;
  const activeFlag = flags.find(item => item.claimId === claim.id && item.claimRevision === claim.revision && (item.status === 'open' || item.status === 'in_review'));

  return <div className="dossier-app" data-theme={theme}>
    <header className="topbar">
      <button className="brand" onClick={() => workspace === 'finance' ? openList('pending') : setEngineeringHomeVersion(version => version + 1)} aria-label={workspace === 'finance' ? 'Wayfarer claims home' : 'Wayfarer AI Engineer home'}>wayfarer.</button>
      <span className="prototype-label">Prototype · example data</span>
      <nav className="workspace-nav" aria-label={workspace === 'finance' ? 'Claims navigation' : 'Engineering navigation'}>
        {workspace === 'finance' ? <>
        <button aria-current={listKind === 'pending' ? 'page' : undefined} onClick={() => openList('pending')}>To review <span className="numeric">{pending.length}</span></button>
        <button aria-current={listKind === 'reviewed' ? 'page' : undefined} onClick={() => openList('reviewed')}>Reviewed <span className="numeric">{reviewed.length}</span></button>
        </> : <button aria-current="page" onClick={() => setEngineeringHomeVersion(version => version + 1)}>Overview</button>}
      </nav>
      <div className="topbar-actions"><button className="icon-button" aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`} onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}>{theme === 'light' ? <Moon size={17} /> : <Sun size={17} />}</button><WorkspaceSwitcher value={workspace} onChange={switchWorkspace} theme={theme} /></div>
    </header>

    {workspace === 'engineer' ? <EngineeringWorkspace claims={CLAIMS} flags={flags} onUpdateFlag={updateFlag} events={engineeringEvents} onMarkEventsRead={() => setEngineeringEvents(current => current.map(event => ({ ...event, unread: false })))} homeVersion={engineeringHomeVersion} /> : screen === 'inbox' ? <main className="inbox-view">
      <div className="inbox-heading"><h1>{listKind === 'pending' ? 'Claims' : 'Reviewed claims'}</h1><span className="muted">{listKind === 'pending' ? `${pending.length} awaiting review` : `${reviewed.length} decisions`}</span></div>
      <div className="inbox-tools">
        <label className="search-field"><Search size={16} /><input aria-label="Search claims" placeholder="Search claim, tour or guide" value={query} onChange={event => { setQuery(event.target.value); setPage(0); }} /></label>
        {listKind === 'pending' && <div className="status-filters" aria-label="Filter claims">{(['all', 'ready', 'difference', 'hold'] as Filter[]).map(value => <button key={value} aria-pressed={filter === value} onClick={() => { setFilter(value); setPage(0); }}>{value === 'all' ? 'All' : statusNames[value]} <span className="numeric">{value === 'all' ? pending.length : pending.filter(item => item.status === value).length}</span></button>)}</div>}
        <label className="sort-field"><span className="sr-only">Sort claims</span><select aria-label="Sort claims" value={sort} onChange={event => { setSort(event.target.value); setPage(0); }}><option value="oldest">Oldest first</option><option value="newest">Newest first</option><option value="amount">Highest amount</option></select></label>
      </div>
      <div className="notice" role="status" aria-live="polite">{notice}</div>
      <div className="queue-table" ref={queueTable} role="table" aria-label="Claims queue" aria-rowcount={filtered.length + 1} aria-colcount={7}>
        <div className="queue-header" role="row"><span className="cell-claim" role="columnheader">Claim / guide</span><span className="cell-tour" role="columnheader">Tour</span><span className="cell-received" role="columnheader">Received · SGT</span><span className="cell-claimed" role="columnheader">Claimed</span><span className="cell-calculated" role="columnheader">{listKind === 'reviewed' ? 'Approved' : 'Calculated'}</span><span className="cell-status" role="columnheader">Status</span><span className="cell-action" role="columnheader"><span className="sr-only">Open</span></span></div>
        {rows.map((item, index) => <div className="queue-row" role="row" aria-rowindex={actualPage * pageSize + index + 2} key={item.id}>
          <div className="queue-cell cell-claim" role="cell"><button className="claim-link" aria-label={`Review ${item.id}`} onClick={() => openClaim(item)}>{item.id}</button><span className="muted guide-id">{item.guide}</span></div>
          <div className="queue-cell cell-tour" role="cell"><span>{item.destination}</span><span className="muted tour-code">{item.tourCode}</span></div>
          <div className="queue-cell cell-received muted" role="cell">{received(item.receivedAt)}</div>
          <div className="queue-cell cell-claimed numeric" role="cell">{money(item.claimed)}</div>
          <div className="queue-cell cell-calculated numeric" role="cell">{money(listKind === 'pending' ? item.calculated : decisions[item.id]?.amount ?? null)}</div>
          <div className="queue-cell cell-status" role="cell"><Status status={decisions[item.id]?.outcome || item.status} /></div>
          <div className="queue-cell cell-action" role="cell"><button className="icon-button" aria-label={`Open ${item.id}`} onClick={() => openClaim(item)}><ChevronRight size={16} /></button></div>
        </div>)}
        {!rows.length && <div className="empty-state"><FileText size={22} /><h2>No claims in this view</h2><p className="muted">{query ? 'Try a different claim, tour or guide.' : listKind === 'reviewed' ? 'Your decisions will appear here.' : 'Choose another status to continue.'}</p></div>}
      </div>
      <footer className="queue-footer"><span className="muted numeric">{filtered.length ? `${actualPage * pageSize + 1}–${Math.min((actualPage + 1) * pageSize, filtered.length)}` : '0'} of {filtered.length}</span><div className="pagination"><button className="icon-button" aria-label="Previous page" disabled={actualPage === 0} onClick={() => setPage(actualPage - 1)}><ChevronLeft size={16} /></button><label><span className="sr-only">Page</span><select aria-label="Page" value={actualPage} onChange={event => setPage(Number(event.target.value))}>{Array.from({ length: pageCount }, (_, index) => <option key={index} value={index}>Page {index + 1} of {pageCount}</option>)}</select></label><button className="icon-button" aria-label="Next page" disabled={actualPage + 1 >= pageCount} onClick={() => setPage(actualPage + 1)}><ChevronRight size={16} /></button></div></footer>
    </main> : <main className="review-view">
      <div className="review-heading"><button className="button subtle back-to-claims" onClick={() => { setScreen('inbox'); setNotice(''); }}><ArrowLeft size={15} /><span>Claims</span></button><div className="claim-heading"><h1 ref={claimHeading}>{claim.id}</h1><span className="muted">{claim.destination} · {claim.guide} · revision {claim.revision}</span></div><Status status={status} /><div className="claim-navigation"><span className="muted numeric">{Math.max(position + 1, 1)} / {order.length}</span><button className="icon-button" aria-label="Previous claim" disabled={order.length < 2} onClick={() => navigateClaim(-1)}><ChevronLeft size={16} /></button><button className="icon-button" aria-label="Next claim" disabled={order.length < 2} onClick={() => navigateClaim(1)}><ChevronRight size={16} /></button></div></div>
      <div className="review-content">
        <section className="document-pane" aria-label="Claim documents">
          <div className="document-toolbar"><div className="document-tabs" aria-label="Source documents">{DOCUMENT_ORDER.map(id => <button key={id} aria-pressed={id === documentId} onClick={() => { setDirection(DOCUMENT_ORDER.indexOf(id) > DOCUMENT_ORDER.indexOf(documentId) ? 'forward' : 'backward'); setDocumentId(id); setHighlight(''); setDocumentVersion(value => value + 1); }}>{DOCUMENT_NAMES[id]}</button>)}</div><span className="document-name muted numeric">{DOCUMENT_ORDER.indexOf(documentId) + 1} / {DOCUMENT_ORDER.length}</span></div>
          <div className="document-viewport" onKeyDown={event => { if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') { event.preventDefault(); navigateDocument(event.key === 'ArrowLeft' ? -1 : 1); } }}>
            <div id="dossier-document-preview" className="document-scroll" ref={documentScroll} role="region" aria-label="Document preview" tabIndex={0}>
              <div key={`${claim.id}-${documentId}-${documentVersion}`} className={`document-slide ${direction}`}><article className="document-paper"><IllustrativeDocument claim={claim} document={documentId} highlight={highlight} /></article></div>
            </div>
            <button className="document-edge previous" aria-label="Previous document" aria-controls="dossier-document-preview" aria-keyshortcuts="ArrowLeft" onClick={() => navigateDocument(-1)}><span className="document-edge-icon" aria-hidden="true"><ChevronLeft size={20} /></span></button><button className="document-edge next" aria-label="Next document" aria-controls="dossier-document-preview" aria-keyshortcuts="ArrowRight" onClick={() => navigateDocument(1)}><span className="document-edge-icon" aria-hidden="true"><ChevronRight size={20} /></span></button>
          </div>
          <div className="document-footer"><span className="muted">{documentId === 'claim' ? 'claim-form' : documentId === 'flight' ? 'flight-manifest' : 'passenger-summary'}-{claim.id}.pdf</span><span className="muted">Illustrative document</span></div>
        </section>
        <aside className="review-summary" aria-label="Claim comparison">
          <div className="amount-summary numeric"><div><span className="muted">Claimed</span><strong className="amount-value">{money(claim.claimed)}</strong></div><div><span className="muted">Calculated</span><strong className="amount-value">{money(claim.calculated)}</strong></div><div><span className="muted">Difference</span><strong className="amount-value">{delta === null ? '—' : (delta < 0 ? '−' : delta > 0 ? '+' : '') + money(Math.abs(delta))}</strong></div></div>
          <p className="delta-label muted">Calculated − claimed</p>
          <div className={`review-issue issue-${claim.status}`}>
            <strong>{claim.status === 'difference' ? 'Midnight allowance differs' : claim.status === 'hold' ? 'Passenger list missing' : 'Required checks complete'}</strong>
            <p>{claim.status === 'difference' ? 'The claim includes S$60. Scheduled departure is 23:55; the example policy calculates no midnight extra.' : claim.status === 'hold' ? 'The group-size check is incomplete. Approval is unavailable until the source is received.' : 'The claimed and calculated amounts match. Personal approval is still required.'}</p>
            <div className="issue-actions"><button className="evidence-link" onClick={() => showSource(claim.status === 'hold' ? 'passengers' : 'flight', claim.status === 'hold' ? 'guests' : 'scheduled')}>{claim.status === 'hold' ? 'View missing document' : 'View source'}<ArrowRight size={13} /></button><button className="flag-action" disabled={!!activeFlag} onClick={() => openDialog('flag')}><Flag size={13} />{activeFlag ? 'Flag submitted' : 'Flag to Check'}</button></div>
          </div>
          <dl className="detail-grid"><div className="detail-row"><dt>Tour duration</dt><dd>{claim.days} days</dd></div><div className="detail-row"><dt>Daily allowance</dt><dd>{money(claim.rate)}</dd></div><div className="detail-row"><dt>Scheduled departure</dt><dd>{claim.scheduled} SGT</dd></div><div className="detail-row"><dt>Passenger count</dt><dd>{claim.guests ?? 'Missing'}</dd></div></dl>
          <button className="calculation-trigger" onClick={() => openDialog('calculation')}>Calculation & evidence details<ChevronRight size={14} /></button>
          <div className="notice review-notice" role="status" aria-live="polite">{notice}</div>
        </aside>
      </div>
      <footer className="decision-footer"><div className="decision-context"><strong>{disposition ? statusNames[disposition.outcome] : claim.calculated === null ? 'Approval on hold' : `Approve ${money(claim.calculated)}`}</strong><span className="muted">{disposition ? disposition.outcome === 'approved' ? `Revision ${disposition.revision} · approved ${money(disposition.amount)}` : disposition.reason : `Revision ${claim.revision} · ${claim.guests === null ? 2 : 3} of 3 documents available`}</span></div><div className="decision-actions">{disposition ? <button className="button primary" onClick={() => navigateClaim(1)}>Next claim<ArrowRight size={15} /></button> : <><button className="button" onClick={() => openDialog('return')}>Return claim</button><button className="button primary" disabled={claim.calculated === null} onClick={() => openDialog('approve')}>{claim.calculated === null ? <><LockKeyhole size={14} />Approval on hold</> : <>Approve {money(claim.calculated)}<ArrowRight size={15} /></>}</button></>}</div></footer>
    </main>}

    <Dialog.Root open={dialogMode !== null} onOpenChange={open => { if (!open) closeDialog(); }}>
      <Dialog.Portal><Dialog.Overlay className="dialog-overlay" /><Dialog.Content className="dialog-content" data-theme={theme} onCloseAutoFocus={event => { event.preventDefault(); if (dialogLauncher.current?.isConnected) dialogLauncher.current.focus(); }}>
        <Dialog.Close className="icon-button dialog-close" aria-label="Close dialog"><X size={17} /></Dialog.Close>
        <Dialog.Title>{dialogMode === 'approve' ? 'Approve claim' : dialogMode === 'return' ? 'Return claim' : dialogMode === 'flag' ? 'Flag to Check' : 'Calculation & evidence'}</Dialog.Title>
        <Dialog.Description>{target?.id} · {target?.destination} · revision {target?.revision}</Dialog.Description>
        {target && dialogMode === 'approve' && <><div className="approval-amount"><span className="muted">Amount to approve</span><strong className="numeric">{money(target.calculated)}</strong></div><p className="muted">{target.claimed !== target.calculated ? `Original claimed amount: ${money(target.claimed)}. You are approving the calculated amount above.` : 'Approval applies to the displayed documents and calculation.'}</p><label className="consent-field"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} /><span>I reviewed this claim and its evidence, and personally approve {money(target.calculated)}.</span></label><p className="dialog-footnote muted">Prototype decision using example data.</p><div className="dialog-actions"><button className="button" onClick={closeDialog}>Cancel</button><button className="button primary" disabled={!consent} onClick={() => recordDecision('approved')}>Approve & next<ArrowRight size={15} /></button></div></>}
        {target && dialogMode === 'return' && <><label className="reason-field">Reason for return<select aria-label="Reason for return" value={reason} onChange={event => setReason(event.target.value)}><option value="">Select a reason</option><option>Missing supporting document</option><option>Claimed amount needs clarification</option><option>Source evidence needs clarification</option></select></label><p className="dialog-footnote muted">Prototype decision using example data.</p><div className="dialog-actions"><button className="button" onClick={closeDialog}>Cancel</button><button className="button primary" disabled={!reason.trim()} onClick={() => recordDecision('returned')}>Return & next<ArrowRight size={15} /></button></div></>}
        {target && dialogMode === 'flag' && <><div className="flag-assessment"><span className="muted">Original AI assessment</span><Status status={target.status} /></div><label className="flag-type-field">Issue type<select value={flagCategory} onChange={event => setFlagCategory(event.target.value as FlagCategory | '')}><option value="">Select an issue</option>{Object.entries(FLAG_CATEGORY_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label><label className="flag-note-field">Details<textarea rows={4} maxLength={1000} value={flagNote} onChange={event => setFlagNote(event.target.value)} placeholder="Describe the issue and the evidence to check." /></label><p className="dialog-footnote muted">Omit personal identifiers. The flag records this revision and source; your Finance decision remains separate.</p><div className="dialog-actions"><button className="button" onClick={closeDialog}>Cancel</button><button className="button primary" disabled={!flagCategory || !flagNote.trim()} onClick={submitFlag}>Submit flag<Flag size={14} /></button></div></>}
        {target && dialogMode === 'calculation' && <><dl className="calculation-details"><div><dt>Daily allowance</dt><dd>{target.days} × {money(target.rate)} = {money(target.days * target.rate)}</dd></div><div><dt>Midnight extra</dt><dd>{target.calculated === null ? 'Pending final calculation' : 'S$0'}</dd></div><div><dt>Passenger count</dt><dd>{target.guests ?? 'Missing supporting list'}</dd></div><div><dt>Calculated total</dt><dd>{money(target.calculated)}</dd></div></dl><p className="muted">Example rule: midnight allowance uses scheduled departure at or after 00:00 and before 06:00. Rates and documents in this prototype are illustrative.</p><div className="dialog-actions"><button className="button" onClick={closeDialog}>Close</button></div></>}
      </Dialog.Content></Dialog.Portal>
    </Dialog.Root>
  </div>;
}
