import { useCallback, useEffect, useRef, useState } from 'react';
import { Activity, AlertCircle, ArrowDownToLine, ArrowRight, CheckCheck, CheckCircle2, ChevronDown, ChevronRight, Compass, Copy, FileCheck2, FileText, FolderOpen, History, Layers3, LayoutDashboard, LoaderCircle, Menu, RefreshCw, ShieldCheck, X } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { api, ApiError, isAbort, newOperationKey, safeError } from './api';
import type { AuditEvent, Batch, Claim, CorrectionField, Decision, DownstreamEvent, ExportRequest, Operation, Profile, Queue, Reason, Session } from './types';
import { BatchDialog } from './components/BatchDialog';
import { ClaimDrawer } from './components/ClaimDrawer';
import { ClaimsTable } from './components/ClaimsTable';
import { batchIsCurrent, cents, date, eligible, EmptyState, human, LoadingRows, money, needsAttention, ReferenceFacts, StatusPill } from './components/shared';

type View = 'overview' | 'claims' | 'batches' | 'history' | 'references';
type PendingOperation = { key: string; label: string; exportRequest?: ExportRequest };
const navigation: { id: View; label: string; icon: LucideIcon }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard }, { id: 'claims', label: 'Claims review', icon: FileCheck2 },
  { id: 'batches', label: 'Review batches', icon: Layers3 }, { id: 'history', label: 'Activity history', icon: History },
  { id: 'references', label: 'Reference data', icon: FolderOpen },
];

