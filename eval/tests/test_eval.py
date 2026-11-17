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

    def test_wrong_and_fabricated_citations_do_not_receive_credit(self):
        case = self.cases[0]
        fact = dict(case["expected"]["facts"][0])
        fact["citations"] = [dict(fact["citations"][0], evidenceId="different-claim-evidence")]
        report = evaluate([case], processor=lambda bundle: {"outcome": "ExtractedUnverified", "facts": [fact], "policyPassages": [], "missingInformation": [], "discrepancies": []})
        self.assertEqual(report["metrics"]["citations"]["resolvedEmittedCitations"], 0)
        self.assertEqual(report["metrics"]["citations"]["correctExpectedFactCitations"], 0)


if __name__ == "__main__":
    unittest.main()
