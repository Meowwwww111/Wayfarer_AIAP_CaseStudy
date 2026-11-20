# Person 1 AI boundary

Implemented local development projection, 17 November 2026. Source requirements: canonical source of truth v1.2, two-person plan v1.1 and role bundle v4. Current user authorization covers local synthetic implementation; all external and real-data restrictions remain.

## Architecture and ownership

```mermaid
flowchart LR
  F[Explicit synthetic JSON envelope] --> B[Mock scoped evidence broker]
  R[API-01 request] --> P[Bounded orchestration]
  B -->|API-03 exact sections| P
  P --> A[Deterministic fixture adapter]
  A --> V[Strict schema and source-support checks]
  V --> C[API-02 unverified candidates or safe failure]
  C --> H[Person 2 validator and human workflow]
  C --> E[Read-only development evaluator]
```

This is one in-process library, with a local command-line wrapper. The runtime has no agents, external tools, HTTP server, database, vector store or payment capabilities. Development subagents are unrelated to the two-person application staffing plan.

`contracts.py` defines the concrete V1 projection; `evidence.py` implements exact synthetic section admission/resolution; `parsing.py` handles the explicit fixture text grammar; `providers.py` contains the async adapter protocol, deterministic mock and disabled real-provider placeholder; `pipeline.py` validates/bounds the operation; `__main__.py` exposes the local wrapper. Versioned prompt instructions are in `poc/prompts/extraction-v1.txt`. `eval/` owns independent development truth, the runner and consumer smoke check.

Person 2 remains authoritative for admission/identity in the integrated app, current claim state, policy/HR applicability, factual adjudication, business validation, decimal entitlement calculation, immutable approvals, audit, export and downstream reconciliation. Person 1 never computes a payable amount or grants consent. `claimedAmount` preserves a source's exact decimal text; it is not entitlement.

## Shared-contract reconciliation

The reference contains logical schemas rather than an executable stack. No preexisting machine schemas or current application/checkpoint were found in this repository. The canonical docs are newer than versions named in some historical handoff prose; see `scope/person-1-traceability.md`.

| Item | Preserved/shared definition | Concrete local projection |
|---|---|---|
| Foundation | WAYFARER-POC-SHARED-v0.1 | Same identifier and foundation SHA256 `551afc3730b4be5f412da6abebfff954bddaf9534f41cbf954eb5d80bb7cd412` |
| API-01 | ExtractionRequestV1 | `schemaVersion=1.0`; exact refs, explicit field allowlist, prompt/config versions and limits |
| API-02 | ExtractionCandidateV1 | Strict unverified typed facts, null unknowns, exact citations, finite reasons/explanation, usage |
| API-03 | Scoped broker reads | Exact request/ref/page reads and citation resolution; synthetic broker only |
| Error behavior | Safe typed codes, identity, retryability | ExtractionFailureV1 envelope; nullable identity before a valid request exists |
| API-04/05 | Validation/calculation; human approval/export | Not implemented by Person 1 |
| API-06 | Evaluation observation | Local read-only fixture evaluation report; actual Person 2 observations pending |

These files materialize the proposed contract; they do not claim that Person 2 has frozen/approved it. Person 2 retains serial integration custody. Review generated schemas, fixtures, error mapping and these choices together before integration; version breaking changes and update both consumers together. No other role bundle or shared foundation is rewritten.

## Evidence and privacy boundary

The fixture envelope carries `dataClassification=synthetic`, `request`, and `artifacts`. It is a local mock broker setup, separate from API-01. Each artifact has an opaque non-passport-derived identity, version, SHA256 digest, document type, synthetic origin/attestation and exact pages/sections/anchors. Digests cover canonical UTF-8 JSON of the full synthetic pages: sorted keys, compact separators, `ensure_ascii=False`; default `readable=true` must be explicit in stored fixture JSON. Request page subsets may narrow issuance; claim, identity, reference categories, versions and metadata cannot change or expand. Limits can only narrow broker issuance.

The broker verifies digests, unique IDs/coordinates, issued scope, exact versions/pages and approved synthetic policy authority. Reads return immutable text with copied citations; no arbitrary file/URL tool exists. Relevant policy sections are selected by requested field names inside the already authorized policy refs. This is lexical retrieval of permitted passages, never policy/rate authority selection. All authorized claim sections remain available for the tiny baseline; no embedding/re-ranking is warranted by current fixtures.

