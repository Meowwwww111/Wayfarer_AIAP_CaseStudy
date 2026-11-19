import type { AuditEvent, Batch, Claim, CorrectionField, Decision, DownstreamEvent, ExportRequest, Operation, Profile, Queue, Reason, Session } from './types';

// Only these messages can cross the error boundary. Server exception text is never rendered.
const messages = {
  AUTHENTICATION_REQUIRED: 'Choose a demo profile to continue. Your previous session may have ended.',
  PERMISSION_DENIED: 'This demo profile does not have permission for that action.',
  SCOPE_DENIED: 'This record is outside this profile’s permitted workspace.',
  HUMAN_ACTION_REQUIRED: 'A human Finance profile is required for this decision.',
  LOCAL_SESSION_REQUIRED: 'The workspace security token has expired. Reload the page to continue.',
  LOCAL_HOST_REQUIRED: 'Open this workspace from its local server address.',
  INVALID_PROFILE: 'That demo profile is unavailable. Choose another profile.',
  RUN_NOT_FOUND: 'No admitted claim run was found. Check the run reference or load the latest run.',
  CLAIM_NOT_FOUND: 'This claim is no longer available in this workspace.',
  BATCH_NOT_FOUND: 'This review batch could not be found.',
  STALE_REVISION: 'A claim changed while you were reviewing. The workspace has refreshed; select the current revisions again.',
  STALE_SNAPSHOT: 'This batch has changed or its references are out of date. Review the current workspace before continuing.',
  CLAIM_ALREADY_BATCHED: 'A selected claim is already in an active review batch. Review its existing batch.',
  CLAIM_NOT_READY: 'A selected claim needs validation or further information before batch review.',
  RECONCILIATION_REQUIRED: 'Accounting reconciliation is required before this claim can enter another batch.',
  REVALIDATION_REQUIRES_UNVERIFIED_REVISION: 'This revision has already been validated. Refresh to see its current status.',
  APPROVAL_REQUIRED: 'This exact batch needs personal approval before it can be exported.',
  CONSENT_REQUIRED: 'Confirm your personal review before approving this exact batch.',
  REASON_REQUIRED: 'Choose a review reason before recording this decision.',
  BATCH_NOT_AWAITING_APPROVAL: 'A decision has already been recorded for this batch. Refresh to see the result.',
  EXPORT_OUTCOME_UNKNOWN: 'The export outcome needs checking. Keep the original operation key and use recovery before downloading again.',
  OUTCOME_UNKNOWN: 'The operation outcome is uncertain. Check its original operation key before taking further action.',
  OPERATION_IN_PROGRESS: 'The original operation is still in progress. Check its operation key for the recorded outcome.',
  OPERATION_CONFLICT: 'This operation key is already bound to a different request. Check its recorded outcome.',
  OPERATION_NOT_FOUND: 'No recorded operation was found for this key. Keep the key if a connection was interrupted.',
  EXPORT_INTEGRITY: 'The export could not be verified. Check the original operation and resolve the artifact before downloading.',
  AUDIT_INTEGRITY: 'The activity record could not be verified. No unverified activity is displayed.',
  STATE_UNAVAILABLE: 'The workspace state is temporarily unavailable. Refresh to check its current state.',
  DOWNSTREAM_TRANSITION_DENIED: 'That confirmation does not apply to the batch’s current state.',
  EVIDENCE_REUSED: 'This evidence reference has already been recorded for the batch.',
  INVALID_DOWNSTREAM_EVIDENCE: 'Use a valid evidence reference: letters, numbers, dots, dashes, underscores, slashes or colons, up to 128 characters.',
  EXPORT_CONFIRMATION_REQUIRED: 'A verified export is required before this downstream confirmation.',
  EXPORT_SCOPE_MISMATCH: 'The original export does not belong to this batch.',
  INVALID_CORRECTION: 'Check the correction value and field before saving.',
  INVALID_CONTEXT_UPDATE: 'Check the reference update. The current references have not been replaced.',
  INVALID_BATCH_MEMBERS: 'Select at least one eligible current claim for review.',
  INVALID_DECISION: 'Choose an available Finance decision.',
  INVALID_REQUEST: 'The request could not be accepted. Refresh and check the entered values.',
  INVALID_OPERATION: 'Enter a valid operation key before checking its outcome.',
  NOT_FOUND: 'This workspace service is unavailable.',
  INTERNAL_ERROR: 'The workspace could not complete that request. Check the recorded operation before repeating an action.',
  NETWORK_ERROR: 'The workspace could not be reached. Check the connection and refresh.',
  REQUEST_REJECTED: 'The workspace could not complete that request. Refresh to check the current state.',
  INVALID_RESPONSE: 'The workspace returned an unreadable response. Refresh to check the current state.',
} as const;

