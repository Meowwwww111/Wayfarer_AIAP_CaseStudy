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
