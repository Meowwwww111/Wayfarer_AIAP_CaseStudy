import type { Claim, ClaimInput, Calculation, Revision, Queue, Batch, AuditEvent } from '../src/types';
export type { Batch, Calculation } from '../src/types';
export interface SourceBlock { locator: string; text: string; fields: string[] }
export interface SourceDocument { document_id: string; name: string; digest: string; state: 'Available' | 'Missing' | 'Unreadable' | 'Replaced'; kind: string; pages: number; original?: { digest: string; media_type: 'application/pdf'; size: number } }
export interface DocumentManifest { revision_token: string; documents: SourceDocument[] }
export interface DocumentContent { document_id: string; digest: string; name: string; kind: string; projection: string; pages: { page: number; blocks: SourceBlock[] }[] }
export interface SourceTarget { page?: number; field?: string; documentId?: string; locator?: string }
export interface DocumentPosition { zoom: number; scrollTop: number; scrollLeft?: number; fit?: boolean }
export interface DocumentWorkspaceState { selectedId?: string; compareId?: string; comparison?: boolean; documents?: Record<string, DocumentPosition> }
export interface DocumentWorkspaceProps { claimInput?: ClaimInput; runId: string; claimId: string; revisionToken: string; state: DocumentWorkspaceState; onStateChange: (state: DocumentWorkspaceState) => void; sourceTarget?: SourceTarget; onContentError?: (message: string) => void }
export interface ClaimRevision extends Revision { calculation: Calculation | null; changes?: { field: string; before: unknown; after: unknown }[] }
export interface ClaimView extends Omit<Claim, 'revisions'> { payment_family_id?: string; payment_review?: { token: string; new_payment: string; new_recovery: string; net_paid: string; blockers: string[] }; payment_status?: string; payment_approved?: boolean; run_id: string; received_at?: string; destination?: string; assessment: 'ready' | 'difference' | 'hold'; active_flags: number; active_batch: Batch | null; handoff: string; duplicates: { claim_id: string; reason: string }[]; revisions?: ClaimRevision[]; changes?: { field: string; before: unknown; after: unknown }[]; documents?: SourceDocument[]; timeline?: AuditEvent[]; candidates?: Record<string, unknown>[] }
export interface QueueView extends Omit<Queue, 'claims'> { claims: ClaimView[] }
