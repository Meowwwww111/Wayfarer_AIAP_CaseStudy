"""Evaluator denominator tests use independent labels and fake processing outcomes."""
from __future__ import annotations

import unittest
from copy import deepcopy

try:
    from eval.run import evaluate, load_cases
except ImportError:
    evaluate = load_cases = None


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(evaluate, "offline evaluator has not been implemented")
        self.cases = load_cases()

    def test_failed_cases_remain_in_field_citation_and_referral_denominators(self):
        report = evaluate(self.cases, processor=lambda bundle: {"outcome": "Failed", "error": {"code": "TRANSIENT_PROVIDER_FAILURE", "retryable": False}})
        metrics = report["metrics"]
        self.assertEqual(metrics["cases"], 6)
        self.assertEqual(metrics["failedCases"], 6)
        self.assertGreater(metrics["extraction"]["expectedFacts"], 0)
        self.assertEqual(metrics["extraction"]["correctFacts"], 0)
        self.assertEqual(metrics["extraction"]["missingFacts"], metrics["extraction"]["expectedFacts"])
        self.assertGreater(metrics["citations"]["expectedFactCitations"], 0)
        self.assertEqual(metrics["citations"]["correctExpectedFactCitations"], 0)
        self.assertEqual(metrics["referral"]["denominator"], 6)
        self.assertEqual(metrics["referral"]["correctCases"], 0)
        self.assertIsNone(report["cost"]["actualModelCostUsd"])

    def test_unknown_null_labels_and_conflicts_are_explicit(self):
        indexed = {case["caseId"]: case for case in self.cases}
        self.assertEqual({fact["value"] for fact in indexed["unknown"]["expected"]["facts"]}, {None})
        values = {(fact["field"], fact["value"]) for fact in indexed["conflicting"]["expected"]["facts"]}
        self.assertIn(("passengerCount", 12), values)
        self.assertIn(("passengerCount", 13), values)
        self.assertIn(("staffStatus", "staff"), values)
        self.assertIn(("staffStatus", "freelancer"), values)
        self.assertTrue(all(case["split"] == "development" for case in self.cases))

    def test_perfect_label_echo_is_scored_against_independent_truth(self):
        def echo(bundle):
            case = next(case for case in self.cases if case["bundle"]["request"]["claimId"] == bundle["request"]["claimId"])
            return {"outcome": "NeedsInformation" if case["expected"]["referral"] else "ExtractedUnverified", "facts": case["expected"]["facts"], "missingInformation": case["expected"]["missingInformation"], "discrepancies": case["expected"]["discrepancies"], "policyPassages": case["expected"]["policyPassages"], "usage": {"attempts": 1, "externalCalls": 0}}
        report = evaluate(self.cases, processor=echo)
        metrics = report["metrics"]
        self.assertEqual(metrics["extraction"]["correctFacts"], metrics["extraction"]["expectedFacts"])
        self.assertEqual(metrics["citations"]["correctExpectedFactCitations"], metrics["citations"]["expectedFactCitations"])
        self.assertEqual(metrics["referral"]["correctCases"], 6)
        self.assertEqual(metrics["extraction"]["extraFacts"], 0)

    def test_unrecognized_error_or_outcome_cannot_become_report_text(self):
        marker = "SYNTHETIC-PROHIBITED-LEAK"
        report = evaluate(self.cases[:1], processor=lambda bundle: {"outcome": marker, "error": {"code": marker}})
        import json
        self.assertNotIn(marker, json.dumps(report))
        self.assertEqual(report["cases"][0]["outcome"], "Failed")
        self.assertEqual(report["cases"][0]["errorCode"], "EVALUATOR_PROCESSOR_FAILURE")

    def test_cli_gate_requires_citations_and_policy_as_well_as_facts(self):
        import eval.run as runner
        gate = getattr(runner, "fixture_checks_passed", None)
        self.assertIsNotNone(gate, "CLI must fail when evidence checks fail")
        report = evaluate(self.cases, processor=lambda bundle: {"outcome": "Failed"})
        self.assertFalse(gate(report))
        metrics = report["metrics"]
        metrics["failedCases"] = 0
        metrics["exactFactCases"] = metrics["cases"]
        metrics["referral"]["correctCases"] = metrics["cases"]
        self.assertFalse(gate(report), "facts alone cannot qualify an evidence-linked result")

    def test_person2_smoke_revalidates_normal_and_rejects_forgery(self):
        try:
            from eval.smoke_person2 import run_smoke
        except ImportError:
            run_smoke = None
        self.assertIsNotNone(run_smoke, "consumer integration smoke check is missing")
        report = run_smoke()
        self.assertTrue(report["passed"])
        self.assertEqual(report["actualPerson2Integration"], "not run")
        self.assertEqual(report["mode"], "fixture")
        self.assertTrue(report["checks"]["staleCitationRejected"])
        self.assertTrue(report["checks"]["approvalFieldRejected"])

    def _azure_cases(self):
        cases = deepcopy(self.cases[:2])
        for case in cases:
            request = case["bundle"]["request"]
            request.update(schemaVersion="1.2", promptVersion="azure-extraction-prompt-v1", configurationVersion="azure-synthetic-unpriced-v1", spendPolicy="user_approved_unpriced")
            request["limits"]["maxCostUsd"] = None
        return cases

    def test_azure_mode_requires_explicit_processor_and_rejects_unknown_mode(self):
        with self.assertRaises(ValueError):
            evaluate(self._azure_cases(), mode="azure")
        with self.assertRaises(ValueError):
            evaluate([], processor=lambda bundle: {}, mode="unsupported")

    def test_azure_mode_records_actual_usage_without_zero_spend_claim(self):
        cases = self._azure_cases()
        def supplied_processor(bundle):
            return {"outcome": "Failed", "error": {"code": "PROVIDER_FAILURE"}, "usage": {"attempts": 1, "externalCalls": 1, "modelInputTokens": 602, "modelOutputTokens": 359}}
        report = evaluate(cases, processor=supplied_processor, mode="azure")
        self.assertEqual(report["configuration"]["mode"], "azure")
        self.assertEqual(report["configuration"]["modelEvaluation"], "live-synthetic")
        self.assertEqual(report["configuration"]["extractorVersion"], "azure-extractor-v1")
        self.assertEqual(report["cost"]["externalCalls"], 2)
        self.assertIsNone(report["cost"]["externalProviderSpendUsd"])
        self.assertIsNone(report["cost"]["actualModelCostUsd"])
        self.assertEqual(report["cost"]["modelTokenUsage"]["knownInputTokens"], 1204)
        self.assertEqual(report["cost"]["modelTokenUsage"]["knownOutputTokens"], 718)
        self.assertEqual(report["cost"]["modelTokenUsage"]["unknownUsageCases"], 0)
        self.assertEqual(report["cost"]["spendPolicy"], "user_approved_unpriced")
        self.assertEqual(report["metrics"]["failedCases"], 2)
        self.assertGreater(report["metrics"]["extraction"]["expectedFacts"], 0)
        self.assertIn("provider", report["metrics"]["latency"]["scope"])
        self.assertNotIn("no paid calls", report["cost"]["prices"])

    def test_azure_missing_or_invalid_usage_remains_explicitly_unknown(self):
        report = evaluate(self._azure_cases(), processor=lambda bundle: {"outcome": "Failed", "usage": {"externalCalls": 1, "modelInputTokens": True, "modelOutputTokens": -1}}, mode="azure")
        usage = report["cost"]["modelTokenUsage"]
        self.assertEqual(usage["unknownInputCases"], 2)
        self.assertEqual(usage["unknownOutputCases"], 2)
        self.assertEqual(usage["unknownUsageCases"], 2)
        self.assertEqual(usage["knownInputTokens"], 0)
        self.assertIsNone(report["cases"][0]["usage"]["modelInputTokens"])

    def test_general_metadata_and_injected_citations_preserve_test_classification(self):
        from eval.datasets import load_dataset
        from eval.tests.test_datasets import MemoryResolver, MockAuthority, synthetic_case, manifest_for
        case = synthetic_case("custom-case-90", "custom-family-90", "test")
        loaded = load_dataset(manifest_for([case]), split="test", resolver=MemoryResolver([case]), authority=MockAuthority())
        calls = []
        def citation_factory(bundle):
            calls.append(bundle["request"]["claimId"])
            return lambda citation: True
        report = evaluate(loaded.cases, processor=lambda bundle: {"outcome": "Failed"}, dataset_metadata=loaded.metadata, citation_resolver_factory=citation_factory)
        self.assertEqual(report["dataset"]["datasetId"], "dataset-demo")
        self.assertEqual(report["dataset"]["split"], "test")
        self.assertEqual(report["dataset"]["heldOutCaseCount"], 1)
        self.assertEqual(report["dataset"]["exposureState"], "synthetic_demo")
        self.assertEqual(len(calls), 1)

    def test_processor_cannot_mutate_truth_or_original_input(self):
        cases = deepcopy(self.cases[:1])
        before = deepcopy(cases)
        def mutating_processor(bundle):
            bundle.clear()
            return {"outcome": "Failed"}
        report = evaluate(cases, processor=mutating_processor)
        self.assertEqual(cases, before)
        self.assertEqual(report["metrics"]["failedCases"], 1)
        self.assertEqual(report["metrics"]["extraction"]["expectedFacts"], 11)

    def test_unlabelled_development_cases_are_visible_without_invented_truth(self):
        from eval.datasets import load_dataset
        from eval.tests.test_datasets import MemoryResolver, synthetic_case, manifest_for
        case = synthetic_case(); case["expected"] = None
        loaded = load_dataset(manifest_for([case], missing=[case["caseId"]]), split="development", resolver=MemoryResolver([case]))
        calls = []
        report = evaluate(loaded.cases, processor=lambda bundle: calls.append(bundle), dataset_metadata=loaded.metadata)
        self.assertEqual(report["metrics"]["unlabelledCases"], 1)
        self.assertEqual(report["metrics"]["extraction"]["expectedFacts"], 0)
        self.assertIsNone(report["cases"][0]["expectedReferral"])
        self.assertEqual(calls, [])

    def test_unsafe_case_metadata_fails_before_processing_without_echo(self):
        from eval.datasets import DatasetError
        cases = deepcopy(self.cases[:1]); cases[0]["family"] = "SYNTHETIC PROHIBITED RAW FAMILY"
        calls = []
        with self.assertRaises(DatasetError) as caught:
            evaluate(cases, processor=lambda bundle: calls.append(bundle))
        self.assertNotIn("PROHIBITED", str(caught.exception))
        self.assertEqual(calls, [])

    def test_malformed_observation_retains_failure_denominators(self):
        report = evaluate(self.cases[:1], processor=lambda bundle: {"outcome": [], "error": {"code": []}, "usage": "SYNTHETIC-PROHIBITED"})
        self.assertEqual(report["metrics"]["failedCases"], 1)
        self.assertEqual(report["metrics"]["extraction"]["missingFacts"], 11)
        import json
        self.assertNotIn("SYNTHETIC-PROHIBITED", json.dumps(report))

    def test_fixture_external_or_unknown_usage_cannot_claim_zero_spend(self):
        for usage, status in (({"externalCalls": 1}, "mode_mismatch"), ({}, "unknown")):
            with self.subTest(status=status):
                report = evaluate(self.cases[:1], processor=lambda bundle: {"outcome": "Failed", "usage": usage}, mode="fixture")
                self.assertIsNone(report["cost"]["externalProviderSpendUsd"])
                self.assertIsNone(report["cost"]["actualModelCostUsd"])
                self.assertEqual(report["cost"]["accountingStatus"], status)
                self.assertNotIn("no paid calls", report["cost"]["prices"])
                self.assertNotEqual(report["configuration"]["actualProvider"], "disabled")
        verified = evaluate(self.cases[:1])
        self.assertEqual(verified["cost"]["externalCalls"], 0)
        self.assertEqual(verified["cost"]["externalProviderSpendUsd"], "0")

    def test_wrong_and_fabricated_citations_do_not_receive_credit(self):
        case = self.cases[0]
        fact = dict(case["expected"]["facts"][0])
        fact["citations"] = [dict(fact["citations"][0], evidenceId="different-claim-evidence")]
        report = evaluate([case], processor=lambda bundle: {"outcome": "ExtractedUnverified", "facts": [fact], "policyPassages": [], "missingInformation": [], "discrepancies": []})
        self.assertEqual(report["metrics"]["citations"]["resolvedEmittedCitations"], 0)
        self.assertEqual(report["metrics"]["citations"]["correctExpectedFactCitations"], 0)


if __name__ == "__main__":
    unittest.main()