export default function App() {
  const [view, setView] = useState<View>('overview');
  const [mobileNav, setMobileNav] = useState(false);
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [profileId, setProfileId] = useState('finance');
  const [session, setSession] = useState<Session | null>(null);
  const [initializing, setInitializing] = useState(true);
  const [queue, setQueue] = useState<Queue | null>(null);
  const [loading, setLoading] = useState(false);
  const [workspaceError, setWorkspaceError] = useState('');
  const [busy, setBusy] = useState('');
  const [selected, setSelected] = useState<Record<string, string>>({});
  const [claimId, setClaimId] = useState<string | null>(null);
  const [activeBatch, setActiveBatch] = useState<Batch | null>(null);
  const [batchLoading, setBatchLoading] = useState(false);
  const [detailRefresh, setDetailRefresh] = useState(0);
  const [runInput, setRunInput] = useState('');
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditError, setAuditError] = useState('');
  const [operationKey, setOperationKey] = useState('');
  const [operation, setOperation] = useState<Operation | null>(null);
  const [pending, setPending] = useState<PendingOperation | null>(null);
  const [lookupEmpty, setLookupEmpty] = useState(false);
  const [toast, setToast] = useState<{ message: string; error: boolean } | null>(null);
  const sessionRef = useRef<Session | null>(null);
  const queueRef = useRef<Queue | null>(null);
  const queueAbort = useRef<AbortController | null>(null);
  const batchAbort = useRef<AbortController | null>(null);
  const queueGeneration = useRef(0);
  const identityGeneration = useRef(0);
  const mutationLock = useRef(false);
  const exportRequests = useRef(new Map<string, ExportRequest>());
  // Opaque recovery keys only: no response, batch, token or financial data survives an identity change.
  const uncertainKeys = useRef(new Map<string, string>());

  function notice(message: string, error = false) { setToast({ message, error }); }
  useEffect(() => { if (!toast || toast.error) return; const timer = window.setTimeout(() => setToast(null), 7000); return () => window.clearTimeout(timer); }, [toast]);
  const clearSession = useCallback(() => {
    identityGeneration.current += 1; queueGeneration.current += 1;
    queueAbort.current?.abort(); batchAbort.current?.abort();
    sessionRef.current = null; queueRef.current = null;
    setSession(null); setQueue(null); setSelected({}); setClaimId(null); setActiveBatch(null); setRunInput('');
    setAudit([]); setAuditError(''); setOperation(null); setLookupEmpty(false); setLoading(false); setBatchLoading(false);
    setPending(null); setOperationKey(''); exportRequests.current.clear();
  }, []);
  const authenticationExpired = useCallback(() => { clearSession(); notice('Choose a demo profile to continue. Your previous session may have ended.', true); }, [clearSession]);

  const loadQueue = useCallback(async (runId?: string) => {
    if (!sessionRef.current) return;
    queueAbort.current?.abort();
    const controller = new AbortController(); queueAbort.current = controller;
    const generation = ++queueGeneration.current;
    const identity = identityGeneration.current;
    setLoading(true); setWorkspaceError('');
    try {
      const result = await api.queue(runId, controller.signal);
      if (controller.signal.aborted || generation !== queueGeneration.current || identity !== identityGeneration.current) return;
      queueRef.current = result; setQueue(result); setRunInput(result.run_id);
      setSelected(previous => Object.fromEntries(Object.entries(previous).filter(([id, token]) => result.claims.some(claim => claim.claim_id === id && claim.revision_token === token && eligible(claim, result)))));
      setActiveBatch(previous => previous && previous.run_id === result.run_id ? result.batches.find(batch => batch.batch_id === previous.batch_id) || null : null);
    } catch (error) {
      if (isAbort(error) || controller.signal.aborted || generation !== queueGeneration.current) return;
      if (error instanceof ApiError && error.status === 401) { authenticationExpired(); return; }
      queueRef.current = null; setQueue(null); setSelected({}); setActiveBatch(null); setClaimId(null); setWorkspaceError(safeError(error));
    } finally { if (generation === queueGeneration.current) setLoading(false); }
  }, [authenticationExpired]);

  useEffect(() => {
    const controller = new AbortController();
    Promise.allSettled([api.profiles(controller.signal), api.session(controller.signal)]).then(results => {
      if (controller.signal.aborted) return;
      const [available, identity] = results;
      if (available.status === 'fulfilled') setProfiles(available.value);
      else if (!isAbort(available.reason)) setWorkspaceError(safeError(available.reason));
      if (identity.status === 'fulfilled') { sessionRef.current = identity.value; setSession(identity.value); const matching = available.status === 'fulfilled' ? available.value.find(profile => `demo-${profile.profile_id}` === identity.value.actor_id) : null; if (matching) setProfileId(matching.profile_id); }
      else if (!(identity.reason instanceof ApiError && identity.reason.status === 401) && !isAbort(identity.reason)) setWorkspaceError(safeError(identity.reason));
      setInitializing(false);
    });
    return () => { controller.abort(); queueAbort.current?.abort(); batchAbort.current?.abort(); };
  }, []);
  useEffect(() => {
    if (!session) return;
    const retainedKey = uncertainKeys.current.get(session.actor_id);
    if (retainedKey) {
      setOperationKey(retainedKey); setPending({ key: retainedKey, label: 'Unconfirmed operation' });
      setOperation(null); setLookupEmpty(false); setView('history');
    }
    void loadQueue();
  }, [session, loadQueue]);

  useEffect(() => {
    if (view !== 'history' || !session || !queue) return;
    const controller = new AbortController();
    setAuditLoading(true); setAuditError(''); setAudit([]);
    api.audit(queue.run_id, controller.signal).then(result => { if (!controller.signal.aborted) setAudit([...result].reverse()); }).catch(error => {
      if (isAbort(error) || controller.signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) authenticationExpired();
      else setAuditError(safeError(error));
    }).finally(() => { if (!controller.signal.aborted) setAuditLoading(false); });
    return () => controller.abort();
  }, [view, session, queue?.run_id, detailRefresh, authenticationExpired]);

  async function signIn() {
    if (mutationLock.current) return;
    mutationLock.current = true; setBusy('profile');
    clearSession(); setWorkspaceError('');
    const generation = identityGeneration.current;
    try {
      const result = await api.signIn(profileId);
      if (generation !== identityGeneration.current) return;
      sessionRef.current = result; setSession(result); setToast(null);
    } catch (error) { if (generation === identityGeneration.current) setWorkspaceError(safeError(error)); }
    finally { mutationLock.current = false; setBusy(''); }
  }
  async function handleFailure(error: unknown, context?: PendingOperation) {
    if (isAbort(error)) return;
    if (error instanceof ApiError && error.status === 401) { authenticationExpired(); return; }
    notice(safeError(error), true);
    if (error instanceof ApiError && error.outcomeUnknown && context) {
      if (sessionRef.current) uncertainKeys.current.set(sessionRef.current.actor_id, context.key);
      setPending(context); setOperationKey(context.key); setOperation(null); setLookupEmpty(false);
    }
    if (error instanceof ApiError && error.status === 409) { setSelected({}); setActiveBatch(null); setClaimId(null); await loadQueue(queueRef.current?.run_id); setDetailRefresh(value => value + 1); }
  }
  async function perform<T>(label: string, action: (key: string) => Promise<T>, options?: { key?: string; exportRequest?: ExportRequest; allowPending?: boolean }): Promise<T | undefined> {
    if (mutationLock.current || pending && !options?.allowPending) return;
    mutationLock.current = true; setBusy(label);
    const identity = identityGeneration.current;
    const key = options?.key || newOperationKey();
    const context = { key, label, exportRequest: options?.exportRequest };
    setOperationKey(key); setOperation(null); setLookupEmpty(false);
    try {
      const result = await action(key);
      if (identity !== identityGeneration.current) return;
      if (!options?.allowPending) setPending(null);
      setDetailRefresh(value => value + 1);
      return result;
    } catch (error) { if (identity === identityGeneration.current) await handleFailure(error, context); }
    finally { mutationLock.current = false; if (identity === identityGeneration.current) setBusy(''); }
  }
  async function refreshWorkspace() { setSelected({}); setActiveBatch(null); await loadQueue(queueRef.current?.run_id); setDetailRefresh(value => value + 1); }
  async function changeRun(event: React.FormEvent) {
    event.preventDefault(); if (busy) return;
    batchAbort.current?.abort(); setSelected({}); setActiveBatch(null); setClaimId(null); setAudit([]); setOperation(null);
    await loadQueue(runInput.trim() || undefined); setDetailRefresh(value => value + 1);
  }
  function navigate(next: View) { setView(next); setMobileNav(false); }
  async function openBatch(id: string) {
    batchAbort.current?.abort(); const controller = new AbortController(); batchAbort.current = controller;
    const identity = identityGeneration.current; setBatchLoading(true);
    try { const batch = await api.batch(id, controller.signal); if (!controller.signal.aborted && identity === identityGeneration.current) { setClaimId(null); setActiveBatch(batch); } }
    catch (error) { if (!controller.signal.aborted) await handleFailure(error); }
    finally { if (!controller.signal.aborted && identity === identityGeneration.current) setBatchLoading(false); }
  }
  async function reviewSelected() {
    if (!queue || !Object.keys(selected).length) return;
    const result = await perform('Preparing batch', key => api.snapshot({ run_id: queue.run_id, claim_ids: Object.keys(selected), expected_revisions: { ...selected }, operation_key: key }));
    if (result) { setSelected({}); await loadQueue(queue.run_id); setActiveBatch(result); notice('Exact claim revisions are frozen. Review the batch before recording your decision.'); }
  }
  async function decide(decision: Decision, consent: boolean, reason: Reason | '') {
    if (!activeBatch) return;
    const result = await perform('Recording decision', key => api.decision({ batch_id: activeBatch.batch_id, digest: activeBatch.digest, decision, consent, reason_code: decision === 'approve' ? null : reason as Reason, operation_key: key }));
    if (result) { setActiveBatch(result); await loadQueue(result.run_id); notice(decision === 'approve' ? 'Your personal approval was recorded for this exact batch.' : `The batch was ${decision === 'return' ? 'returned for review' : 'rejected'}.`); }
  }
  async function downloadBatch(batch: Batch, originalKey?: string) {
    const key = originalKey || newOperationKey();
    const body: ExportRequest = { batch_id: batch.batch_id, digest: batch.digest, operation_key: key };
    exportRequests.current.set(key, body);
    const blob = await perform('Preparing export', () => api.export(body), { key, exportRequest: body, allowPending: !!originalKey && operation?.status === 'Complete' });
    if (blob) {
      const url = URL.createObjectURL(blob), anchor = document.createElement('a');
      anchor.href = url; anchor.download = 'wayfarer-approved-demo.xlsx'; document.body.append(anchor); anchor.click(); anchor.remove(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      await loadQueue(batch.run_id); notice('Approved XLSX downloaded. Accounting import and payment release remain separate human confirmations.');
    }
  }
  async function validateClaim(claim: Claim) {
    if (!queue) return;
    const result = await perform('Validating revision', key => api.validate({ run_id: queue.run_id, claim_id: claim.claim_id, expected_revision: claim.revision_token, operation_key: key }));
    if (result) { setSelected({}); await loadQueue(queue.run_id); notice(`Revision ${result.revision} was validated against the current references.`); }
  }
  async function correctClaim(claim: Claim, field: CorrectionField, value: string | number | null, reason: Reason) {
    if (!queue) return;
    const result = await perform('Saving correction', key => api.correct({ run_id: queue.run_id, claim_id: claim.claim_id, patch: { [field]: value }, expected_revision: claim.revision_token, reason_code: reason, operation_key: key }));
    if (result) { setSelected({}); await loadQueue(queue.run_id); notice(`Revision ${result.revision} saved. Validate this revision before batch review.`); }
  }
  async function recordDownstream(event: DownstreamEvent, evidence_ref: string) {
    if (!activeBatch) return;
    const result = await perform('Recording confirmation', key => api.downstream({ batch_id: activeBatch.batch_id, event, evidence_ref, expected_digest: activeBatch.digest, operation_key: key }));
    if (result) { setActiveBatch(result); await loadQueue(result.run_id); notice('Human Accounting confirmation recorded with its evidence reference.'); }
  }
  async function updateContext(patch: Record<string, unknown>) {
    if (!queue) return;
    const result = await perform('Updating references', key => api.context({ run_id: queue.run_id, patch, operation_key: key }));
    if (result) { setSelected({}); setActiveBatch(null); setClaimId(null); await loadQueue(queue.run_id); notice(`Reference update recorded. ${result.revalidation_required} claim revisions now require validation.`); }
  }
  async function checkOperation(key = operationKey) {
    const cleanKey = key.trim(); if (!cleanKey || mutationLock.current) return;
    mutationLock.current = true; setBusy('Checking operation'); setOperation(null); setLookupEmpty(false);
    const identity = identityGeneration.current;
    try {
      const result = await api.operation(cleanKey);
      if (identity !== identityGeneration.current) return;
      setOperation(result); setOperationKey(cleanKey);
      if (['Complete', 'Failed'].includes(result.status) && pending?.key === cleanKey) {
        if (sessionRef.current && uncertainKeys.current.get(sessionRef.current.actor_id) === cleanKey) uncertainKeys.current.delete(sessionRef.current.actor_id);
        setPending(null); setSelected({}); setActiveBatch(null); await loadQueue(queueRef.current?.run_id); setDetailRefresh(value => value + 1);
      } else if (['InProgress', 'OutcomeUnknown'].includes(result.status) && result.actor_id === sessionRef.current?.actor_id) {
        uncertainKeys.current.set(result.actor_id, cleanKey); setPending({ key: cleanKey, label: 'Unconfirmed operation' });
      }
    } catch (error) {
      if (identity !== identityGeneration.current) return;
      if (error instanceof ApiError && error.code === 'OPERATION_NOT_FOUND') setLookupEmpty(true);
      await handleFailure(error);
    } finally { mutationLock.current = false; if (identity === identityGeneration.current) setBusy(''); }
  }
  async function recoverExport() {
    if (!operation || operation.kind !== 'EXPORT') return;
    const key = operation.key;
    const result = await perform('Checking export recovery', () => api.recover(key), { key, allowPending: true });
    if (result) { await checkOperation(key); notice(result.status === 'Complete' ? 'Export recovery is complete. You can download using the original operation key.' : 'Recovery checked. Review the recorded outcome before proceeding.'); }
  }
  async function downloadRecordedExport() {
    if (!operation || operation.status !== 'Complete' || operation.kind !== 'EXPORT') return;
    const recordedBatch = operation.result?.batch_id;
    const request = exportRequests.current.get(operation.key);
    const id = typeof recordedBatch === 'string' ? recordedBatch : request?.batch_id;
    if (!id) return;
    const identity = identityGeneration.current;
    const key = operation.key;
    try { const batch = await api.batch(id); if (identity === identityGeneration.current) await downloadBatch(batch, key); } catch (error) { if (identity === identityGeneration.current) await handleFailure(error); }
  }

  const label = navigation.find(item => item.id === view)?.label || 'Overview';
  const locked = !!busy || !!pending || loading || batchLoading;
  const ready = queue?.claims.filter(claim => eligible(claim, queue)).length || 0;
  const attention = queue?.claims.filter(needsAttention).length || 0;
  const awaitingBatches = queue?.batches.filter(batch => batch.state === 'AwaitingApproval') || [];
  const total = (queue?.claims.reduce((sum, claim) => sum + cents(claim.calculation?.calculated_amount), 0) || 0) / 100;
  const validated = queue?.claims.filter(claim => claim.calculation?.calculated_amount != null).length || 0;
  const metrics: { label: string; value: string | number; note: string; icon: LucideIcon; tone: string }[] = [
    { label: 'Total claims', value: queue?.claims.length || 0, note: 'In the current claim run', icon: FileText, tone: 'neutral' },
    { label: 'Ready to review', value: ready, note: 'Validated and eligible for a new batch', icon: CheckCircle2, tone: 'positive' },
    { label: 'Needs attention', value: attention, note: 'Differences, amendments or required follow-up', icon: AlertCircle, tone: 'warning' },
    { label: 'Calculated total', value: money(total, true), note: `${validated} validated amounts · SGD`, icon: ArrowDownToLine, tone: 'neutral' },
  ];
  return <div className={`app-shell${mobileNav ? ' nav-open' : ''}`}>
    {mobileNav && <button className="sidebar-scrim" aria-label="Close navigation" onClick={() => setMobileNav(false)} />}
    <aside className="sidebar" aria-label="Main navigation"><a className="brand" href="#" onClick={e => { e.preventDefault(); navigate('overview'); }}><span className="brand-mark"><Compass size={23} strokeWidth={1.6} aria-hidden="true" /></span><span>wayfarer<span className="brand-subtitle">FINANCE WORKSPACE</span></span></a><div className="sidebar-section-label">WORKSPACE</div><nav className="sidebar-nav">{navigation.map(item => <button key={item.id} className={`nav-item${view === item.id ? ' is-active' : ''}`} onClick={() => navigate(item.id)} aria-current={view === item.id ? 'page' : undefined}><item.icon size={18} strokeWidth={1.6} aria-hidden="true" /><span>{item.label}</span>{item.id === 'claims' && attention > 0 && <span className="nav-count">{attention}</span>}{item.id === 'batches' && awaitingBatches.length > 0 && <span className="nav-count">{awaitingBatches.length}</span>}</button>)}</nav><div className="sidebar-note"><span className="sidebar-note-icon"><ShieldCheck size={19} aria-hidden="true" /></span><strong>Clarity at every step.</strong><p>Source evidence. Exact calculations. Your final decision.</p></div><div className="sidebar-footer"><span className="demo-dot" /><span>Fictional demo</span><span className="sidebar-version">LOCAL</span></div></aside>
    <main className="workspace"><header className="topbar"><div className="topbar-left"><button className="btn btn-icon btn-ghost mobile-menu" data-workspace-menu aria-label="Open navigation" onClick={() => setMobileNav(true)}><Menu size={20} /></button><div className="breadcrumbs"><span>Finance</span><ChevronRight size={13} aria-hidden="true" /><strong>{label}</strong></div></div><div className="topbar-right"><span className="topbar-date">{date(new Date())} <span>SGT</span></span><div className="profile-switcher"><span className="avatar">{session ? session.display_name.replace('Demo ', '').split(' ').slice(0, 2).map(word => word[0]).join('') : 'DF'}</span><div><label htmlFor="demo-profile" className="sr-only">Demo profile</label><select id="demo-profile" aria-label="Demo profile" value={profileId} onChange={e => setProfileId(e.target.value)} disabled={!!busy || initializing}>{profiles.map(profile => <option key={profile.profile_id} value={profile.profile_id}>{profile.display_name}</option>)}{!profiles.length && <option value="finance">Demo Finance officer</option>}</select><small>{session ? 'Local demo identity' : 'Choose a demo identity'}</small></div><ChevronDown size={13} aria-hidden="true" /><button className="btn btn-ghost profile-action" onClick={signIn} disabled={!!busy || initializing || !profiles.length}>{busy === 'profile' ? 'Connecting…' : session ? 'Switch profile' : 'Enter demo workspace'}</button></div></div></header>
      <div className="workspace-content"><div className="workspace-heading"><div className="page-header"><span className="eyebrow">{view === 'overview' ? 'A LITTLE CLARITY GOES A LONG WAY' : 'FINANCE WORKSPACE'}</span><h1 className="page-title">{view === 'overview' ? <>A clearer view of<br className="title-break" /> every claim<span className="title-dot">.</span></> : label}</h1><p className="page-description">{view === 'overview' ? 'From source evidence to your final decision. Keep every claim moving with confidence.' : view === 'claims' ? 'Review the evidence, understand the calculation, and make the next step clear.' : view === 'batches' ? 'Exact claim revisions, frozen references and a clear record of every decision.' : view === 'history' ? 'Follow the recorded actions and check the outcome of an operation.' : 'The versioned policy, HR and evidence references behind this claim run.'}</p></div>{session && <div className="page-actions"><button className="btn btn-secondary" data-workspace-focus-return onClick={refreshWorkspace} disabled={!!busy || loading}><RefreshCw size={15} className={loading ? 'spin' : ''} aria-hidden="true" />Refresh workspace</button>{view === 'overview' && <button className="btn btn-primary" onClick={() => navigate('claims')}>Review claims<ArrowRight size={16} aria-hidden="true" /></button>}</div>}</div>
      {session && queue && <div className="workspace-context"><span className="context-indicator" /><span>Current run</span><details className="run-picker"><summary className="context-chip">{queue.run_id}<ChevronDown size={12} aria-hidden="true" /></summary><form onSubmit={changeRun} className="run-form"><label className="field">Run reference<input value={runInput} onChange={e => setRunInput(e.target.value)} maxLength={512} disabled={locked} placeholder="Leave blank for latest run" /></label><button className="btn btn-secondary" type="submit" disabled={locked}>Load run</button></form></details><span className="context-divider" /><span>{queue.context.policy_version || 'Policy not recorded'}</span><span className="context-divider" /><span>{queue.context.currency || 'Currency not recorded'}</span><span className="context-note"><ShieldCheck size={13} aria-hidden="true" />Human approval required</span></div>}
      {toast && <div className={`inline-alert workspace-notice${toast.error ? ' is-error' : ' is-success'}`} role={toast.error ? 'alert' : 'status'}>{toast.error ? <AlertCircle size={18} /> : <CheckCircle2 size={18} />}<span>{toast.message}</span><button className="btn btn-icon btn-ghost" aria-label="Dismiss notification" onClick={() => setToast(null)}><X size={15} /></button></div>}
      {pending && <div className="inline-alert operation-warning" role="alert"><AlertCircle size={18} /><div><strong>Check the recorded outcome before continuing.</strong><p>{pending.label} · <code className="operation-key">{pending.key}</code></p></div><button className="btn btn-secondary" onClick={() => { setOperationKey(pending.key); navigate('history'); }} disabled={!!busy}>Check operation</button></div>}
      {initializing ? <div className="panel"><LoadingRows /></div> : !session ? <section className="panel sign-in-panel"><div className="sign-in-icon"><Compass size={35} strokeWidth={1.3} aria-hidden="true" /></div><span className="eyebrow">WELCOME TO WAYFARER</span><h2>Your Finance workspace, in view.</h2><p>Choose a fictional demo profile above, then enter the workspace to review admitted claims and their source evidence.</p>{workspaceError && <div className="inline-alert" role="alert"><AlertCircle size={18} />{workspaceError}</div>}<button className="btn btn-primary" onClick={signIn} disabled={!!busy || !profiles.length}>{busy ? <LoaderCircle className="spin" size={16} /> : <ArrowRight size={16} />}Enter demo workspace</button><span className="sign-in-footnote">Fixed local demo profiles · No production authentication</span></section> : workspaceError ? <section className="panel"><EmptyState title="The workspace couldn’t be loaded" action={<button className="btn btn-secondary" onClick={() => loadQueue(runInput.trim() || undefined)} disabled={loading}>Try loading again</button>}>{workspaceError}</EmptyState></section> : loading && !queue ? <><div className="metric-grid">{Array.from({ length: 4 }, (_, i) => <div key={i} className="metric-card skeleton skeleton-metric" />)}</div><div className="panel"><LoadingRows /></div></> : queue && <>
        {(view === 'overview' || view === 'claims') && <div className="metric-grid">{metrics.map(metric => <article className="metric-card" key={metric.label}><div className="metric-top"><span className="metric-label">{metric.label}</span><span className="metric-icon" data-tone={metric.tone}><metric.icon size={17} strokeWidth={1.6} aria-hidden="true" /></span></div><strong className="metric-value">{metric.value}</strong><span className="metric-note">{metric.note}</span></article>)}</div>}
        {view === 'overview' && <div className="overview-summary"><div className="welcome-banner"><span className="welcome-icon"><CheckCheck size={22} aria-hidden="true" /></span><div><strong>{ready > 0 ? `${ready} claim${ready === 1 ? ' is' : 's are'} ready for a closer look.` : awaitingBatches.length ? `${awaitingBatches.length} batch${awaitingBatches.length === 1 ? ' is' : 'es are'} waiting for a personal decision.` : attention ? `${attention} claim${attention === 1 ? ' needs' : 's need'} your attention.` : 'Your current run is up to date.'}</strong><p>{ready > 0 ? 'Select eligible claims below to prepare an exact review batch.' : awaitingBatches.length ? 'Open a review batch to inspect its exact membership and references.' : attention ? 'Open a claim to review its evidence and resolve the next step.' : 'Review claim details or follow recorded activity at any time.'}</p></div>{awaitingBatches.length > 0 && <button className="btn btn-ghost" onClick={() => navigate('batches')}>View batches<ArrowRight size={15} /></button>}</div></div>}
        {(view === 'overview' || view === 'claims') && <ClaimsTable key={`${session.actor_id}:${queue.run_id}`} queue={queue} session={session} busy={locked} selected={selected} onSelected={setSelected} onReview={reviewSelected} onOpenClaim={id => { setClaimId(id); setActiveBatch(null); }} />}
        {view === 'batches' && <section className="panel"><div className="panel-heading"><div><h2>Review batches <span className="count-badge">{queue.batches.length}</span></h2><p>Each batch preserves its exact claim revisions and calculated totals.</p></div><button className="btn btn-secondary" onClick={() => navigate('claims')}>Select claims<ArrowRight size={15} /></button></div>{queue.batches.length ? <div className="table-wrap"><table className="claims-table"><thead><tr><th>Batch reference</th><th>Created</th><th>Claims</th><th className="amount">Calculated total</th><th>Status</th><th><span className="sr-only">Open batch</span></th></tr></thead><tbody>{queue.batches.map(batch => <tr key={batch.batch_id}><td><button className="row-link batch-id" onClick={() => openBatch(batch.batch_id)} disabled={batchLoading}>{batch.batch_id}</button><small>{batch.created_by}</small></td><td>{date(batch.created_at)}<small>{date(batch.created_at, true).split(', ').slice(-1)[0]} SGT</small></td><td>{batch.members.length}</td><td className="amount calculated-amount">{Object.entries(batch.totals).map(([currency, value]) => `${currency} ${money(value)}`).join(' · ')}</td><td><StatusPill state={batch.state} /></td><td><button className="btn btn-icon btn-ghost" onClick={() => openBatch(batch.batch_id)} disabled={batchLoading} aria-label={`Review ${batch.batch_id}`}><ChevronRight size={17} /></button></td></tr>)}</tbody></table></div> : <EmptyState title="Your next review starts with a claim" action={<button className="btn btn-primary" onClick={() => navigate('claims')}>Go to claims review<ArrowRight size={15} /></button>}>Select eligible validated claims to prepare your first exact review batch.</EmptyState>}</section>}
        {view === 'history' && <><section className="panel operation-panel"><div className="panel-heading"><div><h2>Operation recovery</h2><p>Check the original key when a request’s outcome is uncertain.</p></div><Activity size={20} aria-hidden="true" /></div><div className="operation-body"><form className="operation-form" onSubmit={e => { e.preventDefault(); void checkOperation(); }}><label className="field">Operation key<input className="operation-key" aria-label="Operation key" value={operationKey} onChange={e => { setOperationKey(e.target.value); setOperation(null); setLookupEmpty(false); }} maxLength={256} placeholder="Paste the original operation key" disabled={!!busy} /></label><button className="btn btn-secondary" type="submit" disabled={!!busy || !operationKey.trim()}>Check outcome</button><button className="btn btn-icon btn-ghost" aria-label="Copy operation key" disabled={!operationKey.trim()} onClick={async () => { try { await navigator.clipboard.writeText(operationKey.trim()); notice('Operation key copied.'); } catch { notice('Select and copy the displayed operation key.', true); } }} type="button"><Copy size={16} /></button></form>{operation && <div className="operation-result"><dl className="facts-grid"><div className="fact"><dt>Action</dt><dd>{human(operation.kind)}</dd></div><div className="fact"><dt>Recorded outcome</dt><dd>{human(operation.status)}</dd></div><div className="fact"><dt>Actor</dt><dd>{operation.actor_id}</dd></div><div className="fact"><dt>Run</dt><dd>{operation.scope.run_id || 'Not recorded'}</dd></div></dl><p className="subtle">{operation.status === 'Complete' ? 'The operation completed. The workspace has the recorded result.' : operation.status === 'Failed' ? 'The operation failed. Review the current workspace before starting another action.' : 'The operation has no confirmed final outcome. Keep the original key.'}</p>{operation.kind === 'EXPORT' && session.roles.includes('export') && <div className="button-row"><button className="btn btn-secondary" onClick={recoverExport} disabled={!!busy || operation.actor_id !== session.actor_id}>Check export recovery</button><button className="btn btn-primary" onClick={downloadRecordedExport} disabled={!!busy || operation.status !== 'Complete' || operation.actor_id !== session.actor_id}><ArrowDownToLine size={16} />Download recorded export</button></div>}</div>}{lookupEmpty && pending?.key === operationKey.trim() && <div className="inline-alert"><AlertCircle size={18} /><div><p>No operation was found for this key. Check the current workspace before making a fresh request.</p><button className="btn btn-secondary" disabled={!!busy} onClick={async () => { await refreshWorkspace(); if (queueRef.current) { if (sessionRef.current) uncertainKeys.current.delete(sessionRef.current.actor_id); setPending(null); notice('Workspace refreshed. Review the current state before making another request.'); } }}>Acknowledge and refresh workspace</button></div></div>}</div></section><section className="panel activity-panel"><div className="panel-heading"><div><h2>Recorded activity <span className="count-badge">{audit.length}</span></h2><p>Actions and evidence references from the integrity-checked audit record.</p></div><button className="btn btn-ghost" onClick={() => setDetailRefresh(value => value + 1)} disabled={auditLoading}><RefreshCw size={15} />Refresh activity</button></div>{auditLoading ? <LoadingRows /> : auditError ? <div className="inline-alert" role="alert"><AlertCircle size={18} />{auditError}</div> : audit.length ? <div className="timeline">{audit.map(event => <article className="timeline-item" key={event.sequence}><span className="timeline-icon"><Activity size={15} aria-hidden="true" /></span><div><div className="timeline-heading"><strong>{human(event.action)}</strong><time dateTime={event.at}>{date(event.at, true)} SGT</time></div><p>{event.actor_id}{Array.isArray(event.metadata.claim_ids) && ` · ${event.metadata.claim_ids.length} claims`}{typeof event.metadata.batch_id === 'string' && ` · ${event.metadata.batch_id}`}</p>{typeof event.metadata.reason_code === 'string' && <small>{human(event.metadata.reason_code)}</small>}<details className="audit-details"><summary>Recorded details</summary><dl className="facts-grid">{Object.entries(event.metadata).map(([key, value]) => <div className="fact" key={key}><dt>{human(key)}</dt><dd className={key.includes('digest') || key.includes('key') ? 'mono' : ''}>{Array.isArray(value) ? value.join(', ') : value == null ? 'Not applicable' : typeof value === 'object' ? JSON.stringify(value) : String(value)}</dd></div>)}<div className="fact"><dt>Event fingerprint</dt><dd className="mono">{event.event_hash}</dd></div></dl></details></div></article>)}</div> : <EmptyState title="No activity recorded yet">Actions in this run will appear here after they are recorded.</EmptyState>}</section></>}
        {view === 'references' && <section className="panel reference-panel"><div className="panel-heading"><div><h2>Reference versions</h2><p>The current run’s policy, HR registry and source evidence context.</p></div><ShieldCheck size={22} aria-hidden="true" /></div><div className="reference-body"><ReferenceFacts context={queue.context} digests /><div className="reference-note"><ShieldCheck size={20} aria-hidden="true" /><p>Every batch freezes these references with its exact claim membership. A reference change creates new revisions that must be validated again.</p></div>{session.roles.includes('admin_context') && <ContextEditor busy={locked} onUpdate={updateContext} />}</div></section>}
        <footer className="workspace-footer"><span><Compass size={13} aria-hidden="true" />Wayfarer Finance</span><span>Fictional demonstration <span aria-hidden="true">·</span> Singapore time (SGT)</span></footer>
      </>}
      {batchLoading && <div className="floating-loading" role="status"><LoaderCircle size={17} className="spin" />Loading exact review batch…</div>}
      </div>
    </main>
    {claimId && session && queue && <ClaimDrawer key={`${session.actor_id}:${queue.run_id}:${claimId}`} claimId={claimId} runId={queue.run_id} session={session} refresh={detailRefresh} busy={locked} onClose={() => setClaimId(null)} onAuthenticationError={authenticationExpired} onValidate={validateClaim} onCorrect={correctClaim} />}
    {activeBatch && session && queue && <BatchDialog key={`${session.actor_id}:${activeBatch.batch_id}`} batch={activeBatch} session={session} busy={locked} current={batchIsCurrent(activeBatch, queue)} onClose={() => setActiveBatch(null)} onDecision={decide} onExport={() => downloadBatch(activeBatch)} onDownstream={recordDownstream} />}
  </div>;
}

