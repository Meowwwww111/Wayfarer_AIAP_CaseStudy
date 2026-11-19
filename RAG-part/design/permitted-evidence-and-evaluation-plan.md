# Permitted evidence and general evaluation implementation plan

18 November 2026. Authorized by the user's “proceed” after the two remaining Person 1 build items. This authorizes code and synthetic verification, not real archive inspection or removal of client-data gates. Preserve the existing user-modified fixture report. Existing Git publication permission remains scoped to this project branch.

## Design and chosen approach

Keep one in-process AI component. Add a trusted Person 2 authority/source boundary rather than a new identity/database/service product. Authorization must precede source fetch or document parsing; a document/manifest boolean is never authority. The default denies all permitted-data access. Preserve 1.0–1.2 machine schemas and synthetic paths; explicitly version the new priced permitted request/candidate/failure as1.3. Actual Person 2 connection and client permission remain pending.

The admitted source supplies an opaque exact reference and bounded immutable bytes, not an arbitrary path/URL. Verify its full SHA256 and metadata before decoding. Support canonical section JSON and PDF text layers from explicitly approved sanitized artifacts. Keep exact physical pages; no OCR, attachments, JavaScript, raw-document upload, passport extraction or masking. pypdf6.21.2 is already installed; pin it rather than install packages. Blank/image-only pages become explicit unreadable gaps. Test every path with synthetic documents and labelled mock authority, never client content.

Add a metadata-only evaluation manifest and injected custodian case resolver. Arbitrary safe case IDs replace six hardcoded IDs in the general path. Preserve the existing six-case demo loader. Enforce family isolation across development/test, explicit label authority and label completeness, frozen code/prompt/configuration/provider/policy references, a custodian assertion and one-attempt evaluation ledger. Final test content stays outside coding-agent workspaces. Synthetic custodian demonstrations must not be called independent heldout evaluation.

## Files and tasks

- [x] **Admission foundation**: versioned1.3 models in `poc/wayfarer_ai/contracts.py`; new `admission.py` with `PermittedEvidenceBroker`, `AdmissionGrant`, `AdmittedDocument`, trusted authority/source/decoder protocols. Tests reject missing authority before fetch, changed context/provider/claim/version/digest/pages, revoked/expired grants, mutable payloads and unknown fields. Existing broker remains synthetic-only.
- [x] **Document decoding and pipeline integration**: new `documents.py` for bounded admitted JSON/PDF decoding, using already installed pypdf with isolated parsing and safe errors; integrate exact1.3 request into existing Azure request seam only through PermittedEvidenceBroker. Bind the grant to actual endpoint/deployment fingerprint before content/model use; recheck permission on reads and before output. Tests cover PDF pages, blank/scanned pages, malformed/encrypted/oversized input, no parse before authorization, no raw errors and existing synthetic compatibility.
- [x] **General evaluation**: `eval/datasets.py`, `eval/custodian.py`, generic `evaluate` metadata/resolver options and tests. Metadata manifest only, opaque references/hashes, no arbitrary manifest file imports/URLs. Verify resolver output against hashes, group/split/label/config metadata; deny final run without trusted custodian and freeze. Failures/abstentions remain denominators. Atomic run claim prevents repeated final runs, including unknown/in-progress outcomes. Report actual classification/split and privacy-safe metrics; no raw inputs/labels/responses in client reports.
- [x] **Handoff/verification**: synthetic broker/document/evaluation integration smoke, schema exports, README/integration guide/checkpoint and measured offline report. Run all tests, no new provider calls needed; independent review and fixes. Commit/push only owned changes to existing branch, excluding preexisting fixture report and restricted data.

## Public interface alignment

PermittedEvidenceBroker consumes an explicit ExtractionRequestV1_3 and actual provider fingerprint. A trusted authority `authorize(request, provider_fingerprint)` returns a current expiring grant bound to the request digest and processing-policy references. A trusted source `fetch(reference)` returns AdmittedDocument(reference,mediaType,content bytes); a decoder `decode(document,allowed_pages)` returns existing EvidencePage objects. All diagnostics are finite safe codes. Shared output remains unverified and Person 2 owns business authority.

The general evaluator consumes validated resolved cases plus explicit DatasetMetadata and an injected citation resolver for permitted evidence; it does not infer real-data permission from dataset labels. A final custodian run additionally needs a trusted dataset authorization hook, a frozen fingerprint and an atomic ledger reservation. No training/fine-tuning or statistical thresholds are introduced.

## Review focus

- Grant replay, source access before admission, provider/context mismatch, expiry/revocation and widened page/field/token scope.
- Full artifact hash versus selected page identity; no PDF parsing of unattested bytes; parser output/exception privacy and hard bounds.
- Dataset path traversal, hashes, family leakage, missing/false Finance labels, source/label privacy and real holdout exposure.
- Freeze drift, concurrent/failing final runs and ledger reuse cannot generate a fresh success or silently drop failed cases.
- Legacy schemas and six-case outputs remain compatible; synthetic simulations never become client acceptance.
