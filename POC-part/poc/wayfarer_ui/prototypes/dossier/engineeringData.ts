import type { AIFlag, EngineeringEvent, ExampleClaim, FlagCategory, FlagStatus } from './types';

export const FLAG_CATEGORY_LABELS: Record<FlagCategory, string> = {
  missed_issue: 'AI missed an issue',
  incorrect_warning: 'AI marked an issue incorrectly',
  wrong_fact: 'Wrong extracted detail or amount',
  other: 'Other AI issue',
};

export const FLAG_STATUS_LABELS: Record<FlagStatus, string> = {
  open: 'Open',
  in_review: 'In review',
  confirmed: 'Confirmed error',
  dismissed: 'Dismissed',
};

const money = (amount: number) => `S$${amount.toFixed(2)}`;

// Reports copy the current fictional claim facts. A report is not a new label,
// a Finance decision, or evidence that an actual model has made an error.
export function createExampleFlags(claims: ExampleClaim[]): AIFlag[] {
  // Leave the first three walkthrough claims unflagged for the officer demo.
  const selected = [claims[4], claims[3], claims[7], claims[8]];
  return selected.flatMap((claim, index): AIFlag[] => {
    if (!claim) return [];
    const shared = {
      id: `SAMPLE-FLAG-${String(index + 1).padStart(3, '0')}`,
      claimId: claim.id,
      claimRevision: claim.revision,
      originalStatus: claim.status,
      claimed: claim.claimed,
      calculated: claim.calculated,
      createdAt: `2026-11-18T09:${String(10 + index * 3).padStart(2, '0')}:00+08:00`,
      queuedForEvaluation: false,
    };
    if (index === 0) return [{
      ...shared, status: 'open', category: 'incorrect_warning', document: 'flight',
      note: 'Fictional officer report: please check whether the midnight warning correctly distinguishes the scheduled and actual departure. This report has not been verified.',
      sourceSummary: `Illustrative flight timing only: scheduled ${claim.scheduled}; actual ${claim.actual}. Original classification and financial values are preserved.`,
      resolution: '',
    }];
    if (index === 1) return [{
      ...shared, status: 'open', category: 'missed_issue', document: 'claim',
      note: 'Fictional officer report: this item was ready to review, but the explanation may omit how assignment days were verified. Please check the evidence link; no model defect has been established.',
      sourceSummary: `Claim form excerpt: ${claim.days} days × ${money(claim.rate)}; submitted total ${money(claim.claimed)}. No identity fields or full document attached.`,
      resolution: '',
    }];
    if (index === 2) return [{
      ...shared, status: 'in_review', category: 'wrong_fact', document: 'passengers',
      note: 'Fictional officer report: please check that the missing passenger summary is described consistently with the on-hold result. This is a review request, not a corrected amount.',
      sourceSummary: 'The illustrative passenger count summary is not supplied. No passenger count is inferred; the calculation remains unavailable.',
      resolution: '',
    }];
    return [{
      ...shared, status: 'confirmed', category: 'other', document: 'flight',
      note: 'Fictional officer report: the source explanation did not clearly distinguish scheduled departure from actual departure.',
      sourceSummary: `Illustrative timing summary: scheduled ${claim.scheduled}; actual ${claim.actual}. Claim ${claim.id}, revision ${claim.revision}; no raw PDF or personal data.`,
      resolution: 'Sample reviewer decision: an explanation issue is confirmed for this fixture only. Original classification, amounts and Finance approval are unchanged. No actual model error has been verified.',
    }];
  });
}

export interface SampleRun {
  id: string;
  at: string;
  modelVersion: string;
  policyVersion: string;
  datasetId: string;
  claims: number;
  inputTokens: number;
  outputTokens: number;
  sampleCostUsd: number;
  status: 'complete' | 'failed' | 'review';
}

export interface SampleEvalCase {
  id: string;
  title: string;
  datasetId: string;
  expectedIssue: boolean;
  predictedIssue: boolean;
  modelVersion: string;
  policyVersion: string;
  note: string;
}

export interface SamplePolicyVersion {
  id: string;
  label: string;
  effectiveAt: string;
  status: 'current' | 'draft' | 'archived';
  summary: string;
}

export interface SamplePrivacyEvent {
  id: string;
  at: string;
  title: string;
  detail: string;
  status: 'passed' | 'review' | 'blocked';
}

export interface SampleModelVersion {
  id: string;
  label: string;
  releasedAt: string;
  status: 'current' | 'previous' | 'needs_review';
  summary: string;
}

export interface SampleDataset {
  id: string;
  label: string;
  split: 'regression';
  cases: number;
  frozenAt: string;
  summary: string;
}

