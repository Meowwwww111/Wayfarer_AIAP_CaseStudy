# Person 1 implementation checkpoint — 17 November 2026

Role: AI processing. Workspace `/data/workspaces/jingheng/project-scoping-demo`, initial branch `ai-document-processing`; starting/base revision `ee777dfdaa8d3277370d0b8a66d98205c823e4f8`. The later Git-publication request created branch `AI-Processing-part` for the completed changes; see the publication addendum below. The source fingerprint in `eval/results/fixture-evaluation.json`, not that base revision, identifies the measured new implementation.

## Authorization and preserved boundaries

The current pasted user request authorizes local development, synthetic tests, fixes and documentation, continuing through a runnable implementation. It supersedes historical documentation-only/no-subfolder restrictions. No new design/cost/provider permission is inferred. No packages were installed; Pydantic was already available. The requested existing repository is the sole application root.

`Harness-part/`, `AI-Processing-part/` reference files, `study-guide/`, `deck/` and `skill/llm-project-scoping/` were not modified. The existing `.env` was not opened, displayed, loaded or changed. The nested real-client archive was not opened/extracted/inspected/processed; no reference bundle was uploaded. The initial implementation stage made no actual provider/network request, deployment/publication, Git commit/push, external message, live Accounting connection, approval or payment. The later explicit Git-publication request permits Git remote access and commit/push only; provider/data/financial boundaries remain. ZIPs were already tracked in baseline history; they remain untouched and were not recommitted. New ignore patterns prevent future accidental additions; they do not rewrite history.

## Version and peer record

- Role reference ZIP v4; canonical source of truth v1.2 and plan v1.1 (historical handoff version names reconciled in scope traceability).
- Shared contract WAYFARER-POC-SHARED-v0.1; foundation SHA256 `551afc3730b4be5f412da6abebfff954bddaf9534f41cbf954eb5d80bb7cd412`.
- Concrete schemaVersion1.0, prompt fixture-prompt-v1, configuration local-fixture-v1, extractor fixture-extractor-v1, dataset synthetic-development-v1, report fixture-evaluation-v1.
- Tested runtime CPython3.14.7, Pydantic2.13.4. All installed transitive versions recorded in `poc/requirements.lock`; no dependency installation or course script/notebook execution.
- Policy and HR identities/approval attestations in fixtures are synthetic. No real policy/rate/template/identity authority is consumed. No actual model identifier/integration is qualified.
- Person 2 deliverables consumed: logical API-01/02/03/06 foundation from the common handoff; no implemented harness exists here. Produced: four machine schemas, request/response fixtures, failure behavior, direct request/broker API, consumer smoke and peer integration instructions. Joint contract freeze and actual Person 2 integration remain pending; no peer consent is invented.

## Task status and evidence

| Task | Status and evidence | Remaining qualification |
|---|---|---|
| SH-01 | Concrete v0.1 projection and fixture package review-ready; four schemas match runtime classes | Person 2 ratification and serial integration pending |
| P1-01 | Verified local synthetic evidence handling: identity/version/digest/section/page/anchor, exact scope, unreadable gaps, no raw file/OCR tools | Actual upstream sanitization/attestation/identity not implemented; real intake disabled |
| P1-02 | Verified strict typed candidates, null unknowns, distinct conflicts, exact source support, safe finite explanations, malformed/extra-field rejection | Extraction is deterministic fixture parsing; actual model extraction unmeasured |
| P1-03 | Verified exact broker claim/policy reads, relevance filtering within issued policy refs, fabricated/stale/wrong-claim rejection | Real policy/HR applicability remains Person 2 authority |
| P1-04 | Provider seam and local bounded retry/deadline/page/estimate handling verified; actual adapter explicitly disabled | **Partial/blocked actual integration**: OPEN-004/005 and current provider-call prohibition; true model tokens/prices/cost enforcement unimplemented |
| P1-05 | Six versioned development fixtures, independent labels, failure-inclusive evaluator and measured report verified | Required real-data and final heldout run blocked: OPEN-002/003/004/005/006/010 and Finance truth |
| P1-06 | Synthetic boundary regressions, usage/latency/cost distinction and report verified | **Partial** overall: actual provider/client-data evaluation unavailable |
| SH-02/03/04 | Read-only consumer simulation verified | No full Person 2 application, Finance, approval/export or cross-system E2E milestone completed |

