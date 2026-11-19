# Person 2 integration handoff

Current status, 18 November 2026: the user now owns both workstreams. The normalized AI batch is connected through `PackAuthority` to `FinanceHarness`; the supplied Person 2 bundle remains unchanged. The server independently validates source scope, values, current reference context and calculated results before storing claims. Existing API 1.0–1.3 candidate validators are reused by the compatibility adapter rather than forked. See [the harness plan and interfaces](harness-build-plan.md), [coverage](../scope/harness-traceability.md) and [full-pack evidence](../eval/results/harness-integration.json).

The original notes below describe the earlier handoff/library stage. Separate-person contract ratification is no longer an outstanding staffing dependency. Real identity, permitted real-client intake and actual Accounting mapping still require their respective client decisions; local demo integration does not qualify those environments.

## Contract and examples

Shared contract `WAYFARER-POC-SHARED-v0.1`, foundation SHA256 `551afc3730b4be5f412da6abebfff954bddaf9534f41cbf954eb5d80bb7cd412`; concrete machine `schemaVersion=1.0`.

- API-01: `design/contracts/ExtractionRequestV1.schema.json`.
- API-02: `design/contracts/ExtractionCandidateV1.schema.json`.
- Safe failures: `design/contracts/ExtractionFailureV1.schema.json`.
- Local fixture wrapper only: `design/contracts/SyntheticBundle.schema.json`.
- Complete example: `eval/fixtures/normal.json` contains `request` plus the local synthetic broker artifacts.
- Measured responses: `eval/results/normal-response.json`, `missing-response.json`, `conflicting-response.json`, `scheduled-actual-response.json`, `unknown-response.json`.
- Disabled-provider response: `eval/results/provider-disabled-response.json`.

Generated schema files come from `contracts.py`; regenerate using each class's `model_json_schema()` with sorted JSON when intentionally changing the projection. Runtime semantic validators enforce invariants beyond JSON Schema (field/unit consistency, exact provenance, all conflicts/support), so schema validation alone does not qualify a candidate.

## In-process seam

Run from the repository root. No credentials or external calls are required.

```python
import json
from pathlib import Path
from poc.wayfarer_ai.contracts import SyntheticBundle, ExtractionCandidateV1
from poc.wayfarer_ai.evidence import EvidenceBroker
from poc.wayfarer_ai.pipeline import process_request, validate_candidate

fixture = SyntheticBundle.model_validate(
    json.loads(Path('eval/fixtures/normal.json').read_text()))
broker = EvidenceBroker(fixture)  # explicitly a local synthetic broker simulation
request = fixture.request        # API-01: no text, arbitrary paths or URLs
result = process_request(request, broker)  # API-02 or typed failure envelope
if 'error' not in result:
    candidate = ExtractionCandidateV1.model_validate(result)
    validate_candidate(candidate, request, broker)
    # Pass unverified candidate to YOUR business validator; do not mark approved.
```

Async application hosts use `await process_request_async(request, broker)`; `process_request` uses `asyncio.run` and must not run inside an existing event loop. `process_bundle`/`process_bundle_async` are fixture harness conveniences, not alternative production document-intake endpoints.

API-03 methods: `broker.read(request, reference, page) -> list[Passage]`, `retrieve(request) -> list[Passage]`, `resolve(request, Citation) -> Passage`. Passage contains a copied `citation`, `text` and `readable` flag. Refs include evidence ID, opaque artifact/version/digest, claim scope, permitted source and attestation, document type and exact pages. Policies require policy ID, authority ref and `policyStatus=approved`; real applicability/effective dates are your authority, not lexical retrieval. HR refs expose only selected permitted section fields. This implementation enables only `EvidenceBroker` over synthetic artifacts; replacing it with a production broker requires gated, reviewed integration.

`Provider.extract(request, passages)` is an async read-only seam returning API-02 JSON. `FixtureProvider` parses the explicit synthetic grammar. `DisabledProvider` always refuses. Passing document instructions cannot select an adapter or enable tools. The provider code argument is for trusted local implementations/tests; it is not a document-controlled plugin or sandbox.