export const RUNS: readonly SampleRun[] = [
  { id: 'SAMPLE-RUN-018', at: '2026-11-18T09:18:00+08:00', modelVersion: 'sample-model-v3', policyVersion: 'sample-policy-v3', datasetId: 'sample-regression-v1', claims: 8, inputTokens: 5320, outputTokens: 1420, sampleCostUsd: 0.12, status: 'complete' },
  { id: 'SAMPLE-RUN-017', at: '2026-11-18T09:02:00+08:00', modelVersion: 'sample-model-v3', policyVersion: 'sample-policy-v3', datasetId: 'sample-regression-v1', claims: 8, inputTokens: 4860, outputTokens: 980, sampleCostUsd: 0.09, status: 'failed' },
  { id: 'SAMPLE-RUN-016', at: '2026-11-18T08:41:00+08:00', modelVersion: 'sample-model-v3', policyVersion: 'sample-policy-v3', datasetId: 'sample-regression-v1', claims: 8, inputTokens: 5180, outputTokens: 1280, sampleCostUsd: 0.11, status: 'review' },
  { id: 'SAMPLE-RUN-015', at: '2026-11-18T08:15:00+08:00', modelVersion: 'sample-model-v2', policyVersion: 'sample-policy-v2', datasetId: 'sample-regression-v1', claims: 8, inputTokens: 5010, outputTokens: 1190, sampleCostUsd: 0.10, status: 'complete' },
];

export const EVAL_CASES: readonly SampleEvalCase[] = [
  { id: 'SAMPLE-EVAL-01', title: 'Scheduled and actual midnight times differ', datasetId: 'sample-regression-v1', expectedIssue: true, predictedIssue: true, modelVersion: 'sample-model-v3', policyVersion: 'sample-policy-v3', note: 'Curated fictional positive: claimed midnight addition is unsupported by the scheduled time.' },
  { id: 'SAMPLE-EVAL-02', title: 'Passenger count document is missing', datasetId: 'sample-regression-v1', expectedIssue: true, predictedIssue: true, modelVersion: 'sample-model-v3', policyVersion: 'sample-policy-v3', note: 'Curated fictional positive: supporting aggregate count is absent.' },
  { id: 'SAMPLE-EVAL-03', title: 'Supplied count summary was incorrectly flagged', datasetId: 'sample-regression-v1', expectedIssue: false, predictedIssue: true, modelVersion: 'sample-model-v3', policyVersion: 'sample-policy-v3', note: 'Curated false positive in this sample evaluation only.' },
  { id: 'SAMPLE-EVAL-04', title: 'Assignment day mismatch went undetected', datasetId: 'sample-regression-v1', expectedIssue: true, predictedIssue: false, modelVersion: 'sample-model-v3', policyVersion: 'sample-policy-v3', note: 'Curated false negative in this sample evaluation only.' },
  { id: 'SAMPLE-EVAL-05', title: 'Daily allowance and assignment days agree', datasetId: 'sample-regression-v1', expectedIssue: false, predictedIssue: false, modelVersion: 'sample-model-v3', policyVersion: 'sample-policy-v3', note: 'Fictional no-issue reference case.' },
  { id: 'SAMPLE-EVAL-06', title: 'Daytime departure has no midnight addition', datasetId: 'sample-regression-v1', expectedIssue: false, predictedIssue: false, modelVersion: 'sample-model-v3', policyVersion: 'sample-policy-v3', note: 'Fictional no-issue reference case.' },
  { id: 'SAMPLE-EVAL-07', title: 'Guide excluded from the aggregate guest count', datasetId: 'sample-regression-v1', expectedIssue: false, predictedIssue: false, modelVersion: 'sample-model-v3', policyVersion: 'sample-policy-v3', note: 'Fictional no-issue reference case.' },
  { id: 'SAMPLE-EVAL-08', title: 'Claimed and calculated amounts agree', datasetId: 'sample-regression-v1', expectedIssue: false, predictedIssue: false, modelVersion: 'sample-model-v3', policyVersion: 'sample-policy-v3', note: 'Fictional no-issue reference case.' },
];

export const POLICY_VERSIONS: readonly SamplePolicyVersion[] = [
  { id: 'sample-policy-v3', label: 'Scheduled departure context', effectiveAt: '2026-11-18T07:00:00+08:00', status: 'current', summary: 'Illustrative reference context uses scheduled outbound departure and a guest count excluding the guide. Read-only sample; no live policy is connected.' },
  { id: 'sample-policy-v4', label: 'Explanation wording revision', effectiveAt: '2026-11-18T12:00:00+08:00', status: 'draft', summary: 'Sample draft clarifies source labels. It is not applied to claims, approved batches or evaluation results.' },
  { id: 'sample-policy-v2', label: 'Previous example reference context', effectiveAt: '2026-11-18T06:00:00+08:00', status: 'archived', summary: 'Historical fictional context for the earlier sample run. Preserved for comparison only.' },
];