No M2/M3/M4 full application/client acceptance or release is claimed. Local engineering checks do not replace the remaining milestones.

## Actual verification

1. `python -m unittest discover -v` — **53 tests passed**, final run 0.497 seconds, no failures/errors/warnings. Full output: `eval/results/unittest-results.txt`. The equivalent focused project command is `python -m unittest discover -s eval/tests -v`.
2. `python -m eval.run --output eval/results/fixture-evaluation.json` — exit0; **6/6 exposed development cases**, **32/32 facts** (30 known, two correctly represented unknowns), **32/32 expected fact citations**, **6/6 policy passages**, **6/6 referral/reason outcomes**, no failed cases. Mean local fixture latency4.238ms, max8.110ms for six cases; no provider latency was measured. Two nulls/abstentions remain separately counted.
3. `python -m eval.smoke_person2` — exit0, all five consumer checks true: request identity, strict schema, exact citation resolution, stale citation refusal, prohibited approval-field refusal. `actualPerson2Integration=not run`; saved in `eval/results/person2-smoke.json`.
4. `python -m poc.wayfarer_ai --input eval/fixtures/<case>.json` — each of normal/missing/conflicting/scheduled-actual/injection/unknown returned exit0 with a valid typed candidate. Three outcomes ExtractedUnverified; three NeedsInformation. Six full structured outputs and command metadata saved in `eval/results/`.
5. `python -m poc.wayfarer_ai --input eval/fixtures/normal.json --mode actual` — expected exit2, typed PolicyBlocked/PROVIDER_DISABLED, zero external calls. Saved full failure envelope validates ExtractionFailureV1.
6. Runtime/schema/code-enum equality, all measured source hashes and existing Markdown links checked; evidence in `eval/results/schema-check.json`. `git diff --check` passed. Protected-workstream `git diff --name-only` was empty.

Fixture cost: zero external calls, zero provider spend; actual model token usage, prices and cost null/unknown. Setup/infrastructure/storage/support/maintenance/human review unmeasured. No model accuracy, salary ROI, pass threshold or business payment-SLA improvement is claimed.

Failure-first development covered malformed/duplicate JSON, unknown authority fields, false/stale/wrong-claim citations, resolving-but-unsupported facts, missing/unknown/conflicting/unreadable evidence, untrusted instructions, safe privacy sentinels, retries/exhaustion, total deadline and cumulative estimate budgets. An independent review additionally reproduced and closed: mutable candidate schema bypass, provider mutation of request scope, raised broker-issued limits, serialization warning leakage, and unsafe evaluator outcome/error text. Each material fix has a local regression. Parser range/type inconsistencies now produce explicit unknowns using the shared semantic types. No material review finding remains unresolved within the synthetic boundary.

Limits remain explicit: fixture text only; async adapters must cooperate with cancellation; synthetic regex sentinels are not raw-data sanitization; no durable operation/restart/financial state is implemented by Person 1.

## Next ready work and gates

Person 2 can review `design/person-2-integration.md`, run the consumer smoke, and connect `process_request`/`process_request_async` to their synthetic harness. Jointly ratify schema/enums/nulls/versions/referral/error mapping and record review; do not alter the other workstream silently.

The restricted next milestone requires specific permission for processing location/provider/retention/passport-safe upstream handling (OPEN-004/005), validated policies and HR authority (OPEN-002/003), permitted inventory and Finance labels (OPEN-006), grouped custodied holdout/acceptance criteria (OPEN-010), and separately scoped authorization for actual provider calls. Keep final heldout content outside both coding-agent folders. The archive remains closed until those gates resolve. See the projected OPEN register in `scope/person-1-open-questions.md`; continuing financial/pilot decisions remain Person 2/client responsibilities.

