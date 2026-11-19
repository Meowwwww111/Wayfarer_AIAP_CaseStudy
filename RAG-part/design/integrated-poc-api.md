# Integrated PoC contracts

The approved implementation is a new `poc.wayfarer_poc` application composing
FinanceHarness in the same private SQLite database. The existing demo adapters
and prototype remain available. All endpoints are under `/api/poc/` and all
responses are JSON except authenticated original PDF and checked XLSX downloads.

## Shared Python composition

`common.AppUser(actor_id, username, display_name, role)` is server-created;
`user.principal` maps to restricted existing FinanceHarness permissions.
`require_role(user, 'finance'|'engineer')` is mandatory at each public method.

`Application(FeedbackMixin, EngineeringMixin, ReviewMixin)` supplies:

- `path: Path`, `harness: FinanceHarness`, `_tx()` delegates to harness transaction.
- `_claim(db, run_id, claim_id)` delegates to FinanceHarness._claim.
- `_audit(db, run_id, action, user, metadata)` delegates to harness hash-chain
  audit using `user.principal`; metadata contains codes/IDs, not note/source text.
- `_return_in_transaction(db,user,run_id,claim_id,expected_revision,reason)`
  validates token, invalidates active snapshots, sets Returned and audits. Used
  by standalone Return and atomic Flag & return.
- `_flag_snapshot(db,user,run_id,claim_id,expected_revision,document_id,locator)`
  validates the claim/document token and returns minimized immutable context,
  original validation status, workflow state, sources/configuration/provenance.
- `_verification_ok(db,flag,job_id)` returns true only for a completed passing
  job pinned to the flag's source, candidate configuration and case scope.

Each feature mixin exposes `initialize_<feature>(db)` and public commands taking
`(user, body:dict)` or reads `(user, ...)`. Commands reserve/replay/finish through
`wayfarer_workflow.operations` in their transaction. Use `operation_key`, not
browser-generated snapshots. Operation results are immutable receipts.

## Auth / HTTP

`LocalAccounts(path)` supplies `ensure_bootstrap() -> Path|None` (private token
file, never logged), `setup(token,finance,engineer)`, `login(username,password)
-> (cookie_token,user,csrf_token)`, `resolve(cookie_token) -> (user,csrf_token)`,
`revoke(cookie_token)`, `setup_required() -> bool`. Setup consumes its capability
and creates exactly one account for each role; roles cannot be supplied at login.
No public registration/default passwords. Cookie tokens are stored hashed.

- GET `session`: `{user:null|AppUser.public(),csrf_token,setup_required}`. Login/
  setup use the anonymous CSRF token injected by the HTTP server; authenticated
  commands use the session CSRF token. All POSTs require matching local Origin.
- POST `setup`: `{setup_token,finance:{username,display_name,password},engineer:{...}}`
- POST `login`: `{username,password}`; POST `logout`: `{}`.
- With the trusted startup option `--demo-login`, GET `session` also advertises
  `demo_login_available:true` after both active role accounts exist. POST
  `demo-login` accepts exactly `{role:'finance'|'engineer'}` and creates a normal
  revocable session for that existing account. The route remains disabled by
  default and keeps the same Origin, CSRF and incoming-session rotation checks.

The HTTP adapter invokes a service dispatch table (below), strictly bounds JSON,
returns finite error codes and never logs bodies/secrets. Serve only canonical
built assets. Loopback Host and same-Origin checks support forwarded local
ports; never trust arbitrary forwarded headers or non-loopback origins.

## Review APIs (ReviewMixin; root owner)

- GET `queue?run_id`: `queue_view(user,run_id=None)` → existing Queue + enriched
  claims (received_at,assessment,active_flags,active_batch,handoff,duplicates).
- GET `claim?run_id&claim_id`: `claim_view` → enriched current claim, full history
  with historical calculations, changes, document readiness, timeline, candidates.
- GET `documents?run_id&claim_id&expected_revision`: `document_manifest` →
  `{revision_token,documents:[{document_id,name,digest,state,pages,kind,original?}]}`.
  `original` is `{digest,media_type:'application/pdf',size}` when admitted bytes exist.
- GET `document?document_id&expected_digest`: `document_content` → safe source
  `{document_id,digest,name,kind,projection,pages:[{page,blocks:[{locator,text,fields}]}]}`.
- GET `document-file?document_id&expected_digest`: `document_file` → original
  PDF bytes, inline with `no-store`. Finance role, current revision, projection
  digest and stored original checksum are checked for every read. Trusted host
  `attach_originals(run_id,claim_id,documents)` and
  `attach_originals_from_pack(path)` bind files to existing source custody;
  these attachment methods have no browser route or financial side effects.
- GET `timeline?run_id&claim_id`: `timeline` → minimized ordered audit records.
- POST `review-prepare`: `prepare_review(user,body)` with run/claim,
  expected_revision token, operation_key → `{batch,claim}`. Reuse an owned fresh
  active single-member batch instead of creating a duplicate.
