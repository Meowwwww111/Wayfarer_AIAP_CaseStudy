import { useMemo, useRef, useEffect, useState } from 'react';
import { ArrowDown, ArrowRight, ArrowUp, ArrowUpDown, Check, ChevronRight, Filter, Search, X } from 'lucide-react';
import type { Claim, Queue, Session } from '../types';
import { cents, eligible, EmptyState, money, needsAttention, regionName, reviewAttention, StatusPill } from './shared';

type Filter = 'all' | 'ready' | 'attention' | 'review' | 'completed';
type Sort = 'claim' | 'tour' | 'claimed' | 'calculated' | 'delta' | 'status';
interface Props { queue: Queue; session: Session; busy: boolean; selected: Record<string, string>; onSelected: (selection: Record<string, string>) => void; onReview: () => void; onOpenClaim: (id: string) => void; initialFilter?: Filter }
export function ClaimsTable({ queue, session, busy, selected, onSelected, onReview, onOpenClaim, initialFilter = 'all' }: Props) {
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<Filter>(initialFilter);
  const [sort, setSort] = useState<Sort>('claim');
  const [ascending, setAscending] = useState(true);
  const selectAll = useRef<HTMLInputElement>(null);
  const canCreate = session.roles.includes('batch_create');
  const matches = (claim: Claim, key: Filter) => key === 'all' || key === 'ready' && eligible(claim, queue) || key === 'attention' && needsAttention(claim) || key === 'review' && claim.state === 'AwaitingApproval' || key === 'completed' && ['Approved', 'Exported', 'ImportConfirmed', 'PaymentReleaseConfirmed', 'Rejected', 'Reconciled'].includes(claim.state);
  const filters: { key: Filter; label: string; count: number }[] = [
    { key: 'all', label: 'All claims', count: queue.claims.length }, { key: 'ready', label: 'Ready to review', count: queue.claims.filter(claim => matches(claim, 'ready')).length },
    { key: 'attention', label: 'Needs attention', count: queue.claims.filter(needsAttention).length }, { key: 'review', label: 'In review', count: queue.claims.filter(claim => matches(claim, 'review')).length },
    { key: 'completed', label: 'Completed', count: queue.claims.filter(claim => matches(claim, 'completed')).length },
  ];
  const visible = useMemo(() => {
    const term = search.trim().toLowerCase();
    const items = queue.claims.filter(claim => matches(claim, filter) && (!term || [claim.claim_id, claim.tour_code, claim.input.tour_leader_id, claim.input.region, regionName(claim.input.region), claim.state].filter(Boolean).join(' ').toLowerCase().includes(term)));
    return items.sort((a, b) => {
      const values = (claim: Claim): string | number => sort === 'claim' ? claim.claim_id : sort === 'tour' ? claim.tour_code : sort === 'status' ? claim.state : sort === 'claimed' ? cents(claim.input.claimed_amount) : sort === 'calculated' ? claim.calculation?.calculated_amount == null ? -Infinity : cents(claim.calculation.calculated_amount) : claim.calculation?.delta == null ? -Infinity : cents(claim.calculation.delta);
      const left = values(a), right = values(b);
      const comparison = typeof left === 'string' && typeof right === 'string' ? left.localeCompare(right, 'en', { numeric: true }) : Number(left) - Number(right);
      return (Number.isNaN(comparison) ? 0 : comparison) * (ascending ? 1 : -1);
    });
  }, [queue, search, filter, sort, ascending]);
  const selectable = visible.filter(claim => eligible(claim, queue));
  const selectedCount = Object.keys(selected).length;
  const allChecked = selectable.length > 0 && selectable.every(claim => !!selected[claim.claim_id]);
  const someChecked = selectable.some(claim => !!selected[claim.claim_id]);
  useEffect(() => { if (selectAll.current) selectAll.current.indeterminate = someChecked && !allChecked; }, [someChecked, allChecked]);
  const selectedTotal = queue.claims.filter(claim => selected[claim.claim_id]).reduce((sum, claim) => sum + cents(claim.calculation?.calculated_amount), 0) / 100;
  function sortBy(key: Sort) { if (sort === key) setAscending(!ascending); else { setSort(key); setAscending(true); } }
  const sortHead = (key: Sort, label: string, numeric = false) => <th className={numeric ? 'amount' : ''} aria-sort={sort === key ? ascending ? 'ascending' : 'descending' : 'none'}><button className="table-sort" onClick={() => sortBy(key)}>{label}{sort === key ? ascending ? <ArrowUp size={12} /> : <ArrowDown size={12} /> : <ArrowUpDown size={12} />}</button></th>;
  function toggleAll() {
    const next = { ...selected };
    for (const claim of selectable) { if (allChecked) delete next[claim.claim_id]; else next[claim.claim_id] = claim.revision_token; }
    onSelected(next);
  }
  return <section className="panel claims-panel" aria-label="Claims workspace">
    <div className="panel-heading"><div><h2>Claims workspace <span className="count-badge">{queue.claims.length}</span></h2><p>Every amount, with the evidence behind it.</p></div><span className="currency-note">All amounts in SGD</span></div>
    <div className="filter-tabs" role="group" aria-label="Filter claims by status">{filters.map(item => <button className={`filter-tab${filter === item.key ? ' is-active' : ''}`} aria-pressed={filter === item.key} key={item.key} onClick={() => setFilter(item.key)}>{item.label}<span>{item.count}</span></button>)}</div>
    <div className="toolbar"><label className="search-field"><Search size={17} aria-hidden="true" /><input type="search" aria-label="Search claims" placeholder="Search claims, tours or guide IDs…" value={search} onChange={e => setSearch(e.target.value)} />{search && <button className="btn btn-icon btn-ghost" aria-label="Clear claim search" onClick={() => setSearch('')}><X size={14} /></button>}</label><div className="toolbar-actions">{selectedCount > 0 && <button className="btn btn-ghost" disabled={busy} onClick={() => onSelected({})}>Select none</button>}{canCreate && <button className="btn btn-primary" onClick={onReview} disabled={busy || selectedCount === 0}>Review selected{selectedCount > 0 && <span className="button-count">{selectedCount}</span>}<ArrowRight size={16} aria-hidden="true" /></button>}{!canCreate && <span className="read-only-label"><Filter size={14} aria-hidden="true" />Read-only review</span>}</div></div>
    <div className="table-wrap"><table className="claims-table"><thead><tr><th className="checkbox-cell"><input type="checkbox" ref={selectAll} aria-label="Select all eligible visible claims" checked={allChecked} onChange={toggleAll} disabled={busy || !canCreate || !selectable.length} /></th>{sortHead('claim', 'Claim')}{sortHead('tour', 'Tour / guide')}<th>Source</th>{sortHead('claimed', 'Claimed', true)}{sortHead('calculated', 'Calculated', true)}{sortHead('delta', 'Difference', true)}{sortHead('status', 'Status')}<th className="table-action"><span className="sr-only">Open claim</span></th></tr></thead><tbody>{visible.map(claim => {
      const citationCount = (claim.input.citations || []).length;
      const ready = eligible(claim, queue);
      return <tr key={claim.claim_id} className={selected[claim.claim_id] ? 'is-selected' : ''}><td className="checkbox-cell"><input type="checkbox" aria-label={`Select ${claim.claim_id}`} title={ready ? `Select revision ${claim.revision}` : 'This claim is not eligible for a new review batch'} checked={!!selected[claim.claim_id]} disabled={busy || !canCreate || !ready} onChange={e => { const next = { ...selected }; if (e.target.checked) next[claim.claim_id] = claim.revision_token; else delete next[claim.claim_id]; onSelected(next); }} /></td><td><button className="row-link" onClick={() => onOpenClaim(claim.claim_id)}>{claim.claim_id}</button><small>Revision {claim.revision}</small></td><td><span className="tour-name">{claim.tour_code}</span><small>{regionName(claim.input.region)} <span aria-hidden="true">·</span> {claim.input.tour_leader_id || 'Guide not recorded'}</small></td><td><span className="source-status"><span className={`source-dot${citationCount ? ' is-recorded' : ''}`} />{citationCount ? 'Evidence recorded' : 'Evidence missing'}</span><small>{citationCount} citation{citationCount === 1 ? '' : 's'}</small></td><td className="amount">{money(claim.input.claimed_amount)}</td><td className="amount calculated-amount">{money(claim.calculation?.calculated_amount)}</td><td className={`amount${claim.calculation?.delta != null && Number(claim.calculation.delta) !== 0 ? ' difference' : ''}`}>{claim.calculation?.delta == null ? '—' : `${Number(claim.calculation.delta) > 0 ? '+' : ''}${money(claim.calculation.delta)}`}</td><td><StatusPill state={claim.state} attention={reviewAttention(claim)} /></td><td className="table-action"><button className="btn btn-icon btn-ghost" aria-label={`View ${claim.claim_id}`} onClick={() => onOpenClaim(claim.claim_id)}><ChevronRight size={17} /></button></td></tr>;
    })}</tbody></table></div>
    {!visible.length && <EmptyState title={search || filter !== 'all' ? 'No claims match this view' : 'No claims in this run'}>{search || filter !== 'all' ? 'Try a different search or choose All claims.' : 'Admitted claims will appear here when a run is available.'}</EmptyState>}
    <div className="table-footer"><span>Showing {visible.length} of {queue.claims.length} claims</span><span>{selectable.length} eligible in this view <span aria-hidden="true">·</span> Select exact revisions for review</span></div>
    {selectedCount > 0 && <div className="selection-bar" role="status"><div><span className="selection-check"><Check size={14} aria-hidden="true" /></span><strong>{selectedCount} claim{selectedCount === 1 ? '' : 's'} selected</strong><span>{money(selectedTotal, true)} calculated total</span></div><button className="btn btn-ghost" onClick={() => onSelected({})} disabled={busy} aria-label="Clear selection"><X size={15} /></button></div>}
  </section>;
}