## Exact files changed or created

The following inventory excludes ignored interpreter caches and the preexisting untouched reference bundles. Paths are relative to this repository. `README.md`, `.env.example` and `.gitignore` are modified; every other listed path is new.


Modified:

- `.env.example`
- `.gitignore`
- `README.md`

Created:

- `design/contracts/ExtractionCandidateV1.schema.json`
- `design/contracts/ExtractionFailureV1.schema.json`
- `design/contracts/ExtractionRequestV1.schema.json`
- `design/contracts/SyntheticBundle.schema.json`
- `design/person-1-ai-boundary.md`
- `design/person-1-implementation-plan.md`
- `design/person-2-integration.md`
- `eval/__init__.py`
- `eval/fixtures/__init__.py`
- `eval/fixtures/conflicting.json`
- `eval/fixtures/fixture_data.py`
- `eval/fixtures/injection.json`
- `eval/fixtures/inventory.json`
- `eval/fixtures/missing.json`
- `eval/fixtures/normal.json`
- `eval/fixtures/scheduled-actual.json`
- `eval/fixtures/unknown.json`
- `eval/results/command-results.json`
- `eval/results/conflicting-response.json`
- `eval/results/fixture-evaluation.json`
- `eval/results/injection-response.json`
- `eval/results/missing-response.json`
- `eval/results/normal-response.json`
- `eval/results/person2-smoke.json`
- `eval/results/provider-disabled-response.json`
- `eval/results/scheduled-actual-response.json`
- `eval/results/schema-check.json`
- `eval/results/unittest-results.txt`
- `eval/results/unknown-response.json`
- `eval/run.py`
- `eval/smoke_person2.py`
- `eval/tests/__init__.py`
- `eval/tests/test_boundary.py`
- `eval/tests/test_eval.py`
- `eval/tests/test_evidence.py`
- `poc/__init__.py`
- `poc/person-1-checkpoint.md`
- `poc/prompts/extraction-v1.txt`
- `poc/requirements.lock`
- `poc/wayfarer_ai/__init__.py`
- `poc/wayfarer_ai/__main__.py`
- `poc/wayfarer_ai/contracts.py`
- `poc/wayfarer_ai/errors.py`
- `poc/wayfarer_ai/evidence.py`
- `poc/wayfarer_ai/parsing.py`
- `poc/wayfarer_ai/pipeline.py`
- `poc/wayfarer_ai/providers.py`
- `scope/person-1-open-questions.md`
- `scope/person-1-traceability.md`


## Git-publication addendum — 17 November 2026

The user explicitly requested a new branch named “AI Processing part” and a push of the completed work. Git forbids spaces in branch names, so the valid equivalent is `AI-Processing-part`; it was created from the implementation base. All 52 implementation files, including these documentation updates, are included in the new commit; secrets, ignored caches and unchanged reference bundles are excluded from that commit. The original reference bundles remain in existing history.

Fresh pre-commit verification: `python -m unittest discover -v` passed all 53 tests in 0.490 seconds, and `git diff --check` passed. Implementation source hashes still identify the measured synthetic build; only publication chronology was updated.

Publication succeeded with the repository's existing Git configuration: `git push -u origin AI-Processing-part` created the remote branch and configured upstream tracking. The implementation commit is `51d5a72` (52 files). Earlier probes that overrode SSH configuration and tried HTTPS failed; the unmodified Git push used the existing configured authentication successfully. No force push, credential retrieval or remote URL change was needed. This checkpoint correction is committed and pushed as a small follow-up to the implementation commit.


## Azure implementation addendum — 17 November 2026

The user asked to proceed with work that can be completed locally and supplied Azure configuration names in `.env`. Reading the allowlisted settings is now authorized. The file was read locally for configuration checks, never displayed, modified, uploaded or added to Git. Endpoint/key/chat deployment are present and structurally valid; no authentication or deployment-capability claim follows from this presence check. The embedding setting is unused by the baseline extraction path. No actual provider request has been sent. The earlier checkpoint's statements that `.env` was unopened apply to the initial implementation stage only.

