export type Role = 'read' | 'intake' | 'correct' | 'validate' | 'batch_create' | 'approve' | 'return' | 'reject' | 'export' | 'reconcile' | 'admin_context';
export interface Profile { profile_id: string; display_name: string; roles: Role[]; identity_mode: string }
export interface Session { actor_id: string; display_name: string; roles: Role[]; is_human: boolean; identity_mode: string }
export interface References {
  policy_version?: string; policy_digest?: string; policy_approved?: boolean;
  hr_version?: string; hr_digest?: string; evidence_version?: string;
  currency?: string; rounding?: string; classification?: string;
  applicability?: unknown; context_digest?: string;
}
export interface Citation { field: string; document: string; page: number | null; quote: string }
export interface ClaimInput {
  claim_id: string; tour_code: string; tour_leader_id?: string; days?: number | null;
  region?: string; hr_status?: string | null; scheduled_departure?: string | null;
  rooming_guests?: number | null; claimed_amount?: string | null; ops_status?: string | null;
  ops_daily_rate?: string | null; ops_total?: string | null; replaces_claim_id?: string | null;
  citations?: Citation[]; issues?: string[];
}
export interface Calculation {
  status: string; claimed_amount: string | null; calculated_amount: string | null;
  delta: string | null; daily_rate?: string; policy_version?: string;
  line_items: { rule: string; description: string; amount: string }[];
  reasons: string[]; citations: Citation[]; superseded_by?: string;
}
export interface Revision { input: ClaimInput; source_versions: References; actor_id: string; reason_code: string; manual_fields?: string[]; revision: number; created_at: string }
export interface Claim {
  claim_id: string; tour_code: string; revision: number; revision_token: string;
  material_fingerprint: string; state: string; input: ClaimInput; calculation: Calculation | null;
  source_versions: References; manual_fields: string[]; reconciliation_required: boolean;
  revisions?: Revision[];
}
export interface BatchMember { claim_id: string; tour_code: string; revision: number; material_fingerprint: string; claimed_amount: string | null; calculated_amount: string; currency: string }
export interface Batch {
  batch_id: string; run_id: string; members: BatchMember[]; totals: Record<string, string>;
  context: References; template_version: string; created_by: string; created_at: string;
  digest: string; state: string;
  approval: { actor_id: string; display_name: string; approved_at: string; snapshot_digest: string } | null;
  decision: { actor_id: string; display_name: string; decision: string; reason_code: string | null; recorded_at: string; snapshot_digest: string } | null;
  downstream: { event: string; evidence_ref: string; actor_id: string; recorded_at: string }[];
}
export interface Queue { run_id: string; context: References; claims: Claim[]; batches: Batch[]; identity_mode: string }
export interface AuditEvent { run_id: string; action: string; actor_id: string; at: string; metadata: Record<string, unknown>; previous_hash: string; sequence: number; event_hash: string }
export interface Operation { key: string; kind: string; actor_id: string; scope: { run_id?: string; claim_ids?: string[] }; request_fingerprint: string; status: 'InProgress' | 'OutcomeUnknown' | 'Complete' | 'Failed'; result: Record<string, unknown> | null }
export type Reason = 'EVIDENCE_CORRECTION' | 'EVIDENCE_REQUIRED' | 'POLICY_REVIEW' | 'DUPLICATE_CLAIM' | 'OTHER_REVIEW' | 'REFERENCE_CHANGE' | 'STATUS_RECONCILIATION' | 'OPS_REVIEW';
export type Decision = 'approve' | 'return' | 'reject';
export type CorrectionField = 'days' | 'hr_status' | 'scheduled_departure' | 'rooming_guests' | 'claimed_amount' | 'ops_status' | 'ops_daily_rate' | 'ops_total';
export type DownstreamEvent = 'IMPORT_CONFIRMED' | 'IMPORT_OUTCOME_UNKNOWN' | 'NOT_IMPORTED_CONFIRMED' | 'CORRECTION_RECONCILED' | 'PAYMENT_RELEASE_CONFIRMED';
export interface ExportRequest { batch_id: string; digest: string; operation_key: string }
