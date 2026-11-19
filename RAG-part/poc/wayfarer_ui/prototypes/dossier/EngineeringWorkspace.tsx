import { useEffect, useMemo, useState } from 'react';
import { Activity, ArrowLeft, ArrowRight, Check, CircleAlert, ClipboardCheck, Coins, Database, FileCheck2, Flag, FlaskConical, Layers3, LockKeyhole, Play, ShieldCheck } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import type { EngineeringWorkspaceProps } from './types';
import { FlagsPanel } from './FlagsPanel';
import { COST_BUDGET, DATASETS, DATASET_CANDIDATES, DATASET_READINESS, EVAL_CASES, MODEL_VERSIONS, POLICY_VERSIONS, PRIVACY_EVENTS, RUNS } from './engineeringData';

type Panel = 'overview' | 'flags' | 'cost' | 'evaluations' | 'runs' | 'quality' | 'datasets' | 'models' | 'policies' | 'privacy' | 'activity';
const modules: { id: Exclude<Panel, 'overview'>; label: string; caption: string; icon: LucideIcon }[] = [
  { id: 'flags', label: 'Flags', caption: 'Feedback from Finance', icon: Flag },
  { id: 'cost', label: 'Cost', caption: 'Usage & budget estimates', icon: Coins },
  { id: 'evaluations', label: 'Evaluations', caption: 'Issue precision & recall', icon: FlaskConical },
  { id: 'runs', label: 'Runs', caption: 'Processing & failures', icon: Play },
  { id: 'quality', label: 'Data quality', caption: 'Missing evidence & holds', icon: ClipboardCheck },
  { id: 'datasets', label: 'Datasets', caption: 'Labels & evaluation candidates', icon: Database },
  { id: 'models', label: 'Models', caption: 'Versions needing review', icon: Layers3 },
  { id: 'policies', label: 'Policies', caption: 'Rules & draft changes', icon: FileCheck2 },
  { id: 'privacy', label: 'Privacy', caption: 'Controls & blocked events', icon: ShieldCheck },
  { id: 'activity', label: 'Activity', caption: 'Updates in this workspace', icon: Activity },
];
const money = (value: number) => `US$${value.toFixed(2)}`;
const integer = (value: number) => value.toLocaleString('en-SG');
const percent = (value: number | null) => value === null ? '—' : `${Math.round(value * 100)}%`;
const label = (value: string) => value.replaceAll('_', ' ').replace(/^./, character => character.toUpperCase());
const time = (value: string) => {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : new Intl.DateTimeFormat('en-SG', { timeZone: 'Asia/Singapore', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }).format(parsed);
};
function State({ children, tone = 'neutral' }: { children: React.ReactNode; tone?: 'neutral' | 'warning' | 'positive' }) {
  return <span className={`eng-state eng-state-${tone}`}>{children}</span>;
}
function Metrics({ items }: { items: { label: string; value: string | number; note?: string }[] }) {
  return <dl className="eng-metrics">{items.map(item => <div key={item.label}><dt>{item.label}</dt><dd className="numeric">{item.value}</dd>{item.note && <p>{item.note}</p>}</div>)}</dl>;
}
function Empty({ children }: { children: React.ReactNode }) { return <div className="eng-empty">{children}</div>; }

