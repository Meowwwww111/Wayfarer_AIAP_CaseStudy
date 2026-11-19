export type JsonObject = Record<string, unknown>;
export interface AppUser { actor_id: string; username: string; display_name: string; role: 'finance' | 'engineer' }
export interface Session { user: AppUser | null; csrf_token: string; setup_required: boolean; demo_login_available: boolean; payment_workflow?: boolean }
const errors = {
  USE_PAYMENT_WORKSPACE: 'Open Payments to review the unpaid balance or recovery before export.',
  INVALID_AMOUNT: 'Enter a non-negative amount with two decimal places.',
  INVALID_DATE: 'Enter a valid date and a cutoff with a timezone.',
  STALE_SETTLEMENT: 'This account changed. Refresh and review the current amounts before confirming.',
  CLAIM_REVIEW_REQUIRED: 'Resolve the claim evidence or replacement relationship before approving payment.',
  ACCOUNTING_CONFIRMATION_REQUIRED: 'Record Accounting confirmation or cancellation of the earlier instruction first.',
  FAMILY_NOT_FOUND: 'This claim family is unavailable. Refresh the list.',
  INSTRUCTION_NOT_FOUND: 'This payment instruction is unavailable.',
  INSTRUCTION_NOT_READY: 'An instruction changed or is already in a run. Refresh the selection.',
  AFTER_PAYMENT_CUTOFF: 'An instruction was approved after this cutoff. Choose a later cutoff or exclude it.',
  INVALID_PAYMENT_RUN: 'Select approved instructions and one of the two monthly run slots.',
  STALE_PAYMENT_RUN: 'This workbook was superseded or requires reconciliation. Prepare a current run.',
  PAYMENT_RUN_NOT_ISSUED: 'Issue this workbook before downloading it.',
  INVALID_ACCOUNTING_EVENT: 'Choose a confirmation matching this instruction.',
  INVALID_ACCOUNTING_TRANSITION: 'This confirmation does not match the current instruction status.',
  INVALID_REVERSAL: 'Select the original transfer and an amount no greater than its unreversed balance.',
  EVIDENCE_REUSED: 'This Accounting reference has already been recorded. Check its existing event.',
  AUTHENTICATION_REQUIRED: 'Sign in to continue. Your session may have expired.',
  PERMISSION_DENIED: 'Your account does not have permission for this action.',
  ROLE_REQUIRED: 'This action belongs to a different workspace role.',
  SCOPE_DENIED: 'This record is outside your permitted workspace.',
  HUMAN_ACTION_REQUIRED: 'Personal Finance approval is required.',
  INVALID_CREDENTIALS: 'The username or password was not accepted.',
  LOGIN_FAILED: 'The username or password was not accepted.',
  INVALID_LOGIN: 'The username or password was not accepted.',
  DEMO_LOGIN_DISABLED: 'Quick demo sign-in is disabled. Use your username and password.',
  DEMO_LOGIN_UNAVAILABLE: 'This demo account is unavailable. Use an active account to sign in.',
  INVALID_DEMO_ROLE: 'Choose the FO or Engineer demo workspace.',
  SETUP_REQUIRED: 'Complete the protected account setup before signing in.',
  SETUP_COMPLETE: 'Accounts have already been configured. Sign in to continue.',
  SETUP_ALREADY_COMPLETE: 'Accounts have already been configured. Sign in to continue.',
  INVALID_SETUP_TOKEN: 'The setup capability was not accepted. Open the protected setup link again.',
  SETUP_TOKEN_INVALID: 'The setup capability was not accepted. Open the protected setup link again.',
  BOOTSTRAP_UNAVAILABLE: 'The protected bootstrap capability is unavailable. Restart the local service to inspect its setup instructions.',
  AUTH_RATE_LIMITED: 'Too many sign-in attempts. Wait before trying these credentials again.',
  SETUP_DENIED: 'The setup capability was not accepted. Open the protected setup link again.',
  INVALID_ACCOUNT: 'Check the account fields and use a strong, distinct password.',
  INVALID_PASSWORD: 'Use a password of at least twelve characters.',
  PASSWORD_TOO_WEAK: 'Use a password of at least twelve characters.',
  CSRF_REQUIRED: 'The security token has expired. Reload this page before continuing.',
  CSRF_INVALID: 'The security token has expired. Reload this page before continuing.',
  LOCAL_SESSION_REQUIRED: 'The security token has expired. Reload this page before continuing.',
  INVALID_ORIGIN: 'Open the application through its forwarded local address.',
  LOCAL_HOST_REQUIRED: 'Open the application through its forwarded local address.',
  INVALID_REQUEST: 'Check the entered values before trying again.',
  RUN_NOT_FOUND: 'There is no admitted claim run to display.',
  CLAIM_NOT_FOUND: 'This claim could not be found in the current run.',
  BATCH_NOT_FOUND: 'This review batch could not be found.',
  STALE_REVISION: 'The claim changed. Your consent was cleared; review the current revision before continuing.',
  STALE_SNAPSHOT: 'The snapshot is out of date. Review the current claim and references before continuing.',
  STALE_VERSION: 'This record changed in another session. Reload it before saving your changes.',
  FLAG_STALE: 'This flag changed in another session. Reload it before saving your note.',
  STALE_FLAG: 'This flag changed in another session. Reload it before saving your note.',
  FLAG_NOT_FOUND: 'This report could not be found.',
  FLAG_ALREADY_EXISTS: 'An active report already exists for this claim revision.',
  DUPLICATE_FLAG: 'An active report already exists for this claim revision.',
  INVALID_FLAG_TRANSITION: 'This transition is unavailable from the report’s current state.',
  TRANSITION_DENIED: 'This transition is unavailable from the record’s current state.',
  VERIFICATION_REQUIRED: 'Choose a completed passing verification job pinned to this report.',
  INVALID_VERIFICATION: 'That job does not provide passing verification for this report.',
  REASON_REQUIRED: 'Choose a reason before returning this claim.',
  NOTE_REQUIRED: 'Add a concise review note before recording this action.',
  CONSENT_REQUIRED: 'Confirm your personal review before approving this exact amount.',
  APPROVAL_REQUIRED: 'This exact revision needs personal approval before export.',
  CLAIM_NOT_READY: 'Resolve the material hold before approving this claim.',
  RECONCILIATION_REQUIRED: 'Accounting reconciliation is required before this claim can enter another batch.',
  BATCH_NOT_AWAITING_APPROVAL: 'A decision has already been recorded. Reload the claim to see its result.',
  CLAIM_ALREADY_BATCHED: 'This revision already belongs to an active review. Reload to resume it.',
  ALREADY_REVIEWED: 'A decision is already recorded for this revision.',
  CANDIDATE_STALE: 'The candidate no longer matches the current source or revision.',
  STALE_CANDIDATE: 'The candidate no longer matches the current source or revision.',
  CANDIDATE_NOT_FOUND: 'The reprocessing candidate could not be found.',
  DOCUMENT_NOT_FOUND: 'This source is unavailable in the current authorized document set.',
  SOURCE_NOT_FOUND: 'This source is unavailable in the current authorized document set.',
  STALE_DOCUMENT: 'This source changed. Reload its manifest before continuing.',
  DOCUMENT_UNAVAILABLE: 'This source document is unavailable. Reload the claim or review its available text.',
  DOCUMENT_ORIGINAL_UNAVAILABLE: 'The original file is unavailable. Review the available extracted text.',
  DOCUMENT_INTEGRITY_FAILED: 'The original file could not be verified. Reload the claim before continuing.',
  DATASET_NOT_FOUND: 'Choose an available frozen dataset.',
  INVALID_DATASET: 'Check the dataset classification, cases and labels.',
  DATASET_SPLIT_OVERLAP: 'These sources already belong to another dataset purpose. Use independent sources for the requested split.',
  DATASET_CONFLICT: 'This frozen dataset identifier already refers to different cases or labels.',
  CONFIGURATION_NOT_FOUND: 'Choose an available registered configuration.',
  CONFIGURATION_CONFLICT: 'That configuration identifier is already bound to another frozen version.',
  INVALID_JOB_SCOPE: 'Check the selected run, claim and flag scope for this job.',
  JOB_LIMIT_EXCEEDED: 'This job exceeds the local runner’s bounded case or source limit.',
  INVALID_LOCAL_SOURCE: 'The requested source does not match the permitted frozen local source.',
  PANEL_NOT_FOUND: 'This engineering panel is unavailable.',
  STATE_UNAVAILABLE: 'The application state is temporarily unavailable. Reload to inspect its current state.',
  INVALID_CONFIGURATION: 'Choose registered baseline and candidate configurations.',
  JOB_NOT_FOUND: 'This measured job could not be found.',
  JOB_FAILED: 'The controlled job did not complete. Inspect its recorded result before starting another.',
  INVALID_JOB: 'Check the job kind, dataset and registered configuration versions.',
  EXPORT_INTEGRITY: 'The workbook could not be verified. Check the original operation before downloading.',
  EXPORT_OUTCOME_UNKNOWN: 'Export is not yet confirmed. Check the original operation before downloading.',
  OUTCOME_UNKNOWN: 'The outcome is uncertain. Check the original operation key before repeating this action.',
  OPERATION_IN_PROGRESS: 'The original operation is still in progress. Check its recorded outcome.',
  OPERATION_NOT_FOUND: 'No operation is recorded for this key. Refresh current state before making a fresh request.',
  OPERATION_CONFLICT: 'This key is bound to a different request. Check its recorded result.',
  AUDIT_INTEGRITY: 'The activity record could not be verified.',
  INVALID_PREFERENCES: 'The workspace preferences were not accepted.',
  STALE_PREFERENCES: 'Your saved workspace changed in another session. Reload before replacing its preferences.',
  INVALID_FLAG_CATEGORY: 'Choose a supported report category.',
  INVALID_ROOT_CAUSE: 'Choose a supported root-cause category.',
  FLAG_NOT_CONFIRMED: 'Confirm the report before queuing an evaluation candidate.',
  INVALID_DRAFT: 'The draft could not be saved. Keep your note visible and check the current revision.',
  STALE_DRAFT: 'A newer draft exists. Reload the saved note before replacing it.',
  INTERNAL_ERROR: 'The request could not be completed. Check its operation before repeating an action.',
  NETWORK_ERROR: 'The local application could not be reached. Your entered notes remain visible.',
  INVALID_RESPONSE: 'The application returned an unreadable response. Check current state before continuing.',
  REQUEST_REJECTED: 'The application could not accept that request. Refresh current state and check the entered values.',
  MAINTENANCE_NOT_READY: 'The training evidence is unavailable. Check the local demo setup and try again.',
  MAINTENANCE_CASE_NOT_FOUND: 'This case is outside the twenty-case training demo.',
  MAINTENANCE_DOCUMENT_NOT_FOUND: 'This document is unavailable in the frozen training evidence.',
  MAINTENANCE_CANDIDATE_NOT_FOUND: 'Choose a published candidate version.',
  MAINTENANCE_JOB_NOT_FOUND: 'This evaluation could not be found. Refresh the recorded results.',
  MAINTENANCE_LIVE_DISABLED: 'Live evaluation is not enabled on this host. The prepared version can use a recorded replay.',
  MAINTENANCE_REPLAY_MISMATCH: 'Recorded results apply only to the prepared instructions. Publish a candidate without additional instructions or use live evaluation.',
  MAINTENANCE_EVALUATION_REQUIRED: 'Complete a passing evaluation before activating this candidate.',
  MAINTENANCE_RELEASE_CONFLICT: 'The active demo version changed. Refresh Releases before trying again.',
  MAINTENANCE_NO_PREVIOUS_VERSION: 'There is no previous demo version to restore.',
  MAINTENANCE_JOB_RUNNING: 'An evaluation is already running. Wait for its recorded outcome.',
} as const;
export type ErrorCode = keyof typeof errors;
export class ApiError extends Error {
  constructor(public code: ErrorCode, public status = 0, public operationKey?: string, public uncertain = false) { super(errors[code]); this.name = 'ApiError'; }
}
let csrfToken = document.querySelector<HTMLMetaElement>('meta[name="csrf-token"]')?.content || '';
export function setCsrf(value: string) { csrfToken = value; }
export const operationKey = () => crypto.randomUUID();
export const safeError = (error: unknown) => error instanceof ApiError ? error.message : errors.REQUEST_REJECTED;
export const aborted = (error: unknown) => error instanceof DOMException && error.name === 'AbortError';
export function query(values: Record<string, string | number | boolean | null | undefined>) { return new URLSearchParams(Object.entries(values).filter(([, value]) => value !== undefined && value !== null && value !== '').map(([key, value]) => [key, String(value)])).toString(); }
async function request(route: string, body?: JsonObject, signal?: AbortSignal): Promise<Response> {
  let response: Response;
  const key = typeof body?.operation_key === 'string' ? body.operation_key : undefined;
  try { response = await fetch(`/api/poc/${route}`, { method: body ? 'POST' : 'GET', credentials: 'same-origin', cache: 'no-store', signal, headers: body ? { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken } : undefined, body: body ? JSON.stringify(body) : undefined }); }
  catch (error) { if (aborted(error)) throw error; throw new ApiError('NETWORK_ERROR', 0, key, !!key); }
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null);
    const raw = payload && typeof payload === 'object' && 'error' in payload ? payload.error : '';
    const code = typeof raw === 'string' && Object.hasOwn(errors, raw) ? raw as ErrorCode : 'REQUEST_REJECTED';
    throw new ApiError(code, response.status, key, !!key && (response.status >= 500 || ['OUTCOME_UNKNOWN', 'EXPORT_OUTCOME_UNKNOWN', 'OPERATION_IN_PROGRESS'].includes(code)));
  }
  return response;
}
export const api = {
  async paymentDownload(run_id: string, kind: string, digest: string, historical = false): Promise<void> {
    const response = await request(`${historical ? 'payment-run-history' : 'payment-run-file'}?${query({ run_id, kind, digest })}`);
    const blob = await response.blob(); const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a'); anchor.href = url;
    anchor.download = `${historical ? 'HISTORICAL-DO-NOT-IMPORT-' : ''}${run_id}-${kind === 'recovery' ? 'claim-back' : 'approved-payments'}.xlsx`;
    document.body.append(anchor); anchor.click(); anchor.remove(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
  async maintenanceDocument(claim_id: string, document_id: string, signal?: AbortSignal): Promise<Uint8Array> {
    const response = await request(`maintenance-document?${query({ claim_id, document_id })}`, undefined, signal);
    if (response.headers.get('Content-Type')?.split(';')[0] !== 'application/pdf') throw new ApiError('INVALID_RESPONSE', response.status);
    return new Uint8Array(await response.arrayBuffer());
  },
  async document(document_id: string, expected_digest: string, signal?: AbortSignal): Promise<Uint8Array> {
    const response = await request(`document-file?${query({ document_id, expected_digest })}`, undefined, signal);
    if (response.headers.get('Content-Type')?.split(';')[0] !== 'application/pdf') throw new ApiError('INVALID_RESPONSE', response.status);
    return new Uint8Array(await response.arrayBuffer());
  },
  async get<T = JsonObject>(route: string, values: Record<string, string | number | boolean | null | undefined> = {}, signal?: AbortSignal): Promise<T> {
    const suffix = query(values); const response = await request(`${route}${suffix ? `?${suffix}` : ''}`, undefined, signal);
    try { return await response.json() as T; } catch { throw new ApiError('INVALID_RESPONSE', response.status); }
  },
  async post<T = JsonObject>(route: string, body: JsonObject): Promise<T> {
    const response = await request(route, body);
    try { return await response.json() as T; } catch { throw new ApiError('INVALID_RESPONSE', response.status, typeof body.operation_key === 'string' ? body.operation_key : undefined, !!body.operation_key); }
  },
  async downloadSelection(claims: { run_id: string; claim_id: string; expected_revision: string; batch_id: string; digest: string }[]): Promise<void> {
    const response = await request('export-selection', { claims });
    if (response.headers.get('Content-Type')?.split(';')[0] !== 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet') throw new ApiError('INVALID_RESPONSE', response.status);
    const blob = await response.blob(); const url = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'wayfarer-approved-claims.xlsx'; document.body.append(anchor); anchor.click(); anchor.remove(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
  async download(batch_id: string, digest: string): Promise<void> {
    const response = await request(`export?${query({ batch_id, digest })}`);
    const blob = await response.blob(); const url = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'wayfarer-approved.xlsx'; document.body.append(anchor); anchor.click(); anchor.remove(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};
export function object(value: unknown): JsonObject { return value && typeof value === 'object' && !Array.isArray(value) ? value as JsonObject : {}; }
export function array<T = JsonObject>(value: unknown): T[] { return Array.isArray(value) ? value as T[] : []; }
export function textValue(value: unknown, fallback = 'Unavailable'): string { return typeof value === 'string' && value ? value : typeof value === 'number' && Number.isFinite(value) ? String(value) : fallback; }
export function money(value: unknown, currency = 'S$'): string { if (typeof value !== 'string' || !/^-?\d+(\.\d+)?$/.test(value)) return '—'; const [whole, fraction = ''] = value.split('.'); return `${currency}${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}.${fraction.padEnd(2, '0').slice(0, 2)}`; }
export function human(value: unknown): string { return textValue(value, '').replace(/([a-z])([A-Z])/g, '$1 $2').replaceAll('_', ' ').toLowerCase().replace(/^./, character => character.toUpperCase()); }
export function date(value: unknown): string { if (typeof value !== 'string') return 'Unavailable'; const parsed = new Date(value); return Number.isNaN(parsed.getTime()) ? 'Unavailable' : new Intl.DateTimeFormat('en-SG', { timeZone: 'Asia/Singapore', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }).format(parsed) + ' SGT'; }
