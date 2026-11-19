import { useEffect, useState } from 'react';
import { Download, RefreshCw } from 'lucide-react';
import { api, human, money, safeError, type JsonObject } from './api';
import { useResource, type Command } from './hooks';
import './payments.css';

type Instruction = { instruction_id: string; direction: string; kind: string; amount: string; state: string };
type Account = { tour_code: string; claimant: string; active_claim_id: string | null; instructions: Instruction[] };
type Overview = { accounts: Account[] };
type PendingDownload = { run_id: string; digest: string; kind: string };

export default function PaymentsWorkspace({ command, busy, refresh }: { command: Command; busy: boolean; refresh: number }) {
  const [tick, setTick] = useState(0); const data = useResource<Overview>('payments', {}, true, refresh + tick);
  const [error, setError] = useState('');
  const [pendingDownload, setPendingDownload] = useState<PendingDownload | null>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [exportKind, setExportKind] = useState<'payment' | 'recovery'>('payment');
  const [exporting, setExporting] = useState(false); const [success, setSuccess] = useState('');
  useEffect(() => { const timer = window.setInterval(() => setTick(v => v + 1), 15000); return () => clearInterval(timer); }, []);
  const accounts = data.data?.accounts || [];
  const approved = accounts.flatMap(a => a.instructions.filter(i => i.state === 'Approved').map(i => ({ ...i, tour: a.tour_code, claim: a.active_claim_id, claimant: a.claimant })));
  const exportable = approved.filter(item => item.direction === exportKind);
  const chosenIds = exportable.filter(item => selectedIds.includes(item.instruction_id)).map(item => item.instruction_id);
  async function act<T = unknown>(route: string, body: JsonObject) {
    setError(''); try { const result = await command<T>(route, body); setTick(t => t + 1); return result; }
    catch (e) { setError(safeError(e)); setTick(t => t + 1); return null; }
  }
  async function download(run: PendingDownload) {
    setPendingDownload(run);
    const result = await act('payment-run-issue', { run_id: run.run_id, digest: run.digest, kind: run.kind });
    if (!result) return;
    try {
      await api.paymentDownload(run.run_id, run.kind, run.digest);
      setPendingDownload(null);
      setSuccess('Excel downloaded.');
    } catch (e) { setError(`${safeError(e)} Retry the download below.`); }
  }
  async function retryDownload() {
    if (!pendingDownload || busy || exporting) return;
    setExporting(true);
    try { await download(pendingDownload); } finally { setExporting(false); }
  }
  async function exportSelected() {
    if (exporting || busy || !chosenIds.length) return;
    setExporting(true); setSuccess('');
    try {
      const result = await act<{ run_id: string; digest: string }>('payment-run-create', {
        purpose: 'accounting_handoff', instruction_ids: chosenIds,
      });
      if (!result) return;
      setSelectedIds([]);
      await download({ ...result, kind: exportKind });
    } finally { setExporting(false); }
  }
  return <main className="payments-workspace">
    <div className="payments-heading"><div><h1>Export approved claims</h1></div><div className="payments-heading-actions"><button className="button" onClick={() => setTick(t => t + 1)}><RefreshCw size={14} />Refresh</button></div></div>

    {success && <p className="payment-export-success" role="status">{success}</p>}
    {(error || data.error) && <p className="notice" role="alert">{error || data.error}</p>}
    {pendingDownload && <button className="button" disabled={busy || exporting} onClick={retryDownload}><Download size={14} />Retry Excel download</button>}
    {!data.data && <p role="status">{data.loading ? 'Loading payment records…' : 'Payment records are unavailable.'}</p>}
    {data.data && <div className="payment-runs">
      <section className="payment-card">
        <h2 data-tour="payment-select">Approved claims to export as Excel</h2>
        <p>Select approved claims to download.</p>
        <div className="payments-tabs" aria-label="Excel sheet type">
          <button className={`button ${exportKind === 'payment' ? 'primary' : ''}`} onClick={() => { setExportKind('payment'); setSelectedIds([]); }} disabled={exporting}>Approved claims ({approved.filter(i => i.direction === 'payment').length})</button>
          <button className={`button ${exportKind === 'recovery' ? 'primary' : ''}`} onClick={() => { setExportKind('recovery'); setSelectedIds([]); }} disabled={exporting}>Recoveries ({approved.filter(i => i.direction === 'recovery').length})</button>
        </div>
        {exportable.length ? <div className="payment-table-wrap"><table><thead><tr><th><input type="checkbox" aria-label="Select all approved claims" disabled={busy || exporting} checked={!!exportable.length && chosenIds.length === exportable.length} ref={node => { if (node) node.indeterminate = chosenIds.length > 0 && chosenIds.length < exportable.length; }} onChange={event => setSelectedIds(event.target.checked ? exportable.map(item => item.instruction_id) : [])} /></th><th>Tour / claim</th><th>Claimant</th><th>{exportKind === 'payment' ? 'Approved payment' : 'Approved recovery'}</th></tr></thead><tbody>{exportable.map(i => <tr key={i.instruction_id}>
          <td><input aria-label={`Include ${i.claim} ${i.kind}`} type="checkbox" disabled={exporting || busy} checked={selectedIds.includes(i.instruction_id)} onChange={e => setSelectedIds(ids => e.target.checked ? [...ids, i.instruction_id] : ids.filter(id => id !== i.instruction_id))} /></td>
          <td>{i.tour}<small>{i.claim}</small></td><td>{i.claimant}<small>{human(i.kind)}</small></td><td>{money(i.amount)}</td>
        </tr>)}</tbody></table></div> : <p>No approved {exportKind === 'payment' ? 'claims' : 'recoveries'} waiting for export.</p>}
        <div className="payment-export-action" data-tour="payment-export">
          <span>{chosenIds.length} selected · {money((exportable.filter(item => chosenIds.includes(item.instruction_id)).reduce((total, item) => total + Math.round(Number(item.amount) * 100), 0) / 100).toFixed(2))}</span>
          <button className="button primary" disabled={busy || exporting || !chosenIds.length} onClick={exportSelected}><Download size={14} />{exporting ? 'Preparing Excel…' : 'Export selected as Excel'}</button>
        </div>
      </section>
    </div>}
  </main>;
}
