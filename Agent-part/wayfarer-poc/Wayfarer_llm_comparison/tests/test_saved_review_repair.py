"""Repair never changes a payable amount or reuses changed source evidence."""

from pathlib import Path
import tempfile
import unittest

from repair_saved_reviews import repair
from test_evidence import example_folder
from test_model_runtime import reference_files
from wayfarer_core.calculation import calculate_claim
from wayfarer_core.evidence import read_claim_folder
from wayfarer_core.references import ReferenceStore


class SavedReviewRepairChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        reference_files(self.root)
        claims = self.root / "claims"
        claims.mkdir()
        old = example_folder(claims, "C-0905", sent="Friday, 21 August 2026 10:00 AM")
        new = example_folder(claims, "C-0907", sent="Tuesday, 25 August 2026 10:00 AM", corrected=True)
        refs = ReferenceStore(self.root)
        old_evidence, new_evidence = [read_claim_folder(folder, refs) for folder in [old, new]]
        legacy = calculate_claim(old_evidence.facts(), refs)
        legacy.update(status="replaced", calculated_sgd="0.00", replaced_by="C-0907",
                      approach="agent", repeat=1, model_calls=10, elapsed_seconds=20.0,
                      evidence=old_evidence.public_summary())
        current = calculate_claim(new_evidence.facts(), refs)
        current.update(approach="agent", repeat=1, model_calls=9, elapsed_seconds=17.0,
                       evidence=new_evidence.public_summary())
        self.report = {"dataset": "development", "batch_id": "synthetic-original",
                       "reference_versions": refs.versions, "selected_claims": ["C-0905", "C-0907"],
                       "results": [legacy, current]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_repair_preserves_original_experiment_and_input_report(self):
        fixed = repair(self.report, self.root, "synthetic-source-hash")
        self.assertEqual(self.report["results"][0]["difference_sgd"], "100.00")
        self.assertIsNone(fixed["results"][0]["difference_sgd"])
        self.assertEqual(fixed["results"][0]["pre_replacement_difference_sgd"], "100.00")
        for before, after in zip(self.report["results"], fixed["results"]):
            for field in ["calculated_sgd", "model_calls", "elapsed_seconds"]:
                self.assertEqual(before[field], after[field])
        self.assertEqual(fixed["results"][1], self.report["results"][1])
        self.assertFalse(fixed["presentation_fix"]["model_reexecuted"])

    def test_changed_document_stops_repair(self):
        path = self.root / "claims/C-0905/rooming.pdf"
        path.write_bytes(path.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "source_document_changed"):
            repair(self.report, self.root, "synthetic")

    def test_repair_refuses_to_change_a_payment_decision(self):
        self.report["results"][0]["calculated_sgd"] = "60.00"
        with self.assertRaisesRegex(ValueError, "repair_would_change_payment_decision"):
            repair(self.report, self.root, "synthetic")


if __name__ == "__main__":
    unittest.main()
