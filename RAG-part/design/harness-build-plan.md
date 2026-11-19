# Wayfarer application harness build

User authorization:18 November2026. The user now owns both workstreams and explicitly authorizes implementing the supplied Person2 harness. Historical two-developer and uninspected-real-data assumptions in the ZIP are superseded by this conversation and the fictional data guide. Preserve the ZIPs, legacy AI contracts, previous reports and user-modified fixture-evaluation.json. Add files only within existing folders.

## Deliverable and design

Extend poc/wayfarer_workflow, reusing pack projections, the extractor, exact Decimal rules and the existing dashboard style. Add an authoritative FinanceHarness service and local demo sessions. The existing reference workflow remains compatible; the new harness owns its own single SQLite state and exposes only role-checked operations. No autonomous agent, new dependency, external identity service, paid calls, Accounting API or payment execution is needed.

Admission uses a server-owned PackAuthority created from the trusted, label-free pack. It rejects unknown fields, stale source/policy/HR versions, cross-claim citations, unsupported values and tampered precalculated results. The original Person1 API validators are reused for the legacy seam. Classification flags in model output are not authorization. Only the supplied fictional benchmark is enabled; real intake remains unavailable.

Current claim pointers refer to immutable per-claim revisions. Material changes append ExtractedUnverified revisions; an explicit validate action independently recalculates using current approved policy/HR context before review. Reverting values cannot resurrect an earlier approval. An immutable selected snapshot freezes exact member revisions, context, amounts/currency/totals and a versioned synthetic template. A human session must explicitly consent to that digest. Return/reject are separate recorded human decisions. Export requires fresh approved membership and a verified template/file. Export, import confirmation, unknown outcome and payment-release confirmation remain separate states; only humans record downstream evidence.

An operation key binds type, actor, scope and material request fingerprint. Replay rechecks access/freshness and either returns the same recorded result, rejects a conflicting key or exposes InProgress/OutcomeUnknown. Export uses a committed intent before filesystem work; recovery checks exact bytes/digest and never blindly resends. Audit contains safe IDs, codes and version references, not raw documents/prompts/errors.

## Module interfaces

identity.py: Principal(actor_id,display_name,roles,run_ids=None,claim_ids=None,is_human=True), authorize(principal,action,run_id=None,claim_ids=()), DemoSessions.create(profile_id)->token, resolve(token)->Principal, profiles()->list, revoke(token). Fixed labelled demo profiles; no client-body role/actor authority.

operations.py: initialize_operations(db), reserve_operation(db,key,kind,actor_id,scope,request)->dict with new/status/result, finish_operation(db,key,result,status='Complete'), get_operation(db,key). Uses caller transaction and h_operations; no side effects itself.

exports.py: SYNTHETIC_TEMPLATE dictionary(version,columns,currency), build_workbook(snapshot,approval,template)->bytes, validate_workbook(data,snapshot,approval,template)->dict. Snapshot has batch_id,run_id,members:[{claim_id,tour_code,revision,claimed_amount,calculated_amount,currency}],totals:{SGD:decimal},digest,context. Approval has actor_id,display_name,approved_at,snapshot_digest. Validate all fields, members/cells/rows/totals and reject formula-prefix text and unsupported template versions.

authority.py: PackAuthority(trusted_pack), .context()->dict, .admit(batch)->validated canonical batch, validate_api_candidate(candidate,request,broker,source,policy,source_versions)->normalized claim. Reuse existing P1 validators. Context includes policy,policy_version,policy_digest,policy_approved,hr_version,hr_digest,hr_statuses,evidence_version,currency,rounding,classification.

harness.py: FinanceHarness(path,authority=None).import_batch(batch,principal,operation_key), .queue(principal,run_id=None), .claim_detail(run_id,claim_id,principal), .correct(run_id,claim_id,patch,expected_revision,principal,operation_key,reason_code), .validate_revision(run_id,claim_id,expected_revision,principal,operation_key), .create_batch(run_id,claim_ids,expected_revisions,principal,operation_key), .decide(batch_id,digest,decision,consent,reason_code,principal,operation_key), .export(batch_id,digest,principal,operation_key,output_dir), .recover_export(operation_key,principal,output_dir), .record_downstream(batch_id,event,evidence_ref,expected_digest,principal,operation_key), .update_context(run_id,patch,principal,operation_key), .audit(principal,run_id=None), .operation(key,principal).

harness_dashboard.py/.html: make_harness_server(state,port=8765,export_dir=None), loopback only with Host/Origin/CSRF guards, HttpOnly demo session cookie, fixed profile sign-in. Routes /api/harness/profiles,/session,/queue,/claim,/batch,/audit,/operation and mutations /correct,/validate,/snapshot,/decision,/export,/recover,/downstream,/context. Handler calls service; no request-supplied actor or roles. UI selects claim membership and displays exact frozen snapshot, decisions, source versions and separate downstream states.