- POST `review-decision`: `review_decision` with batch_id,digest,decision,
  consent,operation_key → `{batch,claim,handoff,export_error}`. Approve calls the
  existing `decide` and checked export with stable child operation keys. Return
  for nonpayable claims uses the dedicated command below.
- POST `return`: `return_review` with run_id,claim_id,expected_revision,
  reason_code,operation_key → `{claim}`; works for held/unverified claims.
- POST `validate`: `validate_review` with run/claim/expected_revision/key.
- POST `candidate-adopt`: `adopt_candidate` with candidate_id,expected_revision,
  operation_key → `{claim}`. Finance-only; trusted source/context check, preserve
  manual corrections, invalidate affected approvals and append/validate revision.
- POST `operation-recover` with original operation_key: Finance-only recovery of an already recorded matching approval/export; never infers fresh consent.
- GET `export?batch_id&digest`: checked existing artifact, never a new export.
- GET `operation?operation_key`: actor-owned operation receipt/recovery view.

Use server decimal strings. Never infer financial authority or recompute money
in the browser. Never call a returned/exported claim Paid.

## Feedback / user state (FeedbackMixin; backend agent owner)

- GET `flags?state&category&search&root_cause`: `list_flags(user,query={})` → list.
- GET `flag?flag_id`: `flag_detail` → versioned flag + immutable context/history.
- POST `flag`: `create_flag` receives run_id,claim_id,expected_revision,category,
  note,document_id,locator,operation_key and optional return_reason. Snapshot
  fields are server-owned. Return `{flag,claim,returned}`. If return_reason is
  present, flag creation and claim-level return share ONE transaction.
- POST `flag-transition`: `transition_flag` with flag_id,expected_version,
  to_state,note,operation_key, optional root_cause,verification_job_id,candidate_version.
- POST `flag-candidate`: `queue_flag_candidate` with flag_id,expected_version,key.
  Creates/returns an `app_feedback_candidates` row; no automatic gold label.
- GET `preferences`: `preferences(user)` → `{version,value}`; POST same route:
  `save_preferences(user,{expected_version,value,operation_key})`.
- GET `draft?kind&scope`: `draft(user,kind,scope)` → `{version,value,revision_token}`;
  POST `draft`: `save_draft` with kind,scope,expected_version,value,
  optional revision_token,operation_key. Actor-owned; allowed kinds `flag`,
  `resolution`, `review_note`; no credentials or consent in saved state.

States: `New`, `Investigating`, `Confirmed`, `Fixing`, `Verified`, `Dismissed`.
Confirmation/dismissal/fix/verification require nonblank minimized notes.
Only completed passing linked verification evidence permits Verified. Pending
counts include New/Investigating/Confirmed/Fixing. Flag version starts at 1.
Categories: missed_issue,incorrect_warning,wrong_fact,other. Root causes:
extraction,retrieval,policy,calculation,source_data,interface,other.

## Engineering (EngineeringMixin; engineering agent owner)

- GET `engineering`: `engineering_overview(user)` → `{counts,metrics,context}`.
- GET `engineering-panel?panel&pending&search`: `engineering_panel(user,panel,query)`.
- GET `jobs?kind&state`: `list_jobs(user,query)`; GET `job?job_id`: `job_detail`.
- POST `job`: `run_job(user,body)` with kind (`evaluation`,`comparison`,`shadow`,
  `reprocess`),dataset_id,baseline_version,candidate_version,operation_key and
  optional run_id/claim_ids/flag_ids. Execute bounded registered local runners;
  persist actual status, elapsed timing, source/config/dataset hashes and results.
- POST `dataset`: `register_dataset(user,body)` with label/name/purpose,
  classification (`fictional_benchmark`),cases and operation_key. Validate/freeze
  labels and cases; keep feedback candidates outside scored data until labeling.

Shared engineering tables needed by root:

`app_jobs(job_id PK,kind,state,payload,result,created_at,completed_at)` where
payload contains actor/run/claim scope, baseline/candidate/dataset/source digests;
result includes `passed`, per-case results and observed timing/usage.

`app_reprocess_candidates(candidate_id PK,run_id,claim_id,revision_token,
context_digest,source_digest,configuration_version,payload,state,created_at)`;
payload is `{input,source_versions,job_id}` using safe stored source facts only,
not arbitrary browser patches. States Pending/Adopted/Stale. New candidate
revisions remain Finance-authorized. Shadow never writes h_* financial state.

The base exposes stored safe source facts/documents in `app_sources` (run_id,
claim_id,revision,source_json) and immutable `app_run_provenance` (run_id PK,
payload). Engineering reads provenance rather than claiming legacy unobserved
tokens/prices. Root exposes `_source_pack(db,run_id)` for registered local
extractors. Dataset purpose/visibility and observed/unavailable distinctions are
part of every result; sample labels do not establish real-client accuracy.