## Unknowns, conflicts and authority

Allowed fields: leaderRef, tourRef, tripStartDate, tripEndDate, scheduledDeparture, actualDeparture, timeZone, passengerCount, staffStatus, claimedAmount, currency. Unknowns are `value=null` with AMBIGUOUS; absent facts are absent plus MISSING. Integers stay integers; monetary claimed facts preserve decimal strings and a separate currency candidate; date-times require seconds and explicit offsets. `staffStatus=unknown` is accepted by the logical type but the fixture parser normalizes an unknown source to null. There is no confidence-based authority.

Conflicting values remain separate facts and a CONFLICTING discrepancy cites all sources. Unreadable sections are global UNREADABLE issues. POLICY_MISSING means there was no relevant permitted approved policy passage; it cannot authorize a zero entitlement. Explanations are fixed `UNVERIFIED_CANDIDATES` or `REVIEW_REQUIRED` enums, not arbitrary source prose.

Candidate `outcome` is an advisory extraction diagnostic: ExtractedUnverified or NeedsInformation. It does not transition your application state. Map MISSING/AMBIGUOUS/CONFLICTING/UNREADABLE to the appropriate review flow; map unavailable policy authority to your canonical Policy Blocked state. Even an apparently complete candidate still needs your current-version, business/authority and human checks. The 23:55 scheduled versus next-day00:40 actual case returns distinct facts and no eligibility, extra-day or payable calculation.

## Safe failures and retry behavior

All terminal responses have schema/contract, operation/correlation/claim/version (null when intake did not produce a valid request), finite error code, `retryable=false` and usage counters. CLI returns status2 for terminal failures and status0 for a valid unverified/referral candidate. No arbitrary provider exception or raw malformed output is included.

| Code | Integration action |
|---|---|
| INVALID_SCHEMA | Reject candidate/request; correct contract/fixture; no blind retry |
| INVALID_PROVENANCE | Reject unresolved/unsupported citation; obtain current permitted evidence |
| UNAUTHORIZED_SCOPE | Reject claim/operation/page/field/limit broadening; do not broaden tools |
| STALE_VERSION | Obtain current claim/evidence request; do not reuse an old candidate |
| PRIVACY_BLOCKED | Stop intake; resolve approved upstream boundary through OPEN-004 |
| POLICY_BLOCKED | Resolve approved applicability/authority; no payable result |
| PROVIDER_DISABLED | Actual endpoint/permissions/transport not implemented; OPEN-004/005 |
| UNSUPPORTED_VERSION | Reconcile schema/prompt/configuration together |
| TRANSIENT_PROVIDER_FAILURE | Built-in allowed attempts exhausted; caller decides a new bounded operation |
| TIMEOUT | Total operation deadline expired; do not infer a result |
| BUDGET_EXHAUSTED | Operation refused/exhausted an issued limit; no false success |
| PROVIDER_FAILURE | Permanent unexpected adapter failure; safe code only, investigate locally |

No downstream side effects are retried, no automatic approval occurs, and no operation ID implies a durable financial idempotency record. Person 2 owns authoritative operation fingerprints, concurrency, outcome reconciliation and persistence. An identical call can be recomputed safely by this stateless read-only component.

## Consumer check and joint next step

```bash
python -m eval.smoke_person2
python -m unittest discover -s eval/tests -v
```

The smoke check validates identity, candidate schema and exact citations, and rejects stale refs and approval fields. It is a synthetic consumer simulation, not proof that Person 2's actual app is integrated. Before SH-01 ratification, review enums/nulls/units, schema hashes, error mapping, issue semantics, fixture IDs/digests and missing-policy behavior. Person 2 should call the seam in their harness and execute affected integration cases; record joint review and versions serially. Do not silently copy/fork schemas into competing workstreams.

Next gated milestones: approved upstream sanitization/identity, specifically verified provider/location/retention/pricing, approved policies/HR authority, permitted real inventory with Finance truth, and custodied grouped holdout. No provider, raw data, financial system, deployment or shared-remote action is enabled by these files.