## Work and verification

- [x] Authoritative admission and original P1 seam: tests first; malformed,wrong-scope,unsupported monetary/provenance,stale versions and tampered output denied.
- [x] Demo identity, durable operation records and independent XLSX validation: tests first, role/scope/replay/template/formula/membership boundaries.
- [x] Harness claim revisions, selected snapshots, decisions, reference changes and export intent/recovery: test-first integration, concurrency/restart/unknown outcomes.
- [x] Role-aware dashboard and CLI init/serve: test-first HTTP flows, no actor spoofing or approval without consent.
- [x] Reuse saved AI predictions with freshly loaded trusted pack; no additional provider calls. Run full318-test baseline and new suites, independent review, full-pack harness approval/export/recovery checks in temporary state. Start final dashboard unapproved and record exact evidence in eval/results/harness-* files.
- [x] Update README, integration ownership and P2 traceability; retain earlier benchmark scores as development evidence only.

## Startup and demonstration

The current workspace state is already initialized from the frozen live AI v3 predictions. Start it with:

```bash
python -m poc.wayfarer_workflow harness-serve --state poc/output/harness/harness.sqlite --port 8765
```

For an empty state file, `python -m poc.wayfarer_workflow harness-init` reads the supplied Harness ZIP and runs the offline extractor. To reuse a frozen live result instead, initialize with `--predictions poc/output/wayfarer-azure-v3/predictions.json`. The same exact intake is idempotent. Do not import another extractor's copy of the same financial claims into the existing state; the harness rejects duplicate identities. Existing state needs only the serve command.

Choose Demo Finance officer at the local login. The fixed reviewer and auditor profiles demonstrate permission boundaries; the processor profile cannot approve. This picker is explicitly mock identity and requires no external account. Select claim checkboxes and create a review batch. Its immutable digest covers exact membership, revisions, amounts/currency/totals, reference context and template. Consent must be explicit at the server. Return/reject need a safe reason. Corrections append an unverified revision; use Validate before making a fresh snapshot.

The source evidence panel distinguishes documentary facts from claimed/calculated amounts, and marks officer-corrected fields rather than pretending the original quote supports a changed value. Policy/HR/evidence version updates invalidate affected approvals. Revised synthetic HR records have clearly labelled registry citations; historical source versions remain intact.

Export creates a committed intent before writing the XLSX. If an operation's outcome is unknown, use its preserved operation key and the recovery view. The file must match its expected digest and independently validated template. A delayed recovery never regresses confirmed downstream status. A stale uncertain export can be closed only by explicit human reconciliation; it is not converted into a successful current export. Original approval cannot be reused, and a revised claim needs validation and fresh consent. Import/unknown/release confirmations are manual demo evidence records; no Accounting integration or payment is executed.

Intake is limited to prepared fictional pack evidence; there is no raw upload/email connector or production identity provider. The original admitted-source broker remains the integration boundary for future permitted client sources. Real policy applicability/roles, receiving spreadsheet mapping, live event evidence and deployment remain client/environment decisions.

## Observed verification

- 398 tests pass, including the existing318-test baseline and authoritative API1.0–1.3, role/scope, family reconciliation, revision, consent, export-template, concurrency, restart and stale-outcome regressions.
- The real Harness ZIP plus the existing frozen AI v3 predictions admitted all30 records with unchanged amounts; initialization and verification made0new provider calls and read no checked labels.
- Temporary full-pack verification froze30 members with SGD18,190.00 in exact totals, denied missing/nonhuman consent, recovered the committed export after restart, independently checked all30 XLSX rows, blocked resend on unknown import, and invalidated approval after a material edit.
- The working dashboard has no approval batches; verification used separate temporary state. A labelled test workbook is at poc/output/harness-verification/verified-demo-export.xlsx.
- Independent review findings were reproduced and fixed: incomplete tour-family admission, caller/source order loss, stale uncertain-export deadlock, concurrent recovery regression, and arbitrary approval audit reasons. Additional tests guard duplicate claims across extraction runs, exact validation fingerprints, reference updates and field-specific revalidation.
- Actual HTTP flows, Python tests and JavaScript syntax were verified. Visual browser inspection was unavailable. Earlier model benchmark results remain development evidence rather than production99percent or independent-holdout qualification.

Evidence: eval/results/harness-integration.json and harness-verification.json; coverage: scope/harness-traceability.md. No new dependencies, external messages or Accounting actions were required.