Implemented: async HTTPX Azure/OpenAI-compatible v1 Chat Completions adapter, fixed versioned model prompt and strict model-facing schema, explicit environment selection, bounded response/total time, redirects disabled, finite safe failures, selective retry with the longest retry delay, per-attempt conservative cost reservation, reported-token accounting and explicit billing uncertainty. No SDK/provider/model fallback. Provider content supplies cited facts only; code supplies identity/units/review flags. The Azure path supports admitted synthetic prose through literal value/citation checks; it does not use the fixture parser as a fallback or prove semantic truth/completeness. No raw PDF/image/OCR or real-client intake is enabled.

Compatibility: existing schema1.0 fixture models/schemas remain unchanged. Explicit schema1.1 request/candidate/failure/bundle and AzureUsage are separately generated; Azure prompt `azure-extraction-prompt-v1`, configuration `azure-synthetic-v1`, extractor `azure-extractor-v1`. In-process requests require1.1. CLI upgrade occurs only on explicit Azure selection; Person 2 ratification remains pending. Shared foundation identifier/hash remain unchanged.

Configuration: actual `.env` readiness reports configured=true, hasTokenPriceCeiling=false, hasPricingReference=false, externalCalls=0. Existing course prices are zero and are not interpreted as free service. Live sends require explicit operator opt-in, reviewed positive `WAYFARER_AZURE_TOKEN_PRICE_CEILING_PER_M`, an opaque `WAYFARER_AZURE_PRICING_REFERENCE`, and a positive issued budget. A question is pending for one synthetic flight request, no retries, at most1,200 completion tokens, with user-approved spend and reviewed ceiling. The original no-provider-call constraint has not been assumed lifted by credential presence alone. Neither elapsed waiting time nor no answer grants permission.

Tests actually run:

- `python -m unittest discover -v`: **118 passed**, 0.981s, no errors/warnings. Full output `eval/results/azure-update-unittest-results.txt`.
- `python -m eval.smoke_azure`: all eight checks passed, one **mock** transport request, zero actual provider calls. `eval/results/azure-offline-smoke.json` labels the canned response and simulated usage. This is transport/boundary evidence, not model extraction performance.
- `python -m poc.wayfarer_ai --mode azure --check-config`: boolean readiness only, zero calls, saved to `eval/results/azure-config-readiness.json`.
- `python -m eval.run --output eval/results/fixture-evaluation-azure-update.json`: original six development cases retain32 facts/citations,6 policy passages,6 correct referral/reason outcomes, no failures. The preexisting user-modified `eval/results/fixture-evaluation.json` was preserved; a new result path was used.
- `python -m eval.smoke_person2`: original1.0 read-only consumer simulation still passes; actual Person 2 integration remains not run.
- All eight generated schema files checked against runtime models. `git diff --check` passed.

Independent review reproduced and fixed: public direct adapter budget/output-limit bypass; too-early retry from conflicting retry headers; rejection of valid empty tool-call arrays; high-precision reservations causing lost post-send accounting. Regressions passed before this final run. Reservations round upward to representable decimals before HTTP, retaining headroom for bounded retry totals. They use conservative UTF-8 sizing/frame allowance and a reviewed all-in price ceiling, not verified provider tokenizer/invoice amounts. ModelCostUsd remains null; unknown/ambiguous post-send usage remains explicit and reservations are not refunded for a retry.

Dependencies: HTTPX0.28.1 and its installed transitive packages pinned in `poc/requirements.lock`; no packages installed. Secrets, actual provider/model names and endpoint values are absent from reports. Development case values/pricing in tests are explicitly synthetic. Existing real-client archive, Harness workstream, deck, study guide and reusable scoping skill remain untouched. This update uses the existing `AI-Processing-part` branch and earlier explicit Git-publication authorization. Its new implementation/evidence files are committed and pushed separately from the preexisting modified fixture report; final Git verification supplies the publication outcome. It does not alter the initial publication record above.

