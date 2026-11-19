import { useEffect, useRef, useState } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { AlertCircle, ArrowUpRight, CheckCheck, FileText, LoaderCircle, X } from 'lucide-react';
import { api, ApiError, isAbort, safeError } from '../api';
import type { Claim, CorrectionField, Reason, Session } from '../types';
import { date, human, money, ReferenceFacts, regionName, restoreWorkspaceFocus, StatusPill } from './shared';

interface Props {
  claimId: string; runId: string; session: Session; refresh: number; busy: boolean;
  onClose: () => void; onAuthenticationError: () => void;
  onValidate: (claim: Claim) => Promise<void>;
  onCorrect: (claim: Claim, field: CorrectionField, value: string | number | null, reason: Reason) => Promise<void>;
}
const correctionFields: [CorrectionField, string][] = [
  ['rooming_guests', 'Hotel guest count'], ['scheduled_departure', 'Scheduled departure'], ['days', 'Tour days'],
  ['hr_status', 'HR employment status'], ['claimed_amount', 'Claimed amount'], ['ops_status', 'Ops employment status'],
  ['ops_daily_rate', 'Ops daily rate'], ['ops_total', 'Ops total'],
];
export function ClaimDrawer({ claimId, runId, session, refresh, busy, onClose, onAuthenticationError, onValidate, onCorrect }: Props) {
  const returnFocus = useRef(document.activeElement instanceof HTMLElement ? document.activeElement : null);
  const [claim, setClaim] = useState<Claim | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [field, setField] = useState<CorrectionField>('rooming_guests');
  const [value, setValue] = useState('');
  const [reason, setReason] = useState<Reason>('EVIDENCE_CORRECTION');
  const [formError, setFormError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError('');
    api.claim(runId, claimId, controller.signal).then(result => { if (!controller.signal.aborted) setClaim(result); }).catch(err => {
      if (isAbort(err) || controller.signal.aborted) return;
      if (err instanceof ApiError && err.status === 401) onAuthenticationError();
      setError(safeError(err));
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [runId, claimId, refresh, onAuthenticationError]);
  const calculation = claim?.calculation;
  const citations = claim?.input.citations || calculation?.citations || [];
  const canCorrect = session.roles.includes('correct');
  async function submitCorrection(event: React.FormEvent) {
    event.preventDefault(); if (!claim) return;
    const raw = value.trim();
    if (!raw) { setFormError('Enter the value supported by your evidence.'); return; }
    if (['days', 'rooming_guests'].includes(field) && !/^\d+$/.test(raw)) { setFormError('Enter a whole number.'); return; }
    const parsed = ['days', 'rooming_guests'].includes(field) ? Number(raw) : raw === 'null' && field.startsWith('ops_') ? null : raw;
    setFormError(''); await onCorrect(claim, field, parsed, reason); setValue('');
  }
  return <Dialog.Root open onOpenChange={open => { if (!open) onClose(); }}><Dialog.Portal>
    <Dialog.Overlay className="drawer-overlay" />
    <Dialog.Content className="drawer-content" aria-describedby="claim-description" onCloseAutoFocus={event => { event.preventDefault(); restoreWorkspaceFocus(returnFocus.current); }}>
      <div className="drawer-header"><div><span className="eyebrow">Claim detail</span><Dialog.Title>{claimId}</Dialog.Title><Dialog.Description id="claim-description">{claim ? `${claim.tour_code} · ${regionName(claim.input.region)} · Revision ${claim.revision}` : 'Loading the current claim revision and its evidence.'}</Dialog.Description></div><Dialog.Close asChild><button className="btn btn-icon btn-ghost" aria-label="Close claim detail"><X size={20} /></button></Dialog.Close></div>
      <div className="drawer-body">
        {loading ? <div className="detail-loading" aria-busy="true"><div className="skeleton skeleton-title" /><div className="skeleton skeleton-block" /><div className="skeleton skeleton-block" /></div> : error ? <div className="inline-alert" role="alert"><AlertCircle size={18} />{error}</div> : claim && <>
          <div className="detail-status"><StatusPill state={claim.state} /><span className="subtle">{claim.input.tour_leader_id || 'Guide not recorded'}</span></div>
          <div className="detail-amounts"><div><span>Claimed amount</span><strong>{money(claim.input.claimed_amount, true)}</strong></div><div><span>Calculated amount</span><strong>{money(calculation?.calculated_amount, true)}</strong></div><div><span>Difference</span><strong className={calculation?.delta && Number(calculation.delta) !== 0 ? 'difference' : ''}>{calculation?.delta == null ? '—' : `${Number(calculation.delta) > 0 ? '+' : ''}${money(calculation.delta, true)}`}</strong></div></div>
          {claim.reconciliation_required && <div className="inline-alert" role="status"><AlertCircle size={18} />This claim requires Accounting reconciliation before another batch can be prepared.</div>}
          <section className="detail-section"><h3>Claim at a glance</h3><dl className="facts-grid">{[
            ['Tour days', claim.input.days, 'days'], ['Guide status', human(claim.input.hr_status), 'hr_status'],
            ['Scheduled departure', claim.input.scheduled_departure, 'scheduled_departure'], ['Hotel guests', claim.input.rooming_guests, 'rooming_guests'],
            ['Applicable daily rate', calculation?.daily_rate ? money(calculation.daily_rate, true) : '—', 'ops_daily_rate'],
            ['Revision', `v${claim.revision}`, 'revision'],
          ].map(([label, val, name]) => <div className="fact" key={String(label)}><dt>{label}</dt><dd>{val ?? 'Not recorded'}{claim.manual_fields.includes(String(name)) && <small className="manual-note">Officer corrected</small>}</dd></div>)}</dl></section>
          <section className="detail-section"><div className="section-heading"><h3>How this was calculated</h3><span className="badge">{calculation?.policy_version || claim.source_versions.policy_version || 'No validation'}</span></div>{calculation?.line_items.length ? <div className="calculation-lines">{calculation.line_items.map((line, i) => <div className="calculation-line" key={`${line.rule}-${i}`}><div><span>{line.description}</span><small>{human(line.rule)}</small></div><strong>{money(line.amount, true)}</strong></div>)}<div className="calculation-line calculation-total"><span>Calculated total</span><strong>{money(calculation.calculated_amount, true)}</strong></div></div> : <p className="subtle">Validate this revision or resolve missing evidence to see its calculation.</p>}</section>
          <section className="detail-section"><h3>Review notes</h3>{(calculation?.reasons.length ? calculation.reasons : claim.input.issues || []).map((note, i) => <div className="review-note" key={`${note}-${i}`}><AlertCircle size={15} aria-hidden="true" /><span>{human(note)}</span></div>)}{!calculation?.reasons.length && !claim.input.issues?.length && <p className="subtle"><CheckCheck size={15} aria-hidden="true" /> No calculation differences recorded.</p>}{calculation?.superseded_by && <p className="subtle">Replaced by {calculation.superseded_by}. The calculated amount is zero.</p>}</section>
          <section className="detail-section"><div className="section-heading"><h3>Source evidence</h3><span className="badge">{citations.length} citations</span></div>{citations.length ? citations.map((citation, index) => <article className="evidence-card" key={`${citation.document}-${citation.field}-${index}`}><div className="evidence-heading"><FileText size={16} aria-hidden="true" /><strong>{human(citation.field)}</strong>{citation.page != null && <span className="badge">Page {citation.page}</span>}</div><p className="evidence-document">{citation.document}</p><blockquote>{citation.quote}</blockquote>{claim.manual_fields.includes(citation.field) && <p className="manual-note">Original source quote. The current field value was corrected by an officer.</p>}</article>) : <p className="subtle">No source citations were recorded for this revision.</p>}</section>
          <details className="advanced-details"><summary>Reference versions & revision history</summary><ReferenceFacts context={claim.source_versions} digests />{claim.revisions?.map(revision => <div className="revision-row" key={revision.revision}><span className="badge">v{revision.revision}</span><div><strong>{human(revision.reason_code)}</strong><small>{revision.actor_id} · {date(revision.created_at, true)} SGT</small>{!!revision.manual_fields?.length && <small>Corrected: {revision.manual_fields.map(human).join(', ')}</small>}</div></div>)}<div className="fact"><dt>Current revision token</dt><dd className="mono">{claim.revision_token}</dd></div></details>
          {canCorrect && <details className="advanced-details"><summary>Record an evidenced correction <ArrowUpRight size={13} aria-hidden="true" /></summary><p className="subtle">A correction creates an unverified revision and invalidates affected approval. Validate it separately before review.</p><form className="form-stack" onSubmit={submitCorrection}><label className="field">Field<select value={field} onChange={e => { setField(e.target.value as CorrectionField); setValue(''); }} disabled={busy}>{correctionFields.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label><label className="field">Evidenced value{field === 'hr_status' || field === 'ops_status' ? <select value={value} onChange={e => setValue(e.target.value)} disabled={busy}><option value="">Choose employment status</option><option value="staff">Staff</option><option value="freelancer">Freelancer</option>{field === 'ops_status' && <option value="null">Clear Ops override</option>}</select> : <input value={value} onChange={e => setValue(e.target.value)} disabled={busy} placeholder={field === 'scheduled_departure' ? 'HH:MM, e.g. 09:00' : field.includes('amount') || field.includes('rate') || field === 'ops_total' ? '0.00' : 'Enter supported value'} maxLength={128} required />}</label><label className="field">Reason<select value={reason} onChange={e => setReason(e.target.value as Reason)} disabled={busy}><option value="EVIDENCE_CORRECTION">Evidence correction</option><option value="OPS_REVIEW">Ops review</option><option value="STATUS_RECONCILIATION">Status reconciliation</option></select></label>{formError && <p className="form-error" role="alert">{formError}</p>}<button className="btn btn-secondary" type="submit" disabled={busy || !value.trim()}>Save unverified revision</button></form></details>}
        </>}
      </div>
      <div className="drawer-footer"><span className="subtle">Source-backed review. Personal decisions.</span>{claim?.state === 'ExtractedUnverified' && session.roles.includes('validate') && <button className="btn btn-primary" disabled={busy || loading} onClick={() => onValidate(claim)}>{busy ? <LoaderCircle className="spin" size={16} /> : <CheckCheck size={16} />}Validate revision {claim.revision}</button>}</div>
    </Dialog.Content>
  </Dialog.Portal></Dialog.Root>;
}
