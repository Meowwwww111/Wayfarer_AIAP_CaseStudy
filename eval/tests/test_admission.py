"""Admission controls exercised solely with synthetic mock authority and bytes."""
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from contextlib import redirect_stderr
import unittest
import warnings

from pydantic import ValidationError

from poc.wayfarer_ai import contracts


FINGERPRINT = "a" * 64
PAGES = [{"page": 1, "sections": [{"section": "synthetic-summary", "anchor": "synthetic-tour", "text": "tourRef: SYNTHETIC-TOUR", "readable": True}]}]
CONTENT = json.dumps(PAGES, sort_keys=True, separators=(",", ":")).encode()


def request_data():
    reference = {"evidenceId": "synthetic-evidence", "claimId": "SYNTHETIC-CLAIM", "artifactId": "synthetic-artifact", "version": "synthetic-v1", "digest": hashlib.sha256(CONTENT).hexdigest(), "documentType": "claim", "origin": "sanitized", "attestationRef": "synthetic-attestation", "validationState": "permitted", "pages": [1]}
    return {"schemaVersion": "1.3", "operationId": "synthetic-operation", "correlationId": "synthetic-correlation", "claimId": "SYNTHETIC-CLAIM", "claimVersion": 1, "evidenceRefs": [reference], "policyRefs": [], "hrRefs": [], "allowedFields": ["tourRef"], "promptVersion": "azure-extraction-prompt-v1", "configurationVersion": "azure-permitted-v1", "processingContextRef": "synthetic-processing-context", "limits": {"maxAttempts": 1, "maxCostUsd": "1.00"}}


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        from poc.wayfarer_ai import admission
        self.admission = admission
        self.request = contracts.validate_request(request_data())
        self.source = self.Source(self)
        self.decoder = self.Decoder(self)
        self.authority = self.Authority(self)

    class Source:
        def __init__(self, test):
            self.test = test
            self.calls = 0
            self.content = CONTENT
            self.mediaType = "application/vnd.wayfarer.sections+json"
            self.override = None

        def fetch(self, reference):
            self.calls += 1
            ref = reference.model_copy(deep=True)
            if self.override:
                for name, value in self.override.items():
                    setattr(ref, name, value)
            return self.test.admission.AdmittedDocument(ref, self.mediaType, self.content)

    class Decoder:
        def __init__(self, test):
            self.test = test
            self.calls = 0
            self.pages = copy.deepcopy(PAGES)
            self.received_pages = []

        def decode(self, document, allowed_pages):
            self.calls += 1
            self.received_pages.append(list(allowed_pages))
            return [contracts.EvidencePage.model_validate(page) if isinstance(page, dict) else page for page in self.pages]

    class Authority:
        def __init__(self, test):
            self.test = test
            self.calls = 0
            self.denied = False
            self.override = {}

        def authorize(self, request, provider_fingerprint):
            self.calls += 1
            if self.denied:
                raise self.test.admission.BoundaryError("PRIVACY_BLOCKED")
            grant = {"grantId": "synthetic-grant", "requestDigest": self.test.admission.request_digest(request), "providerFingerprint": provider_fingerprint, "processingContextRef": request.processingContextRef, "processingLocationRef": "synthetic-location", "retentionPolicyRef": "synthetic-retention", "clientPermissionRef": "synthetic-client-permission", "passportBoundaryRef": "synthetic-passport-boundary", "permissionsVerified": True, "passportBoundaryVerified": True, "expiresAt": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
            grant.update(self.override)
            return self.test.admission.AdmissionGrant.model_validate(grant)

    def code(self, expected, action):
        with self.assertRaises(self.admission.BoundaryError) as caught:
            action()
        self.assertEqual(expected, caught.exception.code)
        return caught.exception

    def broker(self, **kwargs):
        return self.admission.PermittedEvidenceBroker(self.request, authority=self.authority, source=self.source, decoder=self.decoder, provider_fingerprint=FINGERPRINT, **kwargs)

    def test_version13_has_separate_strict_request_candidate_failure_projections(self):
        self.assertIs(type(self.request), contracts.ExtractionRequestV1_3)
        self.assertEqual("sanitized", self.request.evidenceRefs[0].origin)
        with self.assertRaises(ValidationError):
            contracts.validate_request({**request_data(), "permissionsVerified": True})
        data = request_data()
        data["evidenceRefs"][0]["origin"] = "synthetic"
        with self.assertRaises(ValidationError):
            contracts.validate_request(data)
        self.code("PRIVACY_BLOCKED", lambda: contracts.validate_bundle({"dataClassification": "synthetic", "request": request_data(), "artifacts": []}))
        self.assertTrue(hasattr(contracts, "ExtractionCandidateV1_3"))
        self.assertTrue(hasattr(contracts, "ExtractionFailureV1_3"))

    def test_default_denies_before_source_or_decoder_access(self):
        self.code("PRIVACY_BLOCKED", lambda: self.admission.PermittedEvidenceBroker(self.request, source=self.source, decoder=self.decoder, provider_fingerprint=FINGERPRINT))
        self.assertEqual(0, self.source.calls)
        self.assertEqual(0, self.decoder.calls)

    def test_exact_grant_binds_full_document_and_citation_coordinates(self):
        broker = self.broker()
        self.assertEqual(1, self.source.calls)
        self.assertEqual([[1]], self.decoder.received_pages)
        passages = broker.retrieve(self.request)
        self.assertEqual("tourRef: SYNTHETIC-TOUR", passages[0].text)
        self.assertEqual(hashlib.sha256(CONTENT).hexdigest(), passages[0].citation.digest)
        self.assertEqual(passages[0], broker.resolve(self.request, passages[0].citation))
        self.assertEqual(passages, broker.read(self.request, self.request.evidenceRefs[0], 1))
        self.assertNotIn(repr(CONTENT), repr(self.source.fetch(self.request.evidenceRefs[0])))

    def test_request_and_provider_context_cannot_be_changed(self):
        broker = self.broker()
        for name, value in [("operationId", "changed-operation"), ("processingContextRef", "changed-context"), ("allowedFields", ["leaderRef"]), ("configurationVersion", "changed-config")]:
            with self.subTest(name=name):
                request = self.request.model_copy(deep=True)
                setattr(request, name, value)
                with self.assertRaises(self.admission.BoundaryError):
                    broker.retrieve(request)
        request = self.request.model_copy(deep=True)
        request.limits.maxInputTokens -= 1
        self.code("UNAUTHORIZED_SCOPE", lambda: broker.retrieve(request))
        self.code("UNAUTHORIZED_SCOPE", lambda: broker.authorize_processing("b" * 64))
        self.assertEqual(1, self.source.calls)

    def test_grant_binding_and_expiry_denied_before_source(self):
        for override, code in [({"requestDigest": "b" * 64}, "UNAUTHORIZED_SCOPE"), ({"providerFingerprint": "b" * 64}, "UNAUTHORIZED_SCOPE"), ({"processingContextRef": "changed-context"}, "UNAUTHORIZED_SCOPE"), ({"expiresAt": (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()}, "PRIVACY_BLOCKED")]:
            with self.subTest(override=override):
                self.authority.override = override
                self.code(code, self.broker)
        self.assertEqual(0, self.source.calls)
        self.assertEqual(0, self.decoder.calls)
        with self.assertRaises(ValidationError):
            self.admission.AdmissionGrant.model_validate({"expiresAt": "2026-11-18T00:00:00"})

    def test_revocation_and_grant_policy_changes_block_cached_reads(self):
        for change in [{"grantId": "changed-grant"}, {"retentionPolicyRef": "changed-retention"}, {"clientPermissionRef": "changed-permission"}, {"passportBoundaryRef": "changed-boundary"}, {"processingLocationRef": "changed-location"}]:
            with self.subTest(change=change):
                self.authority.override = {}
                broker = self.broker()
                self.authority.override = change
                self.code("STALE_VERSION", lambda: broker.retrieve(self.request))
        self.authority.override = {}
        broker = self.broker()
        citation = broker.retrieve(self.request)[0].citation
        self.authority.denied = True
        self.code("PRIVACY_BLOCKED", lambda: broker.resolve(self.request, citation))
        self.code("PRIVACY_BLOCKED", lambda: broker.read(self.request, self.request.evidenceRefs[0], 1))

    def test_full_bytes_digest_metadata_media_type_and_size_checked_before_decode(self):
        self.source.content = b"SYNTHETIC-ALTERED-CONTENT"
        self.code("INVALID_PROVENANCE", self.broker)
        self.assertEqual(0, self.decoder.calls)
        self.source.content = CONTENT
        self.source.override = {"version": "synthetic-v0"}
        self.code("STALE_VERSION", self.broker)
        self.assertEqual(0, self.decoder.calls)
        self.source.override = None
        self.source.mediaType = "text/html"
        self.code("INVALID_PROVENANCE", self.broker)
        self.assertEqual(0, self.decoder.calls)
        self.source.mediaType = "application/pdf"
        self.source.content = b"x" * (5 * 1024 * 1024 + 1)
        self.code("BUDGET_EXHAUSTED", self.broker)
        self.assertEqual(0, self.decoder.calls)

    def test_decoder_page_subset_and_unique_coordinates_enforced(self):
        for pages in [[{**PAGES[0], "page": 2}], [PAGES[0], PAGES[0]], [{"page": 1, "sections": PAGES[0]["sections"] * 2}]]:
            with self.subTest(pages=pages):
                self.decoder.pages = pages
                self.code("INVALID_PROVENANCE", self.broker)

    def test_wrong_claim_stale_fabricated_citations_are_denied(self):
        broker = self.broker()
        citation = broker.retrieve(self.request)[0].citation
        for patch, code in [({"evidenceId": "wrong-claim"}, "UNAUTHORIZED_SCOPE"), ({"version": "synthetic-v0"}, "STALE_VERSION"), ({"digest": "b" * 64}, "INVALID_PROVENANCE"), ({"anchor": "synthetic-fabricated"}, "INVALID_PROVENANCE"), ({"page": 2}, "UNAUTHORIZED_SCOPE")]:
            with self.subTest(patch=patch):
                modified = citation.model_copy(update=patch)
                self.code(code, lambda: broker.resolve(self.request, modified))
        request = self.request.model_copy(update={"claimVersion": 2})
        self.code("STALE_VERSION", lambda: broker.retrieve(request))

    def test_malformed_mutable_decoder_output_never_leaks_diagnostics(self):
        section = contracts.EvidenceSection.model_validate(PAGES[0]["sections"][0])
        marker = "SYNTHETIC-ADMISSION-PRIVATE-MARKER"
        section.text = {"content": marker}
        self.decoder.pages = [contracts.EvidencePage(page=1, sections=[section])]
        stderr = io.StringIO()
        with warnings.catch_warnings(record=True) as captured, redirect_stderr(stderr):
            warnings.simplefilter("always")
            self.code("INVALID_SCHEMA", self.broker)
        self.assertEqual([], captured)
        self.assertNotIn(marker, stderr.getvalue())

    def test_grant_verification_flags_require_actual_booleans(self):
        for field in ("permissionsVerified", "passportBoundaryVerified"):
            for value in (False, 1, "true"):
                with self.subTest(field=field, value=value), self.assertRaises(ValidationError):
                    self.authority.override = {field: value}
                    self.authority.authorize(self.request, FINGERPRINT)

    def test_revocation_between_fetch_and_decode_prevents_parsing(self):
        original_fetch = self.source.fetch
        def fetch_then_revoke(reference):
            document = original_fetch(reference)
            self.authority.denied = True
            return document
        self.source.fetch = fetch_then_revoke
        self.code("PRIVACY_BLOCKED", self.broker)
        self.assertEqual(1, self.source.calls)
        self.assertEqual(0, self.decoder.calls)

    def test_typed_permitted_request_cannot_hide_inside_synthetic_bundle(self):
        self.code("PRIVACY_BLOCKED", lambda: contracts.validate_bundle({"dataClassification": "synthetic", "request": self.request, "artifacts": []}))

    def test_new_schema_exports_match_models(self):
        from pathlib import Path
        for name in ("ExtractionRequestV1_3", "ExtractionCandidateV1_3", "ExtractionFailureV1_3"):
            with self.subTest(name=name):
                self.assertEqual(json.loads(Path("design/contracts", name + ".schema.json").read_text()), getattr(contracts, name).model_json_schema())

    def test_total_text_and_requested_page_budgets_are_bounded(self):
        self.decoder.pages = [{"page": 1, "sections": [{"section": "synthetic-section", "anchor": f"synthetic-anchor-{i}", "text": "x" * 20000, "readable": True} for i in range(11)]}]
        self.code("BUDGET_EXHAUSTED", self.broker)
        self.assertEqual(1, self.source.calls)


if __name__ == "__main__":
    unittest.main()
