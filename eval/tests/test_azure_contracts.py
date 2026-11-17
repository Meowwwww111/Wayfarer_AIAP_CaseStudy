"""Versioned synthetic Azure contracts; no credentials, provider calls, or files."""
from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import unittest
import warnings

from pydantic import ValidationError

from eval.tests.test_evidence import bundle_data
from poc.wayfarer_ai import contracts
from poc.wayfarer_ai.evidence import EvidenceBroker
from poc.wayfarer_ai.errors import BoundaryError


def azure_bundle_data():
    data = bundle_data()
    data["request"].update(schemaVersion="1.1", promptVersion="azure-extraction-prompt-v1",
                           configurationVersion="azure-synthetic-v1")
    return data


def azure_candidate_data():
    return {
        "schemaVersion": "1.1", "operationId": "op-001", "correlationId": "corr-001",
        "claimId": "SYNTH-001", "claimVersion": 1, "facts": [],
        "missingInformation": [], "discrepancies": [], "policyPassages": [],
        "explanation": "UNVERIFIED_CANDIDATES", "outcome": "ExtractedUnverified",
        "extractorVersion": "azure-extractor-v1", "usage": {},
    }


class ContractAssertions(unittest.TestCase):
    def model(self, name):
        model = getattr(contracts, name, None)
        self.assertIsNotNone(model, f"{name} must be available at the versioned boundary")
        return model

    def code(self, expected, action):
        with self.assertRaises(BoundaryError) as context:
            action()
        self.assertEqual(expected, context.exception.code)