export function EngineeringWorkspace({ claims, flags, onUpdateFlag, events, onMarkEventsRead, homeVersion }: EngineeringWorkspaceProps) {
  const [panel, setPanel] = useState<Panel>('overview');
  useEffect(() => setPanel('overview'), [homeVersion]);
  const evals = useMemo(() => {
    const tp = EVAL_CASES.filter(item => item.expectedIssue && item.predictedIssue).length;
    const fp = EVAL_CASES.filter(item => !item.expectedIssue && item.predictedIssue).length;
    const fn = EVAL_CASES.filter(item => item.expectedIssue && !item.predictedIssue).length;
    const tn = EVAL_CASES.filter(item => !item.expectedIssue && !item.predictedIssue).length;
    return { tp, fp, fn, tn, precision: tp + fp ? tp / (tp + fp) : null, recall: tp + fn ? tp / (tp + fn) : null };
  }, []);
  const totalCost = RUNS.reduce((sum, run) => sum + run.sampleCostUsd, 0);
  const totalInput = RUNS.reduce((sum, run) => sum + run.inputTokens, 0);
  const totalOutput = RUNS.reduce((sum, run) => sum + run.outputTokens, 0);
  const budgetFraction = COST_BUDGET.limitUsd > 0 ? totalCost / COST_BUDGET.limitUsd : 0;
  const confirmed = flags.filter(flag => flag.status === 'confirmed');
  const candidates = confirmed.filter(flag => flag.queuedForEvaluation);
  const holds = claims.filter(claim => claim.status === 'hold');
  const unread = events.filter(event => event.unread).length;
  const counts: Record<Exclude<Panel, 'overview'>, number> = {
    flags: flags.filter(flag => flag.status === 'open' || flag.status === 'in_review').length,
    cost: budgetFraction >= COST_BUDGET.warningThreshold ? 1 : 0,
    evaluations: evals.fp + evals.fn,
    runs: RUNS.filter(run => run.status === 'failed' || run.status === 'review').length,
    quality: holds.length,
    datasets: confirmed.filter(flag => !flag.queuedForEvaluation).length + DATASET_READINESS.unreviewedLabels + (DATASET_READINESS.holdoutConnected ? 0 : 1),
    models: MODEL_VERSIONS.filter(model => model.status === 'needs_review').length,
    policies: POLICY_VERSIONS.filter(policy => policy.status === 'draft').length,
    privacy: PRIVACY_EVENTS.filter(event => event.status === 'blocked' || event.status === 'review').length,
    activity: unread,
  };
  const active = modules.find(module => module.id === panel);
  function open(next: Panel) { setPanel(next); }
  return <main className="engineering-workspace">
    <header className="engineering-header"><div className="eng-header-title">{panel !== 'overview' && <button className="button subtle eng-back" onClick={() => open('overview')}><ArrowLeft size={15} />Overview</button>}<div><div className="eng-heading-line"><h1>{panel === 'overview' ? 'AI Engineer' : active?.label}</h1><span className="eng-sample-label">Sample telemetry</span></div><p>{panel === 'overview' ? 'Review feedback, evaluate changes and follow the processing record.' : active?.caption}</p></div></div>{panel === 'activity' && <button className="button" onClick={onMarkEventsRead} disabled={!unread}><Check size={15} />Mark all read</button>}</header>
    <div className={`engineering-body${panel === 'overview' ? ' engineering-overview' : ''}`} key={panel}>
      {panel === 'overview' && <div className="engineering-grid" aria-label="Engineering workspace modules">{modules.map(module => <button className="engineering-tile" data-module={module.id} key={module.id} onClick={() => open(module.id)} aria-description={counts[module.id] ? `${counts[module.id]} ${counts[module.id] === 1 ? 'item needs' : 'items need'} attention` : 'No outstanding items'}>
        {counts[module.id] > 0 && <span className="eng-tile-badge numeric">{counts[module.id]}</span>}
        <span className="eng-tile-icon"><module.icon size={27} strokeWidth={1.5} aria-hidden="true" /></span><strong>{module.label}</strong><span className="eng-tile-caption">{module.caption}</span><ArrowRight className="eng-tile-arrow" size={14} aria-hidden="true" />
      </button>)}</div>}

      {panel === 'flags' && <FlagsPanel flags={flags} onUpdateFlag={onUpdateFlag} />}

      {panel === 'cost' && <div className="eng-panel"><p className="eng-context-note">Illustrative US-dollar estimates from the sample runs below. These are not billing records, and no provider API is connected.</p><Metrics items={[{ label: 'Sample estimate', value: money(totalCost), note: COST_BUDGET.period }, { label: 'Example budget', value: money(COST_BUDGET.limitUsd), note: `${percent(budgetFraction)} used` }, { label: 'Input / output tokens', value: `${integer(totalInput)} / ${integer(totalOutput)}` }]} />{counts.cost > 0 && <div className="eng-inline-alert"><CircleAlert size={17} /><span>{budgetFraction >= 1 ? 'The example budget has been exceeded.' : `The sample estimate has reached the ${Math.round(COST_BUDGET.warningThreshold * 100)}% budget warning threshold.`}</span></div>}<div className="eng-section-heading"><h2>Estimate by run</h2><span>{RUNS.length} sample runs</span></div><div className="eng-table-wrap"><table className="eng-table"><thead><tr><th>Run</th><th>Model</th><th className="eng-number">Input tokens</th><th className="eng-number">Output tokens</th><th className="eng-number">Estimate · USD</th></tr></thead><tbody>{RUNS.map(run => <tr key={run.id}><td><strong>{run.id}</strong><small>{time(run.at)} SGT</small></td><td>{run.modelVersion}</td><td className="eng-number">{integer(run.inputTokens)}</td><td className="eng-number">{integer(run.outputTokens)}</td><td className="eng-number">{money(run.sampleCostUsd)}</td></tr>)}</tbody></table></div></div>}

      {panel === 'evaluations' && <div className="eng-panel"><p className="eng-context-note">Results below are derived from {EVAL_CASES.length} visible, developer-authored sample labels. They are not an independent holdout evaluation. A positive label means an issue requires review.</p><Metrics items={[{ label: 'Issue precision', value: percent(evals.precision), note: `${evals.tp} true positives / ${evals.tp + evals.fp} predicted issues` }, { label: 'Issue recall', value: percent(evals.recall), note: `${evals.tp} true positives / ${evals.tp + evals.fn} labeled issues` }, { label: 'Mismatches to inspect', value: counts.evaluations, note: `${evals.fp} false positives · ${evals.fn} false negatives` }]} /><div className="eng-section-heading"><h2>Labeled sample cases</h2><span>{evals.tp} TP · {evals.fp} FP · {evals.fn} FN · {evals.tn} TN</span></div><div className="eng-table-wrap"><table className="eng-table"><thead><tr><th>Case</th><th>Expected</th><th>Observed</th><th>Result</th></tr></thead><tbody>{EVAL_CASES.map(item => <tr key={item.id}><td><strong>{item.title}</strong><small>{item.id} · {item.datasetId}</small><p className="eng-cell-note">{item.note}</p></td><td>{item.expectedIssue ? 'Issue' : 'No issue'}</td><td>{item.predictedIssue ? 'Issue' : 'No issue'}</td><td><State tone={item.expectedIssue === item.predictedIssue ? 'positive' : 'warning'}>{item.expectedIssue === item.predictedIssue ? 'Matches label' : item.expectedIssue ? 'Missed issue' : 'Incorrect warning'}</State></td></tr>)}</tbody></table></div><p className="eng-footnote">Confirmed Finance flags can be queued as future evaluation candidates. They do not automatically alter these scores or train a model.</p></div>}

      {panel === 'runs' && <div className="eng-panel"><Metrics items={[{ label: 'Sample runs', value: RUNS.length }, { label: 'Failed runs', value: RUNS.filter(run => run.status === 'failed').length }, { label: 'Claims in sample runs', value: RUNS.reduce((sum, run) => sum + run.claims, 0) }]} /><div className="eng-section-heading"><h2>Processing record</h2><span>Sample telemetry · SGT</span></div><div className="eng-table-wrap"><table className="eng-table"><thead><tr><th>Run / received</th><th>Versions</th><th>Dataset</th><th className="eng-number">Claims</th><th>Status</th></tr></thead><tbody>{RUNS.map(run => <tr key={run.id}><td><strong>{run.id}</strong><small>{time(run.at)} SGT</small></td><td>{run.modelVersion}<small>{run.policyVersion}</small></td><td>{run.datasetId}</td><td className="eng-number">{run.claims}</td><td><State tone={run.status === 'failed' || run.status === 'review' ? 'warning' : 'positive'}>{label(run.status)}</State></td></tr>)}</tbody></table></div><p className="eng-footnote">This is a local sample record. Opening this panel does not start, retry or change a processing run.</p></div>}

      {panel === 'quality' && <div className="eng-panel"><Metrics items={[{ label: 'Example claims', value: claims.length }, { label: 'On hold', value: holds.length, note: 'Supporting evidence is missing' }, { label: 'Check differences', value: claims.filter(claim => claim.status === 'difference').length, note: 'Officer review is still required' }]} /><div className="eng-section-heading"><h2>Claims missing supporting evidence</h2><span>Showing {Math.min(12, holds.length)} of {holds.length}</span></div>{holds.length ? <div className="eng-table-wrap"><table className="eng-table"><thead><tr><th>Claim</th><th>Tour / guide</th><th>Source gap</th><th>Calculation</th></tr></thead><tbody>{holds.slice(0, 12).map(claim => <tr key={claim.id}><td><strong>{claim.id}</strong><small>Revision {claim.revision}</small></td><td>{claim.destination}<small>{claim.tourCode} · {claim.guide}</small></td><td>Passenger count summary</td><td><State tone="warning">On hold</State></td></tr>)}</tbody></table></div> : <Empty>No supporting-document holds in the current examples.</Empty>}<p className="eng-footnote">These are source-data gaps, not an AI accuracy score. The Finance officer retains personal approval of every claim.</p></div>}

      {panel === 'datasets' && <div className="eng-panel"><Metrics items={[{ label: 'Queued evaluation candidates', value: candidates.length, note: 'Confirmed Finance feedback only' }, { label: 'Labels awaiting review', value: DATASET_READINESS.unreviewedLabels }, { label: 'Independent holdout', value: DATASET_READINESS.holdoutConnected ? 'Connected' : 'Not connected' }]} /><p className="eng-context-note">Candidates are kept separate from the labeled examples. Queuing a confirmed flag does not add a label, change evaluation results or start training.</p><div className="eng-section-heading"><h2>Confirmed Finance feedback</h2><span>{confirmed.length} confirmed flags</span></div>{confirmed.length ? <div className="eng-table-wrap"><table className="eng-table"><thead><tr><th>Claim / flag</th><th>Confirmed finding</th><th>Candidate state</th><th><span className="sr-only">Action</span></th></tr></thead><tbody>{confirmed.map(flag => <tr key={flag.id}><td><strong>{flag.claimId}</strong><small>{flag.id} · revision {flag.claimRevision}</small></td><td>{flag.resolution || flag.note}</td><td><State tone={flag.queuedForEvaluation ? 'positive' : 'warning'}>{flag.queuedForEvaluation ? 'Queued for evaluation' : 'Not queued'}</State></td><td>{!flag.queuedForEvaluation && <button className="button" onClick={() => onUpdateFlag(flag.id, { queuedForEvaluation: true })}>Queue candidate</button>}</td></tr>)}</tbody></table></div> : <Empty>Confirmed officer flags will appear here. <button className="eng-text-link" onClick={() => open('flags')}>Review flags<ArrowRight size={13} /></button></Empty>}<div className="eng-section-heading"><h2>Sample dataset register</h2></div><div className="eng-table-wrap"><table className="eng-table"><thead><tr><th>Dataset</th><th>Split</th><th className="eng-number">Labeled cases</th><th>Frozen</th></tr></thead><tbody>{DATASETS.map(dataset => <tr key={dataset.id}><td><strong>{dataset.label}</strong><small>{dataset.id}</small><p className="eng-cell-note">{dataset.summary}</p></td><td>{label(dataset.split)}</td><td className="eng-number">{dataset.cases}</td><td>{time(dataset.frozenAt)}</td></tr>)}</tbody></table></div><div className="eng-section-heading"><h2>Unreviewed sample labels</h2><span>{DATASET_CANDIDATES.length} candidates</span></div><div className="eng-record-list">{DATASET_CANDIDATES.map(item => <div className="eng-record" key={item.id}><div><strong>{item.title}</strong><p>{item.id} · Expected label not supplied</p></div><State tone="warning">Unreviewed</State></div>)}</div><div className="eng-inline-alert"><LockKeyhole size={16} /><span>{DATASET_READINESS.holdoutConnected ? 'A holdout connection is recorded.' : 'No independent holdout is connected. These exposed examples cannot demonstrate held-out performance.'}</span></div></div>}

      {panel === 'models' && <div className="eng-panel"><Metrics items={[{ label: 'Model versions', value: MODEL_VERSIONS.length }, { label: 'Need engineering review', value: counts.models }, { label: 'Current versions', value: MODEL_VERSIONS.filter(model => model.status === 'current').length }]} /><div className="eng-section-heading"><h2>Model version register</h2><span>Sample configuration</span></div><div className="eng-record-list">{MODEL_VERSIONS.map(model => <article className="eng-record" key={model.id}><div><h2>{model.label}</h2><p>{model.id} · {time(model.releasedAt)}</p><p className="eng-record-description">{model.summary}</p><small>{RUNS.filter(run => run.modelVersion === model.id).length} sample runs reference this version</small></div><State tone={model.status === 'needs_review' ? 'warning' : 'neutral'}>{label(model.status)}</State></article>)}</div><p className="eng-footnote">Version review here is informational. No deployment, provider configuration or training action is available from this prototype.</p></div>}

      {panel === 'policies' && <div className="eng-panel"><Metrics items={[{ label: 'Policy versions', value: POLICY_VERSIONS.length }, { label: 'Drafts to review', value: counts.policies }, { label: 'Current policy', value: POLICY_VERSIONS.find(policy => policy.status === 'current')?.id || 'None' }]} /><div className="eng-record-list">{POLICY_VERSIONS.map(policy => <article className="eng-record" key={policy.id}><div><h2>{policy.label}</h2><p>{policy.id} · Effective {time(policy.effectiveAt)}</p><p className="eng-record-description">{policy.summary}</p></div><State tone={policy.status === 'draft' ? 'warning' : 'neutral'}>{label(policy.status)}</State></article>)}</div><p className="eng-footnote">Drafts are separate from the current example rules. Viewing a draft does not change a claim, reference version or Finance decision.</p></div>}

      {panel === 'privacy' && <div className="eng-panel"><Metrics items={[{ label: 'Control events', value: PRIVACY_EVENTS.length }, { label: 'Blocked events', value: PRIVACY_EVENTS.filter(event => event.status === 'blocked').length }, { label: 'Awaiting review', value: PRIVACY_EVENTS.filter(event => event.status === 'review').length }]} /><div className="eng-section-heading"><h2>Privacy control record</h2><span>Synthetic examples only</span></div><div className="eng-record-list">{PRIVACY_EVENTS.map(event => <article className="eng-record" key={event.id}><div><h2>{event.title}</h2><p>{time(event.at)} SGT · {event.id}</p><p className="eng-record-description">{event.detail}</p></div><State tone={event.status === 'blocked' || event.status === 'review' ? 'warning' : 'positive'}>{label(event.status)}</State></article>)}</div><p className="eng-footnote">No source archive, personal records or external service is connected. This panel illustrates recorded control outcomes.</p></div>}

      {panel === 'activity' && <div className="eng-panel"><div className="eng-section-heading"><h2>Workspace activity</h2><span>{unread} unread · {events.length} total</span></div>{events.length ? <div className="eng-event-list">{events.map(event => <article className={`eng-event${event.unread ? ' is-unread' : ''}`} key={event.id}><span className="eng-event-dot" aria-hidden="true" /><div><div className="eng-event-heading"><h2>{event.title}</h2>{event.unread && <State>Unread</State>}</div><p>{event.detail}</p><time dateTime={event.at}>{time(event.at)} SGT</time></div></article>)}</div> : <Empty>No workspace activity has been recorded.</Empty>}</div>}
    </div>
  </main>;
}

export default EngineeringWorkspace;