export const PRIVACY_EVENTS: readonly SamplePrivacyEvent[] = [
  { id: 'SAMPLE-PRIVACY-04', at: '2026-11-18T09:20:00+08:00', title: 'Raw document attachment blocked', detail: 'Simulated privacy event: a full-document attachment was rejected. The sample flag contains a minimized source summary only.', status: 'blocked' },
  { id: 'SAMPLE-PRIVACY-03', at: '2026-11-18T09:12:00+08:00', title: 'Summary projection checked', detail: 'Sample check found only claim revision, amounts and a short source summary. No traveller identity fields are part of these fixtures.', status: 'passed' },
  { id: 'SAMPLE-PRIVACY-02', at: '2026-11-18T08:58:00+08:00', title: 'Retention policy is not connected', detail: 'Prototype readiness item: production retention and deletion controls are not connected. This is not a production compliance assessment.', status: 'review' },
  { id: 'SAMPLE-PRIVACY-01', at: '2026-11-18T08:32:00+08:00', title: 'Aggregate passenger example inspected', detail: 'Fictional document uses counts only. No passenger names, passports or contact details were supplied.', status: 'passed' },
];

export const MODEL_VERSIONS: readonly SampleModelVersion[] = [
  { id: 'sample-model-v3', label: 'Example extractor v3', releasedAt: '2026-11-18T07:30:00+08:00', status: 'current', summary: 'Fixture model identifier used by the current sample evaluation. It does not name or call a deployed provider.' },
  { id: 'sample-model-v4', label: 'Example extractor v4 candidate', releasedAt: '2026-11-18T09:10:00+08:00', status: 'needs_review', summary: 'Unreleased sample candidate awaiting separate labeled evaluation and reviewer approval. No automatic deployment or training.' },
  { id: 'sample-model-v2', label: 'Example extractor v2', releasedAt: '2026-11-18T05:30:00+08:00', status: 'previous', summary: 'Previous fictional identifier retained for sample run history.' },
];

export const DATASETS: readonly SampleDataset[] = [
  { id: 'sample-regression-v1', label: 'Dossier illustrative regression cases', split: 'regression', cases: EVAL_CASES.length, frozenAt: '2026-11-18T07:45:00+08:00', summary: 'Eight openly displayed, hand-labeled fictional examples. These are regression fixtures, not an unseen holdout or a training dataset.' },
];

export const DATASET_CANDIDATES: readonly {
  id: string; title: string; labelStatus: 'unreviewed'; expectedIssue: null; source: 'sample_fixture';
}[] = [
  { id: 'SAMPLE-CANDIDATE-01', title: 'Compare a revised timing explanation', labelStatus: 'unreviewed', expectedIssue: null, source: 'sample_fixture' },
  { id: 'SAMPLE-CANDIDATE-02', title: 'Review a missing-summary wording case', labelStatus: 'unreviewed', expectedIssue: null, source: 'sample_fixture' },
];

export const DATASET_READINESS = {
  unreviewedLabels: DATASET_CANDIDATES.filter(candidate => candidate.labelStatus === 'unreviewed').length,
  holdoutConnected: false,
};

export const COST_BUDGET: { limitUsd: number; warningThreshold: number; period: string; currency: 'USD' } = {
  limitUsd: 0.50, warningThreshold: 0.8, period: '18 Nov 2026 · sample day', currency: 'USD',
};

export function createExampleEngineeringEvents(): EngineeringEvent[] {
  return [
    { id: 'SAMPLE-EVENT-04', at: '2026-11-18T09:22:00+08:00', title: 'Sample review reports are waiting', detail: 'Three fictional officer reports are open or in review. A report is not a verified evaluation label.', unread: true },
    { id: 'SAMPLE-EVENT-03', at: '2026-11-18T09:20:00+08:00', title: 'Sample attachment control blocked a file', detail: 'See the simulated privacy event. No raw document was retained or transmitted by this prototype.', unread: true },
    { id: 'SAMPLE-EVENT-02', at: '2026-11-18T09:18:00+08:00', title: 'Sample cost warning threshold reached', detail: 'Illustrative run costs total US$0.42 against a US$0.50 sample budget. These are fixtures, not actual provider charges.', unread: true },
    { id: 'SAMPLE-EVENT-01', at: '2026-11-18T09:10:00+08:00', title: 'Sample model candidate needs review', detail: 'The v4 fixture identifier has no connected deployment. Evaluation and release review remain separate.', unread: false },
  ];
}