class AzureContractTests(ContractAssertions):
    def test_legacy_models_and_machine_schemas_remain_compatible(self):
        bundle = contracts.SyntheticBundle.model_validate(bundle_data())
        self.assertEqual("1.0", bundle.request.schemaVersion)
        self.assertEqual("fixture-prompt-v1", bundle.request.promptVersion)
        self.assertEqual("local-fixture-v1", bundle.request.configurationVersion)
        self.assertEqual("fixture", contracts.Usage().mode)
        for name in ("ExtractionRequestV1", "ExtractionCandidateV1", "ExtractionFailureV1", "SyntheticBundle"):
            with self.subTest(model=name):
                saved = json.loads(Path(f"design/contracts/{name}.schema.json").read_text())
                self.assertEqual(saved, getattr(contracts, name).model_json_schema())

    def test_azure_request_retains_synthetic_reference_contract(self):
        request = self.model("ExtractionRequestV1_1").model_validate(azure_bundle_data()["request"])
        self.assertIsInstance(request, contracts.ExtractionRequestV1)
        self.assertEqual("1.1", request.schemaVersion)
        self.assertEqual("azure-extraction-prompt-v1", request.promptVersion)
        self.assertEqual("azure-synthetic-v1", request.configurationVersion)
        self.assertEqual("synthetic", request.evidenceRefs[0].origin)
        self.assertEqual(bundle_data()["request"]["evidenceRefs"],
                         [ref.model_dump(exclude_none=True) for ref in request.evidenceRefs])
        self.assertEqual(contracts.Limits().model_dump(), request.limits.model_dump())

    def test_azure_request_rejects_mixed_versions_and_real_origin(self):
        model = self.model("ExtractionRequestV1_1")
        for patch in ({"schemaVersion": "1.0"}, {"promptVersion": "fixture-prompt-v1"},
                      {"configurationVersion": "local-fixture-v1"}):
            with self.subTest(patch=patch), self.assertRaises(ValidationError):
                model.model_validate({**azure_bundle_data()["request"], **patch})
        data = azure_bundle_data()["request"]
        data["evidenceRefs"][0]["origin"] = "real"
        with self.assertRaises(ValidationError):
            model.model_validate(data)

    def test_azure_usage_records_estimates_separately_from_unknown_actual_cost(self):
        model = self.model("AzureUsage")
        usage = model.model_validate({"externalCalls": 2, "attempts": 2, "retries": 1,
                                     "modelInputTokens": 140, "modelOutputTokens": 75,
                                     "reservedCostUsd": "0.0300", "billingUnknown": True})
        self.assertEqual("azure", usage.mode)
        self.assertEqual(2, usage.externalCalls)
        self.assertEqual(140, usage.modelInputTokens)
        self.assertEqual(75, usage.modelOutputTokens)
        self.assertEqual("0.0300", usage.reservedCostUsd)
        self.assertIsNone(usage.modelCostUsd)
        self.assertEqual({"mode": "azure", "attempts": 0, "retries": 0, "pagesRead": 0,
                          "inputTokensEstimated": 0, "outputTokensEstimated": 0, "elapsedMs": 0.0,
                          "externalCalls": 0, "modelInputTokens": None, "modelOutputTokens": None,
                          "modelCostUsd": None, "reservedCostUsd": "0", "billingUnknown": False},
                         model().model_dump())

    def test_azure_usage_rejects_unverified_cost_and_invalid_counter_types(self):
        model = self.model("AzureUsage")
        invalid = [{"mode": "fixture"}, {"attempts": 4}, {"retries": 3}, {"attempts": True},
                   {"externalCalls": -1}, {"externalCalls": True}, {"externalCalls": None},
                   {"modelInputTokens": -1}, {"modelOutputTokens": "4"}, {"modelInputTokens": True},
                   {"modelCostUsd": "0.01"}, {"modelCostUsd": 0}, {"pagesRead": None},
                   {"reservedCostUsd": "-0.1"}, {"reservedCostUsd": "1e-3"},
                   {"reservedCostUsd": 0.1}, {"reservedCostUsd": "NaN"}, {"reservedCostUsd": None},
                   {"billingUnknown": None}, {"billingUnknown": "true"}, {"elapsedMs": float("inf")}]
        for patch in invalid:
            with self.subTest(patch=patch), self.assertRaises(ValidationError):
                model.model_validate(patch)

    def test_azure_candidate_has_typed_usage_and_preserves_unknown_fact(self):
        data = azure_candidate_data()
        data["facts"] = [{"factId": "fact-unknown", "claimId": "SYNTH-001", "field": "passengerCount",
                          "value": None, "unit": "persons", "citations": []}]
        candidate = self.model("ExtractionCandidateV1_1").model_validate(data)
        self.assertIsNone(candidate.facts[0].value)
        self.assertEqual("unverified", candidate.facts[0].status)
        self.assertEqual("azure", candidate.usage.mode)
        self.assertEqual("azure-extractor-v1", candidate.extractorVersion)
        for patch in ({"usage": None}, {"usage": {"mode": "fixture"}}, {"schemaVersion": "1.0"},
                      {"promptVersion": "fixture-prompt-v1"}, {"approval": True}):
            with self.subTest(patch=patch), self.assertRaises(ValidationError):
                type(candidate).model_validate({**data, **patch})
        with self.assertRaises(ValidationError):
            contracts.ExtractionCandidateV1.model_validate(candidate.model_dump())

    def test_azure_failure_is_safe_and_does_not_accept_provider_diagnostics(self):
        model = self.model("ExtractionFailureV1_1")
        data = {"operationId": None, "correlationId": None, "claimId": None, "claimVersion": None,
                "outcome": "Failed", "error": {"code": "INVALID_SCHEMA", "retryable": False}}
        failure = model.model_validate(data)
        self.assertEqual("1.1", failure.schemaVersion)
        self.assertEqual("azure-extraction-prompt-v1", failure.promptVersion)
        self.assertEqual("azure-synthetic-v1", failure.configurationVersion)
        self.assertEqual("azure", failure.usage.mode)
        for patch in ({"usage": None}, {"usage": {"mode": "fixture"}}, {"schemaVersion": "1.0"},
                      {"rawMessage": "provider diagnostic"}, {"error": {"code": "invented"}},
                      {"error": {"code": "INVALID_SCHEMA", "retryable": True}}):
            with self.subTest(patch=patch), self.assertRaises(ValidationError):
                model.model_validate({**data, **patch})

    def test_request_and_bundle_helpers_select_exact_supported_version(self):
        request_helper = self.model("validate_request")
        bundle_helper = self.model("validate_bundle")
        for data, request_name, bundle_name in (
                (bundle_data(), "ExtractionRequestV1", "SyntheticBundle"),
                (azure_bundle_data(), "ExtractionRequestV1_1", "SyntheticBundleV1_1")):
            with self.subTest(request=request_name):
                self.assertIs(type(request_helper(data["request"])), self.model(request_name))
                parsed = bundle_helper(data)
                self.assertIs(type(parsed), self.model(bundle_name))
                copied = bundle_helper(parsed)
                self.assertIsNot(copied, parsed)
                self.assertIsNot(copied.request, parsed.request)

    def test_helpers_reject_unknown_versions_without_fallback(self):
        for version in ("1.2", "2.0", None, 1.1, True):
            with self.subTest(version=version):
                data = bundle_data()
                data["request"]["schemaVersion"] = version
                self.code("UNSUPPORTED_VERSION", lambda: self.model("validate_request")(data["request"]))
                self.code("UNSUPPORTED_VERSION", lambda: self.model("validate_bundle")(data))

    def test_helpers_revalidate_mutable_instances_without_warning_leaks(self):
        parsed = self.model("SyntheticBundleV1_1").model_validate(azure_bundle_data())
        marker = "SYNTHETIC-PRIVATE-DIAGNOSTIC-MARKER"
        parsed.request.allowedFields = [{"private": marker}]
        stderr = io.StringIO()
        with redirect_stderr(stderr), warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            with self.assertRaises(ValidationError):
                self.model("validate_request")(parsed.request)
            with self.assertRaises(ValidationError):
                self.model("validate_bundle")(parsed)
        self.assertEqual([], captured)
        self.assertNotIn(marker, stderr.getvalue())

    def test_generated_azure_schemas_match_runtime_boundary(self):
        for name in ("ExtractionRequestV1_1", "ExtractionCandidateV1_1", "ExtractionFailureV1_1", "SyntheticBundleV1_1"):
            with self.subTest(model=name):
                model = self.model(name)
                path = Path(f"design/contracts/{name}.schema.json")
                self.assertTrue(path.is_file(), "new contract must have a reviewable machine schema")
                self.assertEqual(model.model_json_schema(), json.loads(path.read_text()))


