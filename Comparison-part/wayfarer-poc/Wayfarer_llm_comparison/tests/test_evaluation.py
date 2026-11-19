"""Evaluation keeps failures in the denominator and human judgements unknown."""

import unittest

from evaluate_development import evaluate


class EvaluationChecks(unittest.TestCase):
    def report(self):
        return {"dataset": "development", "batch_id": "synthetic", "selected_claims": ["C-0901", "C-0905"],
                "approaches": ["agent"], "repeats": 1, "results": [
                    {"claim_id": "C-0901", "approach": "agent", "repeat": 1, "calculated_sgd": "350.00",
                     "run_status": "completed", "status": "ready_for_review", "provenance_screen_pass": True,
                     "elapsed_seconds": 1, "model_calls": 9, "model_cost_usd": None},
                    {"claim_id": "C-0905", "approach": "agent", "repeat": 1, "calculated_sgd": None,
                     "run_status": "budget_exhausted", "status": "processing_incomplete", "provenance_screen_pass": False,
                     "elapsed_seconds": 2, "model_calls": 12, "model_cost_usd": None}]}

    def labels(self):
        return [{"claim_id": "C-0901", "correct_sgd": "350.00"}, {"claim_id": "C-0905", "correct_sgd": "0.00"}]

    def test_failed_run_stays_in_amount_score_and_human_score_is_unknown(self):
        result = evaluate(self.report(), self.labels())
        summary = result["summaries"][0]
        self.assertEqual((summary["amount_matches"], summary["claims"]), (1, 2))
        self.assertEqual(summary["processing_failures"], 1)
        self.assertIsNone(summary["complete_review_passes"])
        self.assertIsNone(summary["total_model_cost_usd"])
        self.assertLessEqual(summary["p95_seconds"], 2)

    def test_unknown_is_not_scored_as_zero_payable(self):
        result = evaluate(self.report(), self.labels())
        self.assertFalse(result["results"][1]["amount_matches"])

    def test_missing_or_duplicate_predictions_are_rejected(self):
        for change in ["missing", "duplicate"]:
            report = self.report()
            if change == "missing":
                report["results"].pop()
            else:
                report["results"].append(report["results"][0].copy())
            with self.subTest(change=change), self.assertRaises(ValueError):
                evaluate(report, self.labels())


if __name__ == "__main__":
    unittest.main()
