# Permitted evidence and general evaluation handoff

18 November2026. New code is verified using synthetic bytes, mock authorities and offline HTTP only. It does not approve real data, establish authenticated production identity, connect Person2's actual application, or create an untouched holdout.

## Input and authority boundary

Existing1.0–1.2 synthetic APIs remain compatible. New `ExtractionRequestV1_3`, `ExtractionCandidateV1_3` and `ExtractionFailureV1_3` use schema1.3, `configurationVersion=azure-permitted-v1`, the existing Azure extraction prompt and `processingContextRef`. References use `origin=sanitized`. This is a versioned representation of the existing logical shared foundation, pending Person2 ratification; no other role bundle is modified.

There is deliberately no permitted raw-upload bundle or real-data CLI flag. JSON asserting `sanitized`, `permissionsVerified`, or an attestation ID cannot grant permission. Person2 must inject trusted Python authority and source implementations, whose server-side code verifies identity, client permission, processing location/provider, retention and passport-safe upstream sanitization. The authority hook is a trust boundary, not an identity provider or cryptographic proof supplied by this library.

The integration is:

```python
from poc.wayfarer_ai.admission import PermittedEvidenceBroker
from poc.wayfarer_ai.documents import AdmittedDocumentDecoder
from poc.wayfarer_ai.azure_pipeline import process_azure_request_async

broker = PermittedEvidenceBroker(
    issued_request,                    # explicit1.3, opaque refs and exact pages
    authority=verified_host_authority,  # Person2 implements and authenticates
    source=admitted_host_source,        # Person2 resolves opaque IDs, no arbitrary URL
    decoder=AdmittedDocumentDecoder(),
    provider_fingerprint=approved_provider_fingerprint,
)
result = await process_azure_request_async(issued_request, broker, configured_provider)
# Still an unverified candidate. Person2 validates business facts and authority.
```

`authority.authorize(request, provider_fingerprint)` returns an `AdmissionGrant`: exact canonical request digest, current expiring grant ID, processingContextRef, provider fingerprint, permission/location/retention/passport-boundary references and strictly true verified states. Nothing in the document chooses these values. Missing authority uses `DenyAdmissionAuthority`, refusing before fetch/decode. Renewals may extend expiry, but changing grant identity or policy references invalidates the cached operation. A changed claim/version/operation/field/page/budget/context requires a newly issued request and broker.

`source.fetch(reference)` returns `AdmittedDocument(reference,mediaType,content:bytes)` from a trusted admitted store. The broker verifies exact metadata and full raw-byte SHA256 before calling the decoder. The provider fingerprint is SHA256 of the configured endpoint string plus `|` plus chat deployment; it excludes the key. The host must map this to its approved service/region/retention/deployment revision. The pipeline rechecks the actual provider fingerprint before sending and permission again before returning. Revocation prevents cached reads/output while retaining already-observed usage.

No unpriced synthetic permission is reused for client processing.1.3 retains the priced budget interface; actual provider usage requires its own positive reviewed pricing/budget and the trusted admission grant. The user's earlier uncapped authorization covered synthetic testing, not client data.

## Document support and bounds

Allowed media types are `application/pdf` and `application/vnd.wayfarer.sections+json`. The latter contains an array of existing `EvidencePage` objects with exact sections/anchors/readability. Only issued pages are returned. The raw-byte digest covers the admitted artifact, unlike the older synthetic canonical-page digest; consumers must not interchange these digest definitions.

PDF decoding uses already installed/pinned pypdf6.21.2 on in-memory approved bytes, with no OCR, password recovery, attachments, JavaScript or external conversion binaries. Physical page numbers remain1-based; extracted body anchors are `page-N-text`. Blank/image-only pages are explicit unreadable sections and generate review gaps. No raw OCR followed by masking is introduced. Upstream must sanitize and attest all relevant PDF layers/content before this stage; parsing is not sanitization and cannot establish that an arbitrary file contains no passport data.

Bounds:5,000,000 source bytes/artifact, at most50 requested pages,20,000 text characters/section and200,000 total selected characters. PDF parsing is isolated in a spawned worker with a default5s deadline,256MiB address-space limit, CPU limit,1MB decoded-stream limits, bounded parsing work/page-tree and external JBIG2 decoder disabled. Malformed/encrypted/out-of-range PDF pages fail with safe codes; resource exhaustion cannot become a successful zero-value result. Library warnings/exception bodies remain inside the worker. Linux resource controls are required; unsupported worker setup fails closed. The child parser is terminated on deadline.