class AzureBrokerTests(ContractAssertions):
    def test_azure_broker_preserves_exact_citation_and_synthetic_text(self):
        bundle = self.model("SyntheticBundleV1_1").model_validate(azure_bundle_data())
        broker = EvidenceBroker(bundle)
        passages = broker.retrieve(bundle.request)
        self.assertEqual(1, len(passages))
        ref = bundle.request.evidenceRefs[0]
        self.assertEqual({"evidenceId": ref.evidenceId, "version": ref.version, "digest": ref.digest,
                          "page": 1, "section": "flight", "anchor": "departure"},
                         passages[0].citation.model_dump())
        self.assertEqual(passages[0], broker.resolve(bundle.request, passages[0].citation))
        bundle.artifacts[0].pages[0].sections[0].text = "modified after issuance"
        self.assertIn("scheduledDeparture:", broker.retrieve(bundle.request)[0].text)

    def test_broker_rejects_version_prompt_and_configuration_changes_after_issuance(self):
        for bundle_name, data in (("SyntheticBundle", bundle_data()),
                                  ("SyntheticBundleV1_1", azure_bundle_data())):
            bundle = self.model(bundle_name).model_validate(data)
            broker = EvidenceBroker(bundle)
            for field, value in (("schemaVersion", "1.2"), ("promptVersion", "unissued-prompt"),
                                 ("configurationVersion", "unissued-config")):
                with self.subTest(bundle=bundle_name, field=field):
                    changed = bundle.request.model_copy(update={field: value})
                    self.code("UNAUTHORIZED_SCOPE", lambda: broker.retrieve(changed))

    def test_broker_rejects_cross_version_requests(self):
        legacy = contracts.SyntheticBundle.model_validate(bundle_data())
        azure = self.model("SyntheticBundleV1_1").model_validate(azure_bundle_data())
        self.code("UNAUTHORIZED_SCOPE", lambda: EvidenceBroker(legacy).retrieve(azure.request))
        self.code("UNAUTHORIZED_SCOPE", lambda: EvidenceBroker(azure).retrieve(legacy.request))

    def test_arbitrary_subclasses_cannot_expand_the_admitted_boundary(self):
        bundle_model = self.model("SyntheticBundleV1_1")
        request_model = self.model("ExtractionRequestV1_1")

        class UnissuedBundle(bundle_model):
            pass

        class UnissuedRequest(request_model):
            pass

        self.code("PRIVACY_BLOCKED", lambda: EvidenceBroker(UnissuedBundle.model_validate(azure_bundle_data())))
        bundle = bundle_model.model_validate(azure_bundle_data())
        broker = EvidenceBroker(bundle)
        request = UnissuedRequest.model_validate(azure_bundle_data()["request"])
        self.code("INVALID_SCHEMA", lambda: broker.retrieve(request))

    def test_mixed_typed_bundle_and_request_versions_are_rejected(self):
        azure = self.model("SyntheticBundleV1_1").model_validate(azure_bundle_data())
        legacy = contracts.SyntheticBundle.model_validate(bundle_data())
        for bundle, request in ((legacy, azure.request), (azure, legacy.request)):
            with self.subTest(bundle=type(bundle).__name__):
                mixed = bundle.model_copy(update={"request": request})
                self.code("INVALID_SCHEMA", lambda: EvidenceBroker(mixed))

    def test_azure_broker_still_blocks_real_data_and_scope_broadening(self):
        model = self.model("SyntheticBundleV1_1")
        data = azure_bundle_data()
        data["dataClassification"] = "real"
        with self.assertRaises(ValidationError):
            model.model_validate(data)
        bundle = model.model_validate(azure_bundle_data())
        self.code("PRIVACY_BLOCKED", lambda: EvidenceBroker(bundle.model_copy(update={"dataClassification": "real"})))
        broker = EvidenceBroker(bundle)
        changed = bundle.request.model_copy(deep=True)
        changed.limits.maxAttempts = 3
        self.code("UNAUTHORIZED_SCOPE", lambda: broker.retrieve(changed))
        changed = bundle.request.model_copy(deep=True)
        changed.evidenceRefs[0].pages.append(2)
        self.code("UNAUTHORIZED_SCOPE", lambda: broker.retrieve(changed))


if __name__ == "__main__":
    unittest.main()
