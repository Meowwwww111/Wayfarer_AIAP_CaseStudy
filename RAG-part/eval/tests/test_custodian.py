"""Final-test custody, freeze drift and a one-attempt atomic ledger."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import unittest

from eval.tests.test_datasets import MemoryResolver, MockAuthority, synthetic_case, manifest_for
from eval.datasets import DatasetError

try:
    from eval.custodian import AtomicRunLedger, CustodianFrozenConfig, run_dataset
except ImportError:
    AtomicRunLedger = CustodianFrozenConfig = run_dataset = None


def frozen_config():
    return CustodianFrozenConfig.model_validate({name: {"version": "v1", "digest": "a" * 64} for name in ("extraction", "prompt", "configuration", "provider", "policy", "harness", "evaluator")})


class CustodianTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(run_dataset, "custodian runner is missing")
    def test_freeze_drift_and_missing_custody_stop_before_resolution(self):
        case = synthetic_case(split="test"); manifest = manifest_for([case]); resolver = MemoryResolver([case])
        with tempfile.TemporaryDirectory() as directory:
            ledger = AtomicRunLedger(Path(directory) / "run.json")
            with self.assertRaises(DatasetError) as caught:
                run_dataset(manifest, split="test", resolver=resolver, processor=lambda bundle: {}, authority=MockAuthority(), frozen=frozen_config(), observed_fingerprint="b" * 64, ledger=ledger)
            self.assertEqual(caught.exception.code, "FREEZE_MISMATCH")
            self.assertEqual(resolver.calls, 0)
            self.assertFalse(ledger.path.exists())
            with self.assertRaises(DatasetError):
                run_dataset(manifest, split="test", resolver=resolver, processor=lambda bundle: {}, frozen=frozen_config(), observed_fingerprint=frozen_config().fingerprint(), ledger=ledger)
            self.assertEqual(resolver.calls, 0)
    def test_failures_are_reported_and_final_attempt_cannot_be_repeated(self):
        case = synthetic_case(split="test"); manifest = manifest_for([case]); resolver = MemoryResolver([case]); frozen = frozen_config()
        with tempfile.TemporaryDirectory() as directory:
            ledger = AtomicRunLedger(Path(directory) / "run.json")
            report = run_dataset(manifest, split="test", resolver=resolver, processor=lambda bundle: (_ for _ in ()).throw(RuntimeError("SYNTHETIC-PROHIBITED")), authority=MockAuthority(), frozen=frozen, observed_fingerprint=frozen.fingerprint(), ledger=ledger)
            self.assertEqual(report["metrics"]["failedCases"], 1)
            self.assertEqual(report["dataset"]["split"], "test")
            self.assertEqual(report["dataset"]["heldOutCaseCount"], 1)
            self.assertEqual(report["dataset"]["exposureState"], "synthetic_demo")
            record = json.loads(ledger.path.read_text())
            self.assertEqual(record["status"], "complete")
            self.assertEqual(record["failedCases"], 1)
            self.assertEqual(len(record["reportDigest"]), 64)
            self.assertNotIn("SYNTHETIC-PROHIBITED", ledger.path.read_text())
            with self.assertRaises(DatasetError) as caught:
                run_dataset(manifest, split="test", resolver=resolver, processor=lambda bundle: {}, authority=MockAuthority(), frozen=frozen, observed_fingerprint=frozen.fingerprint(), ledger=AtomicRunLedger(ledger.path))
            self.assertEqual(caught.exception.code, "RUN_ALREADY_CLAIMED")
            self.assertEqual(resolver.calls, 1)
    def test_mutated_freeze_fails_without_serialization_warning_or_reads(self):
        import warnings
        case = synthetic_case(split="test"); resolver = MemoryResolver([case]); frozen = frozen_config()
        object.__setattr__(frozen.extraction, "version", 7)
        with tempfile.TemporaryDirectory() as directory, warnings.catch_warnings(record=True) as observed:
            warnings.simplefilter("always")
            with self.assertRaises(DatasetError):
                run_dataset(manifest_for([case]), split="test", resolver=resolver, processor=lambda bundle: {}, authority=MockAuthority(), frozen=frozen, observed_fingerprint="a" * 64, ledger=AtomicRunLedger(Path(directory) / "run.json"))
        self.assertEqual(observed, [])
        self.assertEqual(resolver.calls, 0)

    def test_revocation_during_processor_blocks_final_report_and_consumes_attempt(self):
        case = synthetic_case(split="test"); frozen = frozen_config()
        class RevocableAuthority(MockAuthority):
            revoked = False
            def authorize(self, manifest, split):
                if self.revoked:
                    raise RuntimeError("SYNTHETIC-PROHIBITED")
                return super().authorize(manifest, split)
        authority = RevocableAuthority()
        def processor(bundle):
            authority.revoked = True
            return {"outcome": "Failed"}
        with tempfile.TemporaryDirectory() as directory:
            ledger = AtomicRunLedger(Path(directory) / "run.json")
            with self.assertRaises(DatasetError) as caught:
                run_dataset(manifest_for([case]), split="test", resolver=MemoryResolver([case]), processor=processor, authority=authority, frozen=frozen, observed_fingerprint=frozen.fingerprint(), ledger=ledger)
            self.assertEqual(caught.exception.code, "DATASET_PERMISSION_DENIED")
            self.assertEqual(json.loads(ledger.path.read_text())["status"], "failed")

    def test_atomic_reservation_allows_only_one_concurrent_claim(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run.json"
            def claim(_):
                try:
                    AtomicRunLedger(path).claim("a" * 64, "b" * 64)
                    return "claimed"
                except DatasetError as error:
                    return error.code
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(claim, range(4)))
            self.assertEqual(results.count("claimed"), 1)
            self.assertEqual(results.count("RUN_ALREADY_CLAIMED"), 3)
    def test_resolver_failure_consumes_the_attempt_and_stores_only_safe_metadata(self):
        case = synthetic_case(split="test"); manifest = manifest_for([case]); frozen = frozen_config()
        class BadResolver:
            def resolve(self, descriptor):
                raise RuntimeError("SYNTHETIC-PROHIBITED")
        with tempfile.TemporaryDirectory() as directory:
            ledger = AtomicRunLedger(Path(directory) / "run.json")
            with self.assertRaises(DatasetError):
                run_dataset(manifest, split="test", resolver=BadResolver(), processor=lambda bundle: {}, authority=MockAuthority(), frozen=frozen, observed_fingerprint=frozen.fingerprint(), ledger=ledger)
            record = json.loads(ledger.path.read_text())
            self.assertEqual(record["status"], "failed")
            self.assertNotIn("SYNTHETIC-PROHIBITED", ledger.path.read_text())
            with self.assertRaises(DatasetError):
                AtomicRunLedger(ledger.path).claim("a" * 64, "b" * 64)


if __name__ == "__main__":
    unittest.main()