## Azure schema1.1 extension

The original schema1.0 fixture seam above is retained. Azure now has explicit `ExtractionRequestV1_1`, `ExtractionCandidateV1_1`, `ExtractionFailureV1_1`, `SyntheticBundleV1_1` and `AzureUsage`, with corresponding generated schemas in `design/contracts/`. Use `validate_request`/`validate_bundle` for version dispatch and `process_azure_request` / `process_azure_request_async` from `azure_pipeline.py` with the same synthetic broker. In-process calls require an explicit1.1 request; CLI upgrade happens only on explicit Azure mode selection. See [Azure design](azure-provider-integration.md) for the versioned prompt/configuration and transport/budget gates. This extension is pending your ratification; it does not alter schema1.0 or authorize real client data.

`validate_azure_candidate` checks exact permitted coordinates and literal value support. It cannot prove semantic assignment/completeness in prose; apply your fact review, approved policy authority and calculation controls. The adapter's model content cannot set identity, units, usage, approval or a payable amount. Run `python -m eval.smoke_azure` for an offline HTTP-backed seam check; its canned response is not actual provider integration evidence.


## Live synthetic1.2 handoff

The user explicitly approved unpriced synthetic testing. New1.2 models (`ExtractionRequestV1_2`, `ExtractionCandidateV1_2`, `ExtractionFailureV1_2`, `SyntheticBundleV1_2`) distinguish a null USD cap/reservation and required request `spendPolicy=user_approved_unpriced`; usage reports unverified pricing and actual token counts where known. The1.0/1.1 schemas remain unchanged. Use existing version-dispatch helpers and `process_azure_request` with a1.2 request plus `AzureProvider(config, allow_external=True, allow_unpriced=True, citation_handles=True)` for the measured lower-token path. Your broker must issue the exact synthetic request and its bounded context; no request/handle may widen that scope.

Compact handles are internal to the model exchange; returned candidates still contain complete exact citations. Valid unknown output with no citation becomes an explicit MISSING issue, not an uncited/null fact or zero entitlement. Both known token counters are guarded independently; invalid/unknown citation responses preserve available actual usage. No model/citation format can approve a claim.

Current measured evidence:6/6 optimized development cases,32/32 facts/citations,6/6 referral/reason outcomes; original baseline failures and15-call development ledger are in `eval/results/azure-token-baseline-comparison.json`. These are live synthetic tests, not your application's integrated acceptance. Review schema1.2 compatibility/authority semantics and connect your authoritative validator; approved real-data/Finance/holdout work is still gated.


## Permitted evidence1.3 and general evaluation connection

The next integration paths are now implemented rather than placeholder instructions. Read [the permitted evidence/evaluation guide](permitted-evidence-and-evaluation.md). You supply authenticated `AdmissionAuthority` and `AdmittedSource` implementations to `PermittedEvidenceBroker`; it denies before access by default and revalidates exact provider/request/policy context. `AdmittedDocumentDecoder` supports approved sanitized PDF text layers and page-section JSON, verifies hashes and preserves exact physical pages. No raw client upload/permission bypass or OCR path is provided.

New1.3 request/candidate/failure schemas separately version sanitized references and processingContextRef; original1.0–1.2 models remain unchanged. Its priced model gates do not inherit the user's synthetic unpriced permission. Only synthetic mock authority/source/HTTP exercised this new path; actual client readiness and your service integration remain pending.

For evaluation, provide a custodian-controlled metadata manifest, case resolver, dataset authority, processor and admitted citation resolver to `eval.custodian.run_dataset`. New loaders accept arbitrary case IDs and actual split/provenance. Group/source hashes prevent direct split reuse; labels stay outside model inputs. Final runs require complete labels, freeze equality and a protected atomic run record. Keep real final cases outside coding-agent folders and report custodianship as an assertion, not proof of independence. Run the two offline smoke commands in the guide before connecting your real services.
