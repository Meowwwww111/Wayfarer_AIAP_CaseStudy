import { useEffect, useRef, useState } from 'react';
import { Download } from 'lucide-react';
import { api, safeError } from './api';
import type { ClaimView } from './contracts';

type Selection = { run_id: string; claim_id: string; expected_revision: string; batch_id: string; digest: string };
const keyOf = (claim: ClaimView) => JSON.stringify([claim.run_id, claim.claim_id]);
const eligible = (claim: ClaimView) => !claim.reconciliation_required && !!claim.active_batch?.approval
  && ['Exported', 'ImportConfirmed', 'PaymentReleaseConfirmed'].includes(claim.active_batch.state)
  && ['Exported', 'ImportConfirmed', 'PaymentReleaseConfirmed'].includes(claim.state);
const reference = (claim: ClaimView): Selection => ({ run_id: claim.run_id, claim_id: claim.claim_id,
  expected_revision: claim.revision_token, batch_id: claim.active_batch!.batch_id, digest: claim.active_batch!.digest });

export function useReviewedExport(claims: ClaimView[], matching: ClaimView[], busy: boolean, onNotice: (message: string) => void) {
  const [selection, setSelection] = useState<Record<string, Selection>>({});
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState('');
  const allInput = useRef<HTMLInputElement>(null);
  const inFlight = useRef(false);
  const selectable = matching.filter(eligible);
  const count = Object.keys(selection).length;
  const all = selectable.length > 0 && selectable.every(claim => !!selection[keyOf(claim)]);
  const some = selectable.some(claim => !!selection[keyOf(claim)]);
  const locked = busy || downloading;
  useEffect(() => { if (allInput.current) allInput.current.indeterminate = some && !all; });
  useEffect(() => {
    setSelection(previous => {
      const valid = Object.fromEntries(claims.filter(eligible).map(claim => [keyOf(claim), reference(claim)]));
      const retained = Object.fromEntries(Object.entries(previous).filter(([key, value]) => JSON.stringify(valid[key]) === JSON.stringify(value)));
      return Object.keys(retained).length === Object.keys(previous).length ? previous : retained;
    });
  }, [claims]);
  function toggle(claim: ClaimView) {
    setError('');
    setSelection(previous => { const next = { ...previous }; const key = keyOf(claim); if (next[key]) delete next[key]; else next[key] = reference(claim); return next; });
  }
  async function download() {
    if (locked || inFlight.current || !count) return;
    inFlight.current = true; setDownloading(true); setError('');
    try { await api.downloadSelection(Object.values(selection)); onNotice(`${count} approved claims downloaded in one workbook.`); }
    catch (failure) { setError(safeError(failure)); }
    finally { inFlight.current = false; setDownloading(false); }
  }
  return {
    checkbox: (claim: ClaimView) => <input type="checkbox" className="export-checkbox" aria-label={`Select ${claim.claim_id} for export`} checked={!!selection[keyOf(claim)]} disabled={locked || !eligible(claim)} title={eligible(claim) ? 'Include in combined workbook' : 'A current approval and completed export are required'} onChange={() => toggle(claim)} />,
    controls: <div className="reviewed-export-tools">
      <label className="export-select-all"><input ref={allInput} type="checkbox" checked={all} disabled={locked || !selectable.length} onChange={() => {
        setError(''); setSelection(previous => { const next = { ...previous }; for (const claim of selectable) { if (all) delete next[keyOf(claim)]; else next[keyOf(claim)] = reference(claim); } return next; });
      }} />Select all matching ({selectable.length})</label>
      <span role="status">{count} selected</span>
      {count > 0 && <button className="button subtle" disabled={locked} onClick={() => { setSelection({}); setError(''); }}>Clear selection</button>}
      <button className="button primary" disabled={locked || !count} onClick={download}><Download size={14} />{downloading ? 'Preparing workbook…' : `Export selected (${count})`}</button>
      {error && <p className="export-error" role="alert">{error}</p>}
    </div>,
  };
}