Current task status: P1-04 implementation is now review-ready with offline transport evidence; live endpoint/model qualification remains pending permission/budget/pricing. P1-05/06 actual-model and client-data evaluations remain incomplete. OPEN-004/005/006/010 and approved policies/Finance truth still govern real data. Next ready step after the pending answer is the single bounded synthetic live request, then honest evaluation of its observed response; no broader model evaluation or raw data access is inferred.

Exact Azure-update files (preexisting modified fixture report excluded):

- `.env.example`
- `README.md`
- `design/azure-provider-integration.md`
- `design/contracts/ExtractionCandidateV1_1.schema.json`
- `design/contracts/ExtractionFailureV1_1.schema.json`
- `design/contracts/ExtractionRequestV1_1.schema.json`
- `design/contracts/SyntheticBundleV1_1.schema.json`
- `design/person-1-ai-boundary.md`
- `design/person-2-integration.md`
- `eval/fixtures/azure-narrative.json`
- `eval/results/azure-config-readiness.json`
- `eval/results/azure-offline-smoke.json`
- `eval/results/azure-offline-verification.json`
- `eval/results/azure-update-unittest-results.txt`
- `eval/results/fixture-evaluation-azure-update.json`
- `eval/smoke_azure.py`
- `eval/tests/test_azure_cli.py`
- `eval/tests/test_azure_contracts.py`
- `eval/tests/test_azure_pipeline.py`
- `eval/tests/test_azure_provider.py`
- `poc/person-1-checkpoint.md`
- `poc/prompts/azure-extraction-v1.txt`
- `poc/requirements.lock`
- `poc/wayfarer_ai/__main__.py`
- `poc/wayfarer_ai/azure_pipeline.py`
- `poc/wayfarer_ai/azure_provider.py`
- `poc/wayfarer_ai/contracts.py`
- `poc/wayfarer_ai/evidence.py`


## Authorized live baseline and lower-token implementation — 17 November 2026

The user's later answer explicitly authorizes synthetic provider baseline/tests and states “there is no cap,” with a preference for the cheapest solution. This replaces the earlier provider-call/spend gate for this synthetic development work. It does not authorize real-client data, ZIP processing, passport extraction, another provider, deployment, payment or Accounting. No price was invented and `.env` was read only locally without display/modification.

Implemented an explicit1.2 unpriced contract instead of inserting a fake high budget/rate. Required request `spendPolicy=user_approved_unpriced`, null maxCostUsd/reservedCostUsd, unverified pricing and actual usage make that choice visible. Both provider opt-ins are mandatory. Default priced1.1 and fixture1.0 remain intact; original eight schemas unchanged. One-attempt CLI conversion and all token/time/page limits remain. Twelve generated request/candidate/failure/bundle schemas now cover1.0/1.1/1.2; joint Person 2 ratification is still pending.

Actual provider sequence and evidence:

1. Live flight qualification succeeded:3 cited facts, scheduled23:55 and next-day actual00:40 separate;602 input/359 output tokens. `eval/results/azure-live-flight-smoke.json`.
2. Full-citation baseline ran six synthetic PROSE cases once, without retries. It matched20/32 expected facts; missing and injection cases stopped safely with INVALID_SCHEMA.4505 input/3190 output tokens. Original responses/reports remain in `eval/results/azure-live-baseline/`, including failures in denominators.
3. Two targeted diagnostics used2 further actual requests. Sanitized shape diagnostics identified uncited null absence and invalid copied citation metadata. Raw model content stayed only in temporary process memory and was never logged/saved. The same returned responses were revalidated locally after the absence fix, with no extra HTTP replay: missing became NeedsInformation, injection still failed citation shape. Summary and targeted-retest files describe the SAME2 calls and must not be double counted.
4. Lower-token wire format uses short issued citation handles instead of model-copied long digests/coordinates. Code expands handles to exact issued citations before strict checks; unknown handles and non-null uncited facts remain invalid. Prompt text/public logical output stay unchanged, and wire version is recorded separately. An uncited null becomes MISSING information; a cited explicit unknown remains a null candidate/AMBIGUOUS.
5. Compact live run used the EXACT SAME six-case inputs/dataset fingerprint, one call per case, no automatic retries. All32 expected facts/citations,6 policy passages and6 referral/reason outcomes matched, with zero failures.2910 input/1109 output tokens; combined4019 versus7695, a47.8% token reduction, output reduction65.2%. Mean observed latency3229.075ms versus5874.184ms for these individual runs, not a guarantee. `eval/results/azure-live-compact/` contains all validated outputs and input fixtures.

