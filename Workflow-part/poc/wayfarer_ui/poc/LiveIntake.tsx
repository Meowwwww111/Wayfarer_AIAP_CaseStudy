import { useEffect, useState } from 'react';
import { CloudDownload, RefreshCw } from 'lucide-react';
import { api, array, date, human, object, safeError, textValue, type JsonObject } from './api';
import { authFailure, useResource } from './hooks';

type IntakeStatus = { enabled: boolean; worker: JsonObject; sources: JsonObject[]; counts: JsonObject; submissions: JsonObject[]; session: string };
const countLabels = [['received', 'Received'], ['processing', 'Processing'], ['review', 'For review'], ['held', 'On hold'], ['waiting', 'Waiting'], ['failed', 'Failed']] as const;

export default function LiveIntake({ refresh }: { refresh: number }) {
  const [poll, setPoll] = useState(0); const [scanning, setScanning] = useState(false); const [error, setError] = useState(''); const [notice, setNotice] = useState('');
  const status = useResource<IntakeStatus>('intake', {}, true, refresh + poll);
  useEffect(() => { const timer = window.setInterval(() => { if (!document.hidden) setPoll(value => value + 1); }, 5_000); return () => window.clearInterval(timer); }, []);
  async function scan() { setScanning(true); setError(''); setNotice(''); try { await api.post('intake/poll', {}); setNotice('Scan requested. New submissions are processed in the background.'); setPoll(value => value + 1); } catch (failure) { setError(safeError(failure)); authFailure(failure); } finally { setScanning(false); } }
  const worker = object(status.data?.worker); const counts = object(status.data?.counts); const submissions = array<JsonObject>(status.data?.submissions);
  return <section className="live-intake" aria-label="Live claim intake">
    <div className="intake-heading"><div><h2><CloudDownload size={16} aria-hidden="true" />Live claim intake</h2><p>Drive and email submissions → validation → Finance review</p></div><button className="button" onClick={scan} disabled={!status.data?.enabled || scanning || worker.scanning === true}><RefreshCw size={13} aria-hidden="true" />{scanning || worker.scanning === true ? 'Scanning…' : 'Scan now'}</button></div>
    {status.error ? <p className="poc-error" role="alert">{status.error}</p> : !status.data ? <p className="muted" role="status">Loading intake status…</p> : <>
      {!status.data.enabled && <p className="intake-notice">Live intake is not enabled for this workspace.</p>}
      <div className="intake-sources">{array<JsonObject>(status.data.sources).map(source => <div className="intake-source" key={textValue(source.source)}><strong>{source.source === 'drive' ? 'Google Drive' : source.source === 'gmail' ? 'Gmail' : human(source.source)}</strong><span data-state={source.state}>{human(source.state) || 'Unavailable'}</span>{typeof source.error === 'string' && <small>{human(source.error)}</small>}</div>)}</div>
      <dl className="intake-counts">{countLabels.map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{typeof counts[key] === 'number' && Number.isFinite(counts[key]) && Number(counts[key]) >= 0 ? counts[key] as number : '—'}</dd></div>)}</dl>
      <div className="intake-poll-status"><span>{worker.scanning === true ? 'Processing submissions' : worker.running === true ? 'Watching for submissions' : 'Worker stopped'}</span><span>Last scan: {worker.last_poll_at ? date(worker.last_poll_at) : 'Not yet run'}</span>{worker.next_poll_at ? <span>Next scan: {date(worker.next_poll_at)}</span> : null}</div>
      {typeof worker.last_error === 'string' && worker.last_error && <p className="poc-error" role="status">{human(worker.last_error)}</p>}
      {submissions.length ? <div className="intake-submissions"><div className="intake-row intake-row-header" aria-hidden="true"><span>Claim / source</span><span>Received</span><span>Processing status</span></div>{submissions.slice(0, 30).map((submission, index) => <div className="intake-row" key={`${textValue(submission.source)}:${textValue(submission.claim_id)}:${index}`}><div><strong>{textValue(submission.claim_id, 'Unassigned claim')}</strong><small>{submission.source === 'drive' ? 'Google Drive' : submission.source === 'gmail' ? 'Gmail' : human(submission.source)}</small></div><span>{date(submission.received_at)}</span><div><span className="intake-state" data-state={submission.state}>{submission.state === 'review' ? 'For Finance review' : submission.state === 'held' ? 'On hold' : human(submission.state)}</span>{typeof submission.error === 'string' && submission.error && <small>{human(submission.error)}</small>}</div></div>)}</div> : <p className="intake-empty">No submissions received yet. Uploaded claims will appear here as they arrive.</p>}
      <p className="intake-footnote">Source files and emails remain unchanged. Each financial approval is recorded personally by Finance.</p>
    </>}
    {error && <p className="poc-error" role="alert">{error}</p>}{notice && <p className="intake-notice" role="status">{notice}</p>}
  </section>;
}
