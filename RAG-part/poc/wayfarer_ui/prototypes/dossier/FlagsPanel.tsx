import { useEffect, useMemo, useState } from 'react';
import { ArrowRight, Check, CircleX, ClipboardCheck, FileText, Flag, FlaskConical, Inbox } from 'lucide-react';
import { FLAG_CATEGORY_LABELS, FLAG_STATUS_LABELS } from './engineeringData';
import { DOCUMENT_NAMES } from './Documents';
import type { AIFlag, FlagsPanelProps, FlagStatus } from './types';

type Filter = 'all' | 'open' | 'in_review' | 'resolved';
const filters: { id: Filter; label: string }[] = [
  { id: 'all', label: 'All' }, { id: 'open', label: 'Open' },
  { id: 'in_review', label: 'In review' }, { id: 'resolved', label: 'Resolved' },
];
const originalLabels = { ready: 'Ready to review', difference: 'Check differences', hold: 'On hold' };
const money = (amount: number | null) => amount === null ? 'Unavailable' : `S$${amount.toFixed(2)}`;
const date = (value: string) => new Intl.DateTimeFormat('en-SG', {
  day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Singapore',
}).format(new Date(value));
const matches = (flag: AIFlag, filter: Filter) => filter === 'all' || (filter === 'resolved'
  ? flag.status === 'confirmed' || flag.status === 'dismissed'
  : flag.status === filter);