Complete development ledger:15 actual calls (1+6+2+6),9612 input/5931 output tokens. Prices and USD charges remain unverified/null. No embeddings, vector database, runtime agents, model/provider substitution or automatic retries. The lowest-token working variant tested is compact citations; this is not proof of the cheapest available deployment. The zero-call parser was evaluated on the same prose and matched0/32 facts; its original structured fixtures still pass. No ROI/salary or client-standard claim is made.

`eval/results/azure-token-baseline-comparison.json` records the paired comparison, all development calls, uncertainty and limitations. Both null normalization and wire projection changed before the optimized run, so correctness improvement is not isolated to one change. Cases are visible synthetic development data; no untouched holdout or real-client/Finance label is inferred. Original failures remain preserved. The optimized report records its as-run source fingerprints; subsequent counts-only provider diagnostics, error-accounting handling and corresponding tests changed four source/test files without changing the recorded requests. Final code is separately regression-verified.

Fresh final local suite: `python -m unittest discover -v` =>146 tests passed,1.121s, no failures/errors/warnings, saved in `eval/results/azure-live-unittest-results.txt`. Coverage now includes opt-in unpriced version separation, partial usage limits, malformed upgrade inputs, uncited-null normalization, compact handles/fabrication/authority rejection, safe actual token recovery after rejected model replies and one-attempt defaults. Independent review replayed saved responses OFFLINE and reproduced the report metrics/ledger; no further live requests were made by reviewers.

Current qualification: actual synthetic provider authentication/structured generation/extraction path works and is measured. P1-04's local synthetic integration path is verified; real-client processing location/retention/privacy approval and validated policies remain unresolved. P1-05/06 have actual synthetic model/evaluation evidence but cannot qualify client standards without Finance truth, permitted data, custody and Person 2 integration. The client archive and other workstream remain untouched. The initial offline-only status above is historical. The preexisting modified `eval/results/fixture-evaluation.json` remains outside this change.

Publish the current code, synthetic fixtures/reports and docs on the existing AI-Processing-part branch under the earlier Git authorization. Preserve all prior baseline artifacts and the unrelated fixture-report modification; do not stage credentials or bundles. Next permitted work is Person 2 contract/harness review and approved policy/Finance/sample decisions, not another broad provider sweep.

Exact live-baseline/optimization update paths (preexisting modified fixture report excluded):