export type ErrorCode = keyof typeof messages;
export class ApiError extends Error {
  constructor(public code: ErrorCode, public status = 0, public operationKey?: string, public outcomeUnknown = false) {
    super(messages[code]); this.name = 'ApiError';
  }
}
export function safeError(error: unknown): string {
  return error instanceof ApiError ? error.message : messages.REQUEST_REJECTED;
}
export function isAbort(error: unknown): boolean { return error instanceof DOMException && error.name === 'AbortError'; }
export function newOperationKey(): string { return crypto.randomUUID(); }

async function request(route: string, body?: object, signal?: AbortSignal): Promise<Response> {
  let response: Response;
  const operationKey = body && 'operation_key' in body ? String(body.operation_key) : undefined;
  try {
    response = await fetch(`/api/harness/${route}`, {
      method: body ? 'POST' : 'GET', credentials: 'same-origin', cache: 'no-store', signal,
      headers: body ? { 'Content-Type': 'application/json', 'X-Wayfarer-Token': document.querySelector<HTMLMetaElement>('meta[name="csrf-token"]')?.content || '' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (error) {
    if (isAbort(error)) throw error;
    throw new ApiError('NETWORK_ERROR', 0, operationKey, !!operationKey);
  }
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null);
    const raw = payload && typeof payload === 'object' && 'error' in payload ? payload.error : '';
    const code = typeof raw === 'string' && Object.hasOwn(messages, raw) ? raw as ErrorCode : 'REQUEST_REJECTED';
    throw new ApiError(code, response.status, operationKey, !!operationKey && (response.status >= 500 || ['EXPORT_OUTCOME_UNKNOWN', 'OUTCOME_UNKNOWN', 'OPERATION_IN_PROGRESS'].includes(code)));
  }
  return response;
}
async function json<T>(route: string, body?: object, signal?: AbortSignal): Promise<T> {
  const response = await request(route, body, signal);
  try { return await response.json() as T; }
  catch { throw new ApiError('INVALID_RESPONSE', response.status, body && 'operation_key' in body ? String(body.operation_key) : undefined, !!body); }
}
const query = (values: Record<string, string>) => new URLSearchParams(values).toString();
export const api = {
  profiles: (signal?: AbortSignal) => json<Profile[]>('profiles', undefined, signal),
  session: (signal?: AbortSignal) => json<Session>('session', undefined, signal),
  signIn: (profile_id: string) => json<Session>('session', { profile_id }),
  queue: (run_id?: string, signal?: AbortSignal) => json<Queue>(`queue${run_id ? `?${query({ run_id })}` : ''}`, undefined, signal),
  claim: (run_id: string, claim_id: string, signal?: AbortSignal) => json<Claim>(`claim?${query({ run_id, claim_id })}`, undefined, signal),
  batch: (batch_id: string, signal?: AbortSignal) => json<Batch>(`batch?${query({ batch_id })}`, undefined, signal),
  audit: (run_id: string, signal?: AbortSignal) => json<AuditEvent[]>(`audit?${query({ run_id })}`, undefined, signal),
  operation: (operation_key: string, signal?: AbortSignal) => json<Operation>(`operation?${query({ operation_key })}`, undefined, signal),
  correct: (body: { run_id: string; claim_id: string; patch: Partial<Record<CorrectionField, string | number | null>>; expected_revision: string; operation_key: string; reason_code: Reason }) => json<Claim>('correct', body),
  validate: (body: { run_id: string; claim_id: string; expected_revision: string; operation_key: string }) => json<Claim>('validate', body),
  snapshot: (body: { run_id: string; claim_ids: string[]; expected_revisions: Record<string, string>; operation_key: string }) => json<Batch>('snapshot', body),
  decision: (body: { batch_id: string; digest: string; decision: Decision; consent: boolean; operation_key: string; reason_code?: Reason | null }) => json<Batch>('decision', body),
  export: async (body: ExportRequest) => {
    const response = await request('export', body);
    try { return await response.blob(); }
    catch { throw new ApiError('NETWORK_ERROR', 0, body.operation_key, true); }
  },
  recover: (operation_key: string) => json<{ status: Operation['status']; batch_id?: string; reason_code?: string }>('recover', { operation_key }),
  downstream: (body: { batch_id: string; event: DownstreamEvent; evidence_ref: string; expected_digest: string; operation_key: string }) => json<Batch>('downstream', body),
  context: (body: { run_id: string; patch: Record<string, unknown>; operation_key: string }) => json<{ revalidation_required: number }>('context', body),
};