function ContextEditor({ busy, onUpdate }: { busy: boolean; onUpdate: (patch: Record<string, unknown>) => Promise<void> }) {
  const [field, setField] = useState('policy_version');
  const [value, setValue] = useState('');
  const [error, setError] = useState('');
  const complex = field === 'policy' || field === 'hr_statuses';
  async function submit(event: React.FormEvent) {
    event.preventDefault(); let parsed: unknown = value.trim();
    if (field === 'policy_approved') parsed = value === 'true';
    if (complex) { try { parsed = JSON.parse(value); if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') throw new Error(); } catch { setError('Enter a valid JSON object for this reference.'); return; } }
    setError(''); await onUpdate({ [field]: parsed }); setValue('');
  }
  return <details className="advanced-details context-editor"><summary>Advanced: update demonstration references</summary><p className="subtle">This administrator action invalidates affected approvals and creates unverified claim revisions. Supply an evidenced reference update.</p><form className="form-stack" onSubmit={submit}><label className="field">Reference field<select value={field} onChange={e => { setField(e.target.value); setValue(''); setError(''); }} disabled={busy}>{[['policy_version', 'Policy version'], ['hr_version', 'HR registry version'], ['evidence_version', 'Evidence version'], ['policy_approved', 'Policy approved'], ['currency', 'Currency'], ['rounding', 'Rounding'], ['policy', 'Policy definition (JSON object)'], ['hr_statuses', 'Full HR status registry (JSON object)']].map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label><label className="field">New reference value{field === 'policy_approved' ? <select value={value} onChange={e => setValue(e.target.value)} disabled={busy} required><option value="">Choose reference status</option><option value="true">Approved</option><option value="false">Not approved</option></select> : complex ? <textarea value={value} onChange={e => setValue(e.target.value)} disabled={busy} rows={7} spellCheck={false} required /> : <input value={value} onChange={e => setValue(e.target.value)} maxLength={128} placeholder="Version or reference value" disabled={busy} required />}</label>{error && <p className="form-error" role="alert">{error}</p>}<button className="btn btn-secondary" type="submit" disabled={busy || !value.trim()}>Update references & require revalidation</button></form></details>;
}