Only explicit labelled synthetic section text is supported, e.g. `passengerCount: 12`. Unknown/invalid values become null candidates with AMBIGUOUS; absent fields and unreadable sections produce explicit gaps. Conflict values and all supporting citations are preserved. Mixed sections/pages retain coordinates; raw PDFs, images, scans and OCR are unsupported and are not silently read. The adapter cannot assess arbitrary natural-language facts or general document layouts.

A synthetic label is not production identity, client permission or sanitization. All real input classifications/origins are rejected. Harmless privacy/credential/MRZ sentinels are refused as regression tripwires; regexes do not guarantee that arbitrary raw input is passport-free. No real document, raw OCR-then-mask path or passport number is used. The restricted nested client archive and existing `.env` remain unopened. Document instructions cannot alter permissions, configuration, references, rates or consent. Output explanations are finite enums; document prose/provider errors are never diagnostics.

## Output checks and execution limits

JSON decoding rejects duplicate keys and non-finite values; schemas reject unknown fields, coercions, approval/total fields and invalid types. Candidate identity/version must match the request. Every fact's exact citation resolves to an allowed readable section and supports that labelled value. In this fixture grammar, omissions of contradictory/unknown facts and omitted support are rejected. Missing/conflicting/unreadable/policy reasons are checked independently. Existing mutable model instances are revalidated with serialization warnings disabled; provider code receives deep copies.

Defaults: two total attempts, five seconds for the operation, 20 pages, 10,000 estimated input units, 10,000 estimated output units, and zero allowed provider spend. Hard schema maxima: three attempts, 30 seconds, 50 pages and 50,000 input/output estimates. Each attempt consumes the full input estimate, including failed attempts. Only `TransientProviderError` retries, with a 10ms then 20ms delay within the remaining deadline. Permanent/schema/privacy/provenance failures stop immediately. A timeout consumes the remaining total deadline and is not retried. There is no financial side effect, persistent operation ledger, resumable approval or cross-call success cache in this stateless component; those are Person 2 responsibilities.

Sizing uses ceil(UTF-8 bytes/4), explicitly a fixture estimate, not actual model tokens. CLI envelopes are bounded to 1MB and `.json` files, and reject symlink inputs. The in-process caller supplies already admitted structured objects. Async adapter code is trusted implementation code and must cooperate with cancellation; `asyncio.wait_for` is not a sandbox for arbitrary blocking or cancellation-resistant plugins. The disabled actual adapter cannot incur spend; verified model tokenization, provider transport/SDK retry accounting, price-based cost enforcement and retention/region proof remain unimplemented/gated. No model latency or prices are invented.

## Evaluation and acceptance limits

The six exposed development families and independent labels live in `eval/fixtures/`. Results distinguish known facts, explicit unknowns/abstentions, expected citation recall, emitted citation precision, policy passage recall, referrals/reasons, failures, local latency and counters. Failed cases retain expected facts/citations/policies/referrals in denominators. Source/configuration/dataset fingerprints identify the measured local build. All actual model usage/cost fields remain null; fixture external spend is zero because no external calls occur. Infrastructure/setup/storage/support/maintenance/human review are unmeasured.

The current fixtures are a deterministic adapter baseline. They establish neither model extraction performance nor monetary correctness/client acceptance. No untouched holdout was created or read. Person 2 must custody a grouped final set outside both coding-agent workspaces, freeze all component/prompt/config/policy/evaluator versions, and run the final assessment once. Real labels require Finance validation. Exposed cases cannot later be described as untouched heldout data.


## Subsequent Azure extension

The preceding sections record the original schema1.0 fixture implementation. The later user request supplies Azure connection settings through `.env` and authorizes implementing what can be completed locally. The schema1.1 adapter/transport is now implemented and tested offline, with the original schema1.0 unchanged. See [Azure integration](azure-provider-integration.md) and the Azure checkpoint addendum for current status. Live call permission/budget/pricing, real-data and actual Person 2 integration remain separate gates. The initial descriptions of an unimplemented actual transport are historical; no live extraction result is claimed by this update.