## Dataset interface

The original six-case loader remains a demo. New `eval.datasets.DatasetManifest` is metadata only: dataset/version/classification and arbitrary safe case IDs, group/family IDs, split (`development` or `test`), revision, opaque case/label references, label authority/status, full case digest and separate source digest. It cannot contain documents/labels, arbitrary paths, URLs or dynamic code imports.

Full case SHA256 binds the resolved case envelope, source and expected labels. `sourceDigest` separately binds sorted primary evidence `(documentType,digest)` sets, ignoring mutable case/operation/family/split IDs; it falls back to policy/HR identities when primary evidence is absent. Identical source sets cannot cross splits merely through renamed case IDs. Related revisions with different content hashes still require correct custodian family grouping. A digest is not proof of independent sampling or authority.

The injected `resolver.resolve(descriptor)` returns the permitted old-style case projection: `caseId`, `family`, `revision`, `split`, `bundle`, `expected`. Real case bundles can contain the1.3 request/reference projection, with document retrieval left to the admitted broker. Labels are never passed to the extraction processor. The loader rechecks case/source digests, identity, classification and strict expected-value structure. Missing development labels remain visible and unscored; they do not trigger a provider call. Final test labels must be complete; client labels must be Finance-confirmed with versioned provenance.

`load_dataset(manifest, split=..., resolver=..., authority=...)` returns `LoadedDataset(cases,metadata)`. Sanitized-client datasets require a trusted dataset authority before any resolution. A test split always requires a trusted custodian; permission is rechecked around resolution/processing and before final reporting. Synthetic test demonstrations remain `exposureState=synthetic_demo`; actual unseen-client status is only a `custodian_asserted_unseen` procedural assertion, not an independently proven fact.

## Custodian final-run interface

```python
from eval.custodian import run_dataset, AtomicRunLedger

report = run_dataset(
    manifest, split='test', resolver=custodian_resolver,
    processor=admitted_extraction_processor,
    authority=verified_dataset_authority,
    frozen=frozen_versions,
    observed_fingerprint=current_observed_freeze_fingerprint,
    ledger=AtomicRunLedger(custodian_controlled_record_path),
    mode='azure',
    citation_resolver_factory=admitted_citation_resolver_factory,
)
```

The processor receives the case input only; a separate factory supplies citation resolution through the permitted broker. Client reports expose safe metadata/counts, not document text, expected values, raw model replies or credentials. Dataset classification/split/count/label provenance are supplied by validated metadata instead of hardcoded synthetic-development labels. Failures/abstentions stay in denominators and unknown labels/usage remain explicit.

`CustodianFrozenConfig` records version+digest for extraction, prompt, configuration, provider, policy, harness and evaluator. The trusted host must calculate observed values from actual artifacts/service configuration; comparing a caller-supplied fingerprint does not prove cloud weights are immutable. Final tests reject missing/drifted freezes before case reads. Group/source split checks and label/custody preflight occur before processing.

The ledger atomically claims its operator-selected record before reading final case content. Existing complete, failed, unknown or in-progress records reject another run; a failed attempt never becomes a fresh success. Only safe run metadata/report digest are persisted. The custodian must use a stable protected record for that final dataset: this local ledger is not a global identity/storage service and cannot prevent a trusted operator intentionally choosing a different path. A fix after exposure requires a fresh set or an explicitly qualified reassessment.

## Replay and remaining dependencies

These commands are offline, contain no real data and read no `.env`:

```bash
python -m eval.smoke_permitted
python -m eval.smoke_dataset
python -m unittest discover -v
```

The first demonstrates generated synthetic PDF+JSON, deny-before-fetch,1.3 output, exact citations, blank-page gaps and revocation. The second uses arbitrary IDs with development/test metadata, frozen code references, final-run replay refusal and default denial of a manifest merely declaring client data. Its test case is exposed synthetic data and must not be called a new unseen test set.

The code paths are ready for Person2's hook implementations and joint contract review. Required external milestones remain client permission/location/retention/passport-safe handling, admitted artifacts, approved policy/HR authority, Finance labels, genuine custodied final cases and actual harness integration. No real client archive or final case was inspected to build or test these paths.