- `.env.example`
- `README.md`
- `design/azure-provider-integration.md`
- `design/contracts/ExtractionCandidateV1_2.schema.json`
- `design/contracts/ExtractionFailureV1_2.schema.json`
- `design/contracts/ExtractionRequestV1_2.schema.json`
- `design/contracts/SyntheticBundleV1_2.schema.json`
- `design/person-2-integration.md`
- `eval/prose_cases.py`
- `eval/results/azure-live-baseline/comparison.json`
- `eval/results/azure-live-baseline/conflicting-response.json`
- `eval/results/azure-live-baseline/injection-response.json`
- `eval/results/azure-live-baseline/input-cases.json`
- `eval/results/azure-live-baseline/live-report.json`
- `eval/results/azure-live-baseline/missing-response.json`
- `eval/results/azure-live-baseline/normal-response.json`
- `eval/results/azure-live-baseline/parser-report.json`
- `eval/results/azure-live-baseline/scheduled-actual-response.json`
- `eval/results/azure-live-baseline/unknown-response.json`
- `eval/results/azure-live-code-verification.json`
- `eval/results/azure-live-compact/comparison.json`
- `eval/results/azure-live-compact/conflicting-response.json`
- `eval/results/azure-live-compact/injection-response.json`
- `eval/results/azure-live-compact/input-cases.json`
- `eval/results/azure-live-compact/live-report.json`
- `eval/results/azure-live-compact/missing-response.json`
- `eval/results/azure-live-compact/normal-response.json`
- `eval/results/azure-live-compact/parser-report.json`
- `eval/results/azure-live-compact/scheduled-actual-response.json`
- `eval/results/azure-live-compact/unknown-response.json`
- `eval/results/azure-live-diagnostic-summary.json`
- `eval/results/azure-live-flight-smoke.json`
- `eval/results/azure-live-targeted-retests.json`
- `eval/results/azure-live-unittest-results.txt`
- `eval/results/azure-token-baseline-comparison.json`
- `eval/run.py`
- `eval/run_azure.py`
- `eval/tests/test_azure_cli.py`
- `eval/tests/test_azure_contracts.py`
- `eval/tests/test_azure_pipeline.py`
- `eval/tests/test_azure_provider.py`
- `eval/tests/test_eval.py`
- `poc/person-1-checkpoint.md`
- `poc/wayfarer_ai/__main__.py`
- `poc/wayfarer_ai/azure_pipeline.py`
- `poc/wayfarer_ai/azure_provider.py`
- `poc/wayfarer_ai/contracts.py`
- `poc/wayfarer_ai/evidence.py`
- `scope/person-1-open-questions.md`
- `scope/person-1-traceability.md`


## Permitted-document and general-evaluation build — 18 November2026

The user authorized proceeding with the two remaining Person1 build items. Implemented both without reading `.env`, opening the restricted client archive, connecting to actual Person2 systems, installing packages or making new provider calls. The preexisting modified `eval/results/fixture-evaluation.json` remains untouched and excluded from publication.

**Permitted evidence1.3:** new strict sanitized reference/request/candidate/failure projection, processingContextRef and trusted authority/source/decoder protocols. The broker defaults to denial before any bytes are fetched or parsed, binds an expiring grant to the full request/provider/location/retention/client/passport context, verifies exact artifact metadata/SHA256, and rechecks expiry/revocation around reads/model/output. No client JSON flag supplies authority, no unpriced synthetic permission grants real-data permission, and no raw-upload CLI bypass exists. Person2 must implement/authenticate the service hooks and ratify schemas; no actual organizational approval or real input path was claimed connected.

**Document-to-page code:** bounded JSON section and PDF text decoding via already installed pypdf6.21.2, pinned in the lock. Exact physical pages/body anchors are retained; blank/image-only pages create explicit unreadable gaps. PDF parsing is after admission and full-byte integrity checks, isolated with wall/CPU/address-space and decoded-stream/work bounds, safe suppressed parser diagnostics and no OCR/external binaries. Upstream passport-safe sanitization/verification remains an external prerequisite. Tested encrypted/malformed/oversized/hash-mismatched/expanded-content files are all synthetic. A10MB expanded stream test failed with TIMEOUT when the new pre-parse limits were temporarily disabled, then passed with immediate BUDGET_EXHAUSTED after restoration, demonstrating the resource regression.

**General evaluation:** metadata-only manifests with arbitrary safe IDs, case/source hashes, families, development/test splits, exact label provenance and missing-label inventory. Trusted resolution/authorization replace fixed six-case assumptions; client permission is checked before reads and rechecked during processing. Cases/labels are snapshotted; labels never enter the processor argument. Source digests ignore mutable case IDs and block identical source sets across splits; differing revisions still need correct custodian grouping. Missing development labels are unscored/refused before model calls, and client final labels must be Finance-confirmed.

The custodian runner checks supplied frozen artifact versions, requires a custodian assertion and atomically reserves its configured final-run record before case reads. Failed, complete, in-progress and unknown records block a fresh attempt. The host must calculate honest observed fingerprints and use a stable protected ledger; this is neither a global identity service nor independent proof that a custodian has never seen the cases. Synthetic final demonstrations remain explicitly exposed synthetic data, not genuine heldout evaluation. Real final sets remain outside coding-agent folders and have not been supplied or inspected.

