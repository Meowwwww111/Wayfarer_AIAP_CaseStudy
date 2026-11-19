"""Independent amount-scoring tests; all labels and archives are synthetic."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

try:
    from eval.workflow import load_expected_amounts, score_amounts
except ImportError:
    load_expected_amounts = score_amounts = None


def prediction(claim_id, amount, status="ReviewReady"):
    return {"claim_id": claim_id, "calculated_amount": amount, "status": status}


def zip_bytes(entries):
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, value in entries:
            archive.writestr(name, value)
    return result.getvalue()


class WorkflowAmountTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(score_amounts, "independent amount scorer is missing")

    def test_failures_abstentions_and_missing_claims_keep_the_full_denominator(self):
        report = score_amounts([
            prediction("A", "12.30"),
            prediction("B", None, "NeedsInformation"),
            prediction("C", None, "Failed"),
        ], {"A": "12.30", "B": "5.00", "C": "6.00", "D": "7.00"})
        metrics = report["metrics"]
        self.assertEqual(metrics["correctCount"], 1)
        self.assertEqual(metrics["totalExpected"], 4)
        self.assertEqual(metrics["accuracy"], 0.25)
        self.assertEqual(metrics["missing"], 1)
        self.assertEqual(metrics["failed"], 2)
        self.assertFalse(metrics["observedTargetMet"])

    def test_exact_cents_distinguish_underpayment_overpayment_and_invalid_precision(self):
        report = score_amounts([
            prediction("A", "0.1"), prediction("B", "2.99"),
            prediction("C", "3.01"), prediction("D", "1.001"),
            prediction("E", 0.1), prediction("F", "0.00", "Superseded"),
        ], {"A": "0.10", "B": "3.00", "C": "3.00", "D": "1.00", "E": "0.10", "F": "0.00"})
        metrics = report["metrics"]
        self.assertEqual(metrics["correctCount"], 2)
        self.assertEqual(metrics["underpayments"], 1)
        self.assertEqual(metrics["overpayments"], 1)
        self.assertEqual(metrics["failed"], 2)
        self.assertEqual(metrics["invalidPredictions"], 2)

    def test_duplicate_claim_cannot_win_by_selecting_the_favorable_prediction(self):
        metrics = score_amounts([
            prediction("A", "10.00"), prediction("A", "11.00"),
            prediction("B", "0.00", "Superseded"),
            prediction("EXTRA", "4.00"), prediction("EXTRA", "4.00"),
        ], {"A": "10.00", "B": "0.00"})["metrics"]
        self.assertEqual(metrics["correctCount"], 1)
        self.assertEqual(metrics["duplicateClaims"], 1)
        self.assertEqual(metrics["duplicatePredictions"], 2)
        self.assertEqual(metrics["extraClaims"], 1)
        self.assertEqual(metrics["extraPredictions"], 2)
        self.assertEqual(metrics["totalExpected"], 2)

    def test_malformed_entries_and_unknown_output_never_echo_arbitrary_details(self):
        marker = "PRIVATE-RAW-PROVIDER-EXCEPTION"
        report = score_amounts([
            None, [marker], {"claim_id": []},
            {"claim_id": "A", "calculated_amount": marker, "status": marker, "error": marker},
            prediction("B", "1.00", "NeedsInformation"),
        ], {"A": "1.00", "B": "1.00", "C": "1.00"})
        self.assertEqual(report["metrics"]["totalExpected"], 3)
        self.assertEqual(report["metrics"]["correctCount"], 0)
        self.assertEqual(report["metrics"]["missing"], 1)
        self.assertEqual(report["metrics"]["failed"], 2)
        self.assertEqual(report["metrics"]["invalidPredictions"], 5)
        self.assertNotIn(marker, json.dumps(report))

    def test_thirty_claim_observed_gate_requires_all_thirty_correct(self):
        expected = {f"C{i:02}": "10.00" for i in range(30)}
        predictions = [prediction(claim_id, "10.00") for claim_id in expected]
        perfect = score_amounts(predictions, expected)
        self.assertTrue(perfect["metrics"]["observedTargetMet"])
        predictions[-1]["calculated_amount"] = "9.99"
        imperfect = score_amounts(predictions, expected)
        self.assertEqual(imperfect["metrics"]["correctCount"], 29)
        self.assertEqual(imperfect["metrics"]["totalExpected"], 30)
        self.assertFalse(imperfect["metrics"]["observedTargetMet"])
        self.assertEqual(perfect["dataset"]["split"], "development")
        self.assertEqual(perfect["dataset"]["classification"], "fictional")
        self.assertFalse(perfect["dataset"]["independentHoldout"])
        self.assertFalse(perfect["dataset"]["productionQualified"])
        self.assertIn("99%", " ".join(perfect["limitations"]))
        self.assertIn("related", " ".join(perfect["limitations"]))
        self.assertEqual(perfect["scorer"]["externalProviderCalls"], 0)
        self.assertFalse(perfect["scorer"]["modelJudgeRequired"])

    def test_target_comparison_uses_the_full_fraction(self):
        predictions = [prediction("A", "1.00"), prediction("B", "1.00")]
        expected = {"A": "1.00", "B": "1.00", "C": "1.00"}
        self.assertTrue(score_amounts(predictions, expected, target=".66666666")["metrics"]["observedTargetMet"])
        self.assertFalse(score_amounts(predictions, expected, target=".66666667")["metrics"]["observedTargetMet"])

    def test_invalid_expected_amounts_and_targets_are_rejected(self):
        for amount in ("NaN", "Infinity", "-0.01", "1.001", "1e2", "1000000000.01", 1.0):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                score_amounts([], {"A": amount})
        for target in ("NaN", "-0.1", "1.01", "PRIVATE-RAW", 0.99):
            with self.subTest(target=target), self.assertRaises(ValueError):
                score_amounts([], {"A": "1.00"}, target=target)
        with self.assertRaises(ValueError):
            score_amounts([], {})

    def test_fingerprints_identify_predictions_and_expected_amounts(self):
        expected = {"A": "1.00"}
        before = score_amounts([prediction("A", "1.00")], expected)
        changed_prediction = score_amounts([prediction("A", "1.01")], expected)
        changed_label = score_amounts([prediction("A", "1.00")], {"A": "2.00"})
        self.assertNotEqual(before["fingerprints"]["predictionsSha256"], changed_prediction["fingerprints"]["predictionsSha256"])
        self.assertNotEqual(before["fingerprints"]["expectedAmountsSha256"], changed_label["fingerprints"]["expectedAmountsSha256"])


class WorkflowLabelLoadingTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(load_expected_amounts, "checked CSV loader is missing")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.csv = b"claim_id,correct_sgd,notes\nA,12.3,fictional\nB,0.00,replaced\n"

    def test_loads_raw_csv_and_normalizes_exact_cents(self):
        source = self.directory / "checked_claims.csv"
        source.write_bytes(self.csv)
        self.assertEqual(load_expected_amounts(source), {"A": "12.30", "B": "0.00"})

    def test_loads_unpacked_pack_without_reading_nonlabel_files(self):
        labels = self.directory / "pack" / "evaluation" / "checked_claims.csv"
        labels.parent.mkdir(parents=True)
        labels.write_bytes(self.csv)
        (labels.parent / "manifest.pdf").write_bytes(b"not a PDF; the scorer must not parse documents")
        self.assertEqual(load_expected_amounts(self.directory / "pack"), {"A": "12.30", "B": "0.00"})

    def test_loads_pack_zip_and_nested_outer_role_zip(self):
        pack = zip_bytes([("data-pack/evaluation/checked_claims.csv", self.csv), ("data-pack/evidence.pdf", b"invalid PDF")])
        for name, data in (("pack.zip", pack), ("role.zip", zip_bytes([("role/data-pack.zip", pack)]))):
            with self.subTest(name=name):
                source = self.directory / name
                source.write_bytes(data)
                self.assertEqual(load_expected_amounts(source), {"A": "12.30", "B": "0.00"})

    def test_rejects_duplicate_claim_ids_instead_of_replacing_an_answer(self):
        source = self.directory / "checked_claims.csv"
        source.write_text("claim_id,correct_sgd\nA,1.00\nA,2.00\n")
        with self.assertRaises(ValueError) as caught:
            load_expected_amounts(source)
        self.assertEqual(str(caught.exception), "DUPLICATE_EXPECTED_CLAIM")

    def test_rejects_malformed_headers_rows_and_noncent_amounts(self):
        source = self.directory / "checked_claims.csv"
        for data in ("claim_id,amount\nA,1.00\n", "claim_id,correct_sgd,correct_sgd\nA,1,2\n", "claim_id,correct_sgd\nA,1.001\n", "claim_id,correct_sgd\nA,NaN\n", "claim_id,correct_sgd\n,1.00\n", "claim_id,correct_sgd\nA,1.00,extra\n", "claim_id,correct_sgd\n"):
            with self.subTest(data=data):
                source.write_text(data)
                with self.assertRaises(ValueError):
                    load_expected_amounts(source)

    def test_rejects_ambiguous_archives_and_directory_labels(self):
        source = self.directory / "pack.zip"
        source.write_bytes(zip_bytes([("one/checked_claims.csv", self.csv), ("two/checked_claims.csv", self.csv)]))
        with self.assertRaises(ValueError):
            load_expected_amounts(source)
        for name in ("one", "two"):
            child = self.directory / name
            child.mkdir()
            (child / "checked_claims.csv").write_bytes(self.csv)
        with self.assertRaises(ValueError):
            load_expected_amounts(self.directory)

    def test_rejects_oversized_labels_and_unsafe_zip_member_paths(self):
        source = self.directory / "checked_claims.csv"
        source.write_bytes(self.csv + b" " * (2 * 1024 * 1024))
        with self.assertRaises(ValueError):
            load_expected_amounts(source)
        source = self.directory / "pack.zip"
        source.write_bytes(zip_bytes([("../checked_claims.csv", self.csv)]))
        with self.assertRaises(ValueError):
            load_expected_amounts(source)


class WorkflowScorerCliTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(score_amounts, "independent amount scorer CLI is missing")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.predictions = self.directory / "run" / "predictions.json"
        self.predictions.parent.mkdir()
        self.labels = self.directory / "checked_claims.csv"
        self.labels.write_bytes(b"claim_id,correct_sgd\nA,1.00\nB,0.00\n")
        self.output = self.directory / "evaluation" / "amounts.json"

    def run_cli(self, *extra):
        return subprocess.run([sys.executable, "-m", "eval.workflow", "--predictions", str(self.predictions), "--data-pack", str(self.labels), "--output", str(self.output), *extra], capture_output=True, text=True)

    def test_accepts_run_artifact_and_hashes_frozen_inputs_without_rewriting_them(self):
        self.predictions.write_text(json.dumps({"claims": [prediction("A", "1.00"), prediction("B", "0.00", "Superseded")], "extractor": "synthetic"}, indent=2))
        frozen = self.predictions.read_bytes()
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(self.output.read_text())
        self.assertEqual(report["metrics"]["correctCount"], 2)
        self.assertEqual(report["fingerprints"]["predictionsSha256"], hashlib.sha256(frozen).hexdigest())
        self.assertEqual(report["fingerprints"]["expectedSourceSha256"], hashlib.sha256(self.labels.read_bytes()).hexdigest())
        self.assertEqual(self.predictions.read_bytes(), frozen)
        self.assertNotIn("correct_sgd", self.predictions.read_text())

    def test_missed_target_writes_failure_inclusive_report_and_returns_nonzero(self):
        self.predictions.write_text(json.dumps([prediction("A", None, "NeedsInformation")]))
        result = self.run_cli()
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(self.output.read_text())
        self.assertEqual(report["metrics"]["totalExpected"], 2)
        self.assertEqual(report["metrics"]["failed"], 1)
        self.assertEqual(report["metrics"]["missing"], 1)

    def test_bad_json_and_duplicate_json_keys_fail_without_echoing_input_or_traceback(self):
        for raw in ('{"claims": PRIVATE-EXCEPTION}', '{"claims": [], "claims": []}'):
            with self.subTest(raw=raw):
                self.predictions.write_text(raw)
                result = self.run_cli()
                self.assertEqual(result.returncode, 2)
                self.assertNotIn("PRIVATE", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(self.output.exists())

    def test_report_cannot_overwrite_predictions_or_labels(self):
        self.predictions.write_text("[]")
        for output in (self.predictions, self.labels):
            with self.subTest(output=output):
                self.output = output
                before = output.read_bytes()
                result = self.run_cli()
                self.assertEqual(result.returncode, 2)
                self.assertEqual(output.read_bytes(), before)

    def test_corrupt_zip_compression_returns_a_safe_error_without_a_traceback(self):
        self.predictions.write_text("[]")
        raw = bytearray(zip_bytes([("checked_claims.csv", self.labels.read_bytes())]))
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            member = archive.infolist()[0]
            data_start = member.header_offset + 30 + len(member.filename.encode()) + len(member.extra)
        raw[data_start] = 7  # Reserved DEFLATE block type; zlib raises a codec error.
        self.labels = self.directory / "PRIVATE-PATH-pack.zip"
        self.labels.write_bytes(raw)
        result = self.run_cli()
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn("PRIVATE", result.stderr)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
