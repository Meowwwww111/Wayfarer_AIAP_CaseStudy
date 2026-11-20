import { AlertCircle, ArrowRight, CheckCircle2, Circle, FileSearch } from 'lucide-react';
import type { Batch, Claim, Queue, References } from '../types';

const dateFormat = new Intl.DateTimeFormat('en-SG', { timeZone: 'Asia/Singapore', day: 'numeric', month: 'short', year: 'numeric' });
const dateTimeFormat = new Intl.DateTimeFormat('en-SG', { timeZone: 'Asia/Singapore', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
export const date = (value: string | Date, withTime = false): string => {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? 'Date unavailable' : (withTime ? dateTimeFormat : dateFormat).format(parsed);
};
export const human = (value: string | null | undefined): string => (value || 'Not recorded').replace(/([a-z])([A-Z])/g, '$1 $2').replace(/_/g, ' ').toLowerCase().replace(/^./, c => c.toUpperCase());
export const cents = (value: string | number | null | undefined): number => {
  if (value === null || value === undefined) return 0;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? Math.round(parsed * 100) : 0;
};
export function money(value: string | number | null | undefined, currency = false): string {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
  return `${currency ? 'S$' : ''}${Number(value).toLocaleString('en-SG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}
export const regionName = (region?: string) => ({ AS: 'Asia', AU: 'Australia', EU: 'Europe' }[region || ''] || region || 'Region not recorded');
export function restoreWorkspaceFocus(launcher: HTMLElement | null): void {
  const fallbacks = [document.querySelector<HTMLElement>('[data-workspace-focus-return]'), document.querySelector<HTMLElement>('[data-workspace-menu]')];
  for (const candidate of [launcher, ...fallbacks]) {
    if (!candidate || candidate === document.body || !candidate.isConnected || candidate.matches(':disabled, [aria-disabled="true"]')) continue;
    const style = getComputedStyle(candidate);
    if (!candidate.getClientRects().length || style.display === 'none' || style.visibility === 'hidden') continue;
    candidate.focus();
    if (document.activeElement === candidate) return;
  }
}
export const isReady = (claim: Claim) => ['ReviewReady', 'Superseded'].includes(claim.state) && !claim.reconciliation_required && claim.calculation?.calculated_amount != null;
export function reviewAttention(claim: Claim): 'difference' | 'review' | undefined {
  const reasons = claim.calculation?.reasons || [];
  if (reasons.includes('CLAIM_AMOUNT_MISMATCH')) return 'difference';
  if (reasons.includes('OPS_AMENDMENT_REVIEW')) return 'review';
  return undefined;
}
export const needsAttention = (claim: Claim) => claim.reconciliation_required
  || ['NeedsInformation', 'ExtractedUnverified', 'PolicyBlocked', 'ReconciliationRequired'].includes(claim.state)
  || ['ReviewReady', 'AwaitingApproval'].includes(claim.state) && !!reviewAttention(claim);
export function eligible(claim: Claim, queue: Queue): boolean {
  return isReady(claim) && !queue.batches.some(batch => !['Returned', 'Rejected', 'Stale', 'Reconciled'].includes(batch.state) && batch.members.some(member => member.claim_id === claim.claim_id && member.revision === claim.revision));
}
export function batchIsCurrent(batch: Batch, queue: Queue): boolean {
  return batch.run_id === queue.run_id && !['Stale', 'ReconciliationRequired', 'Reconciled'].includes(batch.state) && batch.context.context_digest === queue.context.context_digest && batch.members.every(member => queue.claims.some(claim => claim.claim_id === member.claim_id && claim.revision === member.revision && claim.material_fingerprint === member.material_fingerprint && !claim.reconciliation_required));
}
const stateNames: Record<string, string> = {
  ReviewReady: 'Ready to review', ExtractedUnverified: 'Needs validation', NeedsInformation: 'Needs information', PolicyBlocked: 'Policy blocked',
  AwaitingApproval: 'Awaiting approval', Approved: 'Approved', Exported: 'Exported', Superseded: 'Superseded',
  ReconciliationRequired: 'Reconciliation needed', OutcomeUnknown: 'Outcome unknown', ImportConfirmed: 'Import confirmed',
  PaymentReleaseConfirmed: 'Release confirmed', Reconciled: 'Reconciled', Stale: 'Out of date', Returned: 'Returned', Rejected: 'Rejected',
};
export function StatusPill({ state, attention }: { state: string; attention?: 'difference' | 'review' }) {
  const reviewNeeded = state === 'ReviewReady' && !!attention;
  const tone = reviewNeeded ? 'warning' : ['ReviewReady', 'Approved', 'ImportConfirmed', 'PaymentReleaseConfirmed'].includes(state) ? 'positive' : ['NeedsInformation', 'ExtractedUnverified', 'PolicyBlocked', 'ReconciliationRequired', 'OutcomeUnknown', 'Stale'].includes(state) ? 'warning' : ['Rejected'].includes(state) ? 'negative' : 'neutral';
  const Icon = tone === 'positive' ? CheckCircle2 : tone === 'warning' ? AlertCircle : Circle;
  const label = reviewNeeded ? attention === 'difference' ? 'Review difference' : 'Review needed' : stateNames[state] || human(state);
  return <span className="status-pill" data-tone={tone}><Icon size={12} aria-hidden="true" />{label}</span>;
}
export function EmptyState({ title, children, action }: { title: string; children?: React.ReactNode; action?: React.ReactNode }) {
  return <div className="empty-state"><span className="empty-icon"><FileSearch size={24} aria-hidden="true" /></span><h3>{title}</h3>{children && <p>{children}</p>}{action}</div>;
}
export function LoadingRows() {
  return <div className="loading-rows" aria-busy="true" aria-label="Loading claims">{Array.from({ length: 6 }, (_, i) => <div className="skeleton skeleton-row" key={i} />)}</div>;
}
export function ReferenceFacts({ context, digests = false }: { context: References; digests?: boolean }) {
  const fields: [string, React.ReactNode][] = [
    ['Policy version', context.policy_version || 'Not recorded'], ['Policy status', context.policy_approved ? 'Approved reference' : 'Not approved'],
    ['HR registry', context.hr_version || 'Not recorded'], ['Evidence version', context.evidence_version || 'Not recorded'],
    ['Currency', context.currency || 'Not recorded'], ['Rounding', context.rounding || 'Not recorded'],
  ];
  if (context.classification) fields.push(['Classification', human(context.classification)]);
  return <><dl className="facts-grid">{fields.map(([label, value]) => <div className="fact" key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>{digests && <details className="advanced-details"><summary>Reference fingerprints</summary><dl className="reference-digests">{(['policy_digest', 'hr_digest', 'context_digest'] as const).map(key => <div className="fact" key={key}><dt>{human(key)}</dt><dd className="mono">{context[key] || 'Not recorded'}</dd></div>)}</dl>{context.applicability != null && <div className="fact"><dt>Applicability</dt><dd><pre className="structured-data">{JSON.stringify(context.applicability, null, 2)}</pre></dd></div>}</details>}</>;
}
export function SectionLink({ children, onClick }: { children: React.ReactNode; onClick: () => void }) {
  return <button className="btn btn-ghost section-link" onClick={onClick}>{children}<ArrowRight size={15} aria-hidden="true" /></button>;
}