Verification actually run:

- `python -m unittest discover -v`: **199 passed**,2.912s, no failures/errors/warnings. `eval/results/admission-evaluation/tests.txt`.
- `python -m eval.smoke_permitted`: all8 checks true. Generated synthetic PDF+JSON -> mock admission -> bounded decoder -> HTTP MockTransport ->1.3 unverified result. Exact page/anchor, blank-page gap, denial before fetch, and cached-read revocation verified. Zero actual provider/client-data calls.
- `python -m eval.smoke_dataset`: all9 checks true. Arbitrary IDs, development/test metadata, nonzero test count, synthetic exposure label, frozen versions, protected repeat-run refusal and default denial of claimed client data verified. Demonstration uses one development and one exposed synthetic test case; it does NOT create an unseen client test set.
- Original12 machine schemas byte-for-byte unchanged; new three1.3 schemas and four admission/dataset/freeze schema exports match runtime models. `git diff --check` passed. Independent review found no remaining material issues after the PDF resource and source-split fixes.
- New fixture-mode accounting regression ensures nonzero/missing observed call counters cannot report zero provider spend or a disabled provider.

Evidence: `eval/results/admission-evaluation/verification.json`, `permitted-smoke.json`, `dataset-smoke.json` and `tests.txt`. The verification records current code hashes, not a new live-model performance claim. Prior15-call live synthetic results remain historical evidence; this build added zero live provider calls and zero actual client processing.

Current owned build status: permitted-data broker/document adapter and general evaluation/custodian interfaces are implemented and review-ready. Next dependencies are Person2 hook implementations and shared schema ratification, actual client permission/location/retention/passport-safe artifacts, approved policies/HR authority, Finance ground truth, genuine custodied data and integrated acceptance. Those dependencies are not marked complete. No Finance dashboard/calculator/approval/export or training/fine-tuning was added.

The implementation plan and detailed interface/trust-limit guide are in `design/permitted-evidence-and-evaluation-plan.md` and `design/permitted-evidence-and-evaluation.md`. Continue publishing owned code/tests/synthetic evidence on AI-Processing-part under the standing Git instruction, excluding the preexisting fixture-report change and all secrets/bundles.

Exact permitted-input/evaluation update paths (preexisting fixture report excluded):

- `README.md`
- `design/contracts/AdmissionGrant.schema.json`
- `design/contracts/EvaluationDatasetManifest.schema.json`
- `design/contracts/EvaluationDatasetMetadata.schema.json`
- `design/contracts/EvaluationFrozenConfig.schema.json`
- `design/contracts/ExtractionCandidateV1_3.schema.json`
- `design/contracts/ExtractionFailureV1_3.schema.json`
- `design/contracts/ExtractionRequestV1_3.schema.json`
- `design/permitted-evidence-and-evaluation-plan.md`
- `design/permitted-evidence-and-evaluation.md`
- `design/person-2-integration.md`
- `eval/custodian.py`
- `eval/datasets.py`
- `eval/fixtures/pdf_factory.py`
- `eval/fixtures/permitted_example.py`
- `eval/results/admission-evaluation/dataset-smoke.json`
- `eval/results/admission-evaluation/permitted-smoke.json`
- `eval/results/admission-evaluation/tests.txt`
- `eval/results/admission-evaluation/verification.json`
- `eval/run.py`
- `eval/smoke_dataset.py`
- `eval/smoke_permitted.py`
- `eval/tests/test_admission.py`
- `eval/tests/test_azure_contracts.py`
- `eval/tests/test_custodian.py`
- `eval/tests/test_datasets.py`
- `eval/tests/test_documents.py`
- `eval/tests/test_eval.py`
- `eval/tests/test_permitted_pipeline.py`
- `poc/person-1-checkpoint.md`
- `poc/requirements.lock`
- `poc/wayfarer_ai/admission.py`
- `poc/wayfarer_ai/azure_pipeline.py`
- `poc/wayfarer_ai/contracts.py`
- `poc/wayfarer_ai/documents.py`