export function FlagsPanel({ flags, onUpdateFlag }: FlagsPanelProps) {
  const [filter, setFilter] = useState<Filter>('all');
  const [selectedId, setSelectedId] = useState(flags[0]?.id || '');
  const [resolution, setResolution] = useState('');
  const [validation, setValidation] = useState('');
  const visible = useMemo(() => flags.filter(flag => matches(flag, filter)), [flags, filter]);
  const selected = visible.find(flag => flag.id === selectedId) || visible[0] || null;
  const resolved = selected?.status === 'confirmed' || selected?.status === 'dismissed';

  useEffect(() => {
    setResolution(selected?.resolution || '');
    setValidation('');
  }, [selected?.id, selected?.resolution]);

  function changeFilter(next: Filter) {
    setFilter(next);
    setSelectedId(flags.find(flag => matches(flag, next))?.id || '');
  }

  function resolve(status: Extract<FlagStatus, 'confirmed' | 'dismissed'>) {
    if (!selected || resolved) return;
    const note = resolution.trim();
    if (!note) { setValidation('Add a resolution note before confirming or dismissing this report.'); return; }
    onUpdateFlag(selected.id, { status, resolution: note });
    setValidation('');
  }

  return <section className="fp-panel" aria-label="Officer AI reports">
    <header className="fp-header"><div><span className="fp-eyebrow">Reports for engineer review</span><h2>Flagged to check</h2><p>Review what the officer reported against the frozen source summary.</p></div><span className="fp-badge">{flags.length} reports</span></header>
    <div className="fp-filters" role="group" aria-label="Filter AI reports">
      {filters.map(item => <button className="fp-filter" type="button" key={item.id} aria-pressed={filter === item.id} onClick={() => changeFilter(item.id)}>
        {item.label}<span>{flags.filter(flag => matches(flag, item.id)).length}</span>
      </button>)}
    </div>
    <div className="fp-layout">
      <div className="fp-list" aria-label="Flag reports">
        {visible.length ? visible.map(flag => <button className="fp-flag" type="button" key={flag.id} aria-pressed={selected?.id === flag.id} onClick={() => setSelectedId(flag.id)}>
          <div className="fp-flag-heading"><strong>{flag.claimId}</strong><span className="fp-status" data-status={flag.status}>{FLAG_STATUS_LABELS[flag.status]}</span></div>
          <span className="fp-category">{FLAG_CATEGORY_LABELS[flag.category]}</span>
          <span className="fp-list-note">{flag.note}</span>
          <span className="fp-list-meta">Revision {flag.claimRevision} · {date(flag.createdAt)} SGT</span>
        </button>) : <div className="fp-empty"><Inbox size={24} aria-hidden="true" /><h3>No {filter === 'resolved' ? 'resolved' : filter === 'all' ? '' : filter === 'in_review' ? 'in-review' : 'open'} reports</h3><p>Reports matching this filter will appear here.</p></div>}
      </div>

      {selected ? <article className="fp-detail" aria-label={`Report for ${selected.claimId}`}>
        <header className="fp-detail-header"><div><span className="fp-eyebrow">{selected.id}</span><h3><Flag size={18} aria-hidden="true" />{FLAG_CATEGORY_LABELS[selected.category]}</h3></div><span className="fp-status" data-status={selected.status}>{FLAG_STATUS_LABELS[selected.status]}</span></header>
        <dl className="fp-meta"><div><dt>Claim / revision at report</dt><dd>{selected.claimId} · Revision {selected.claimRevision}</dd></div><div><dt>Original AI classification</dt><dd>{originalLabels[selected.originalStatus]}</dd></div><div><dt>Reported at</dt><dd>{date(selected.createdAt)} SGT</dd></div><div><dt>Document view</dt><dd>{DOCUMENT_NAMES[selected.document]}</dd></div></dl>
        <div className="fp-amounts"><div><span>Claimed at report</span><strong>{money(selected.claimed)}</strong></div><div><span>Calculated at report</span><strong>{money(selected.calculated)}</strong></div></div>

        <section className="fp-note"><h4>Officer’s report</h4><p>{selected.note}</p></section>
        <section className="fp-source"><h4><FileText size={15} aria-hidden="true" />Minimized source summary</h4><p>{selected.sourceSummary}</p><small>The original classification and claim values are preserved. A report does not establish that the AI was wrong.</small></section>

        {!resolved ? <section className="fp-resolution">
          <div className="fp-actions">{selected.status === 'open' && <button className="fp-button" type="button" onClick={() => onUpdateFlag(selected.id, { status: 'in_review' })}><ClipboardCheck size={15} aria-hidden="true" />Start review<ArrowRight size={14} aria-hidden="true" /></button>}</div>
          <label className="fp-field" htmlFor={`fp-resolution-${selected.id}`}>Resolution note<textarea id={`fp-resolution-${selected.id}`} className="fp-textarea" value={resolution} onChange={event => { setResolution(event.target.value); setValidation(''); }} maxLength={1200} rows={4} placeholder="What did you verify, and why is this report confirmed or dismissed?" aria-describedby={validation ? `fp-validation-${selected.id}` : `fp-resolution-help-${selected.id}`} /></label>
          <p className="fp-help" id={`fp-resolution-help-${selected.id}`}>A note is required to confirm an error or dismiss this report.</p>
          {validation && <p className="fp-error" id={`fp-validation-${selected.id}`} role="alert">{validation}</p>}
          <div className="fp-actions"><button className="fp-button fp-button-primary" type="button" disabled={!resolution.trim()} onClick={() => resolve('confirmed')}><Check size={15} aria-hidden="true" />Confirm error</button><button className="fp-button fp-button-quiet" type="button" disabled={!resolution.trim()} onClick={() => resolve('dismissed')}><CircleX size={15} aria-hidden="true" />Dismiss report</button></div>
        </section> : <section className="fp-resolution"><h4>Engineer’s resolution</h4><p>{selected.resolution}</p><div className="fp-notice"><Check size={15} aria-hidden="true" /><span>{selected.status === 'confirmed' ? 'Report confirmed by the example reviewer. Finance amounts and approval have not changed.' : 'Report dismissed with its review note. The original report and claim snapshot remain visible.'}</span></div></section>}

        {selected.status === 'confirmed' && <section className="fp-queue"><h4>Evaluation follow-up</h4><p>Queue a candidate for separate labeling and evaluation review. This does not change evaluation scores or add anything to training.</p><button className="fp-button" type="button" disabled={selected.queuedForEvaluation} onClick={() => {
          if (!selected.queuedForEvaluation) onUpdateFlag(selected.id, { queuedForEvaluation: true });
        }}><FlaskConical size={15} aria-hidden="true" />{selected.queuedForEvaluation ? 'Queued for evaluation review' : 'Queue for evaluation'}</button>{selected.queuedForEvaluation && <p className="fp-notice" role="status">A candidate is queued once. It still needs an independent label and review.</p>}</section>}
        <p className="fp-boundary">This engineer workspace reviews AI reports. It cannot change claim amounts or record Finance approval.</p>
      </article> : <div className="fp-detail fp-empty"><Flag size={25} aria-hidden="true" /><h3>Select a report to review</h3><p>Its original classification, officer note and minimized source context appear here.</p></div>}
    </div>
  </section>;
}

export default FlagsPanel;
