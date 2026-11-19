"""Metadata-only dataset admission, resolver integrity and group isolation."""
from copy import deepcopy
import unittest

from eval.run import load_cases

try:
    from eval.datasets import DatasetManifest, DatasetError, DatasetAuthorization, case_digest, source_digest, dataset_fingerprint, load_dataset
except ImportError:
    DatasetManifest = DatasetError = DatasetAuthorization = case_digest = source_digest = dataset_fingerprint = load_dataset = None


def synthetic_case(case_id="opaque-case-71", family="family-71", split="development"):
    case = deepcopy(load_cases()[0])
    case.update(caseId=case_id, family=family, split=split)
    return case


def manifest_for(cases, classification="synthetic", missing=()):
    return {"schemaVersion": "evaluation-dataset-v1", "datasetId": "dataset-demo", "version": "v1", "dataClassification": classification, "caseCount": len(cases), "cases": [{"caseId": c["caseId"], "familyId": c["family"], "split": c["split"], "revision": c["revision"], "caseRef": "ref-" + c["caseId"], "caseDigest": case_digest(c), "sourceDigest": source_digest(c), "labelAuthority": "developer_synthetic" if classification == "synthetic" else "finance_confirmed", "labelRef": None if c["caseId"] in missing else "label-" + c["caseId"], "labelVersion": None if c["caseId"] in missing else "v1", "labelStatus": "missing" if c["caseId"] in missing else "labelled"} for c in cases]}


class MemoryResolver:
    def __init__(self, cases):
        self.cases = {"ref-" + c["caseId"]: c for c in cases}
        self.calls = 0
    def resolve(self, descriptor):
        self.calls += 1
        return self.cases[descriptor.caseRef]


class MockAuthority:
    def __init__(self, *, unseen=False):
        self.calls = 0
        self.unseen = unseen
    def authorize(self, manifest, split):
        self.calls += 1
        return DatasetAuthorization(datasetFingerprint=dataset_fingerprint(manifest), split=split, permissionRef="permission-demo", custody="trusted_custodian", exposureState="custodian_asserted_unseen" if self.unseen else "synthetic_demo")


class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(load_dataset, "general dataset loader is missing")
    def test_arbitrary_opaque_ids_and_canonical_digest_resolve(self):
        case = synthetic_case()
        manifest = manifest_for([case])
        resolver = MemoryResolver([case])
        result = load_dataset(manifest, split="development", resolver=resolver)
        self.assertEqual(result.cases[0]["caseId"], "opaque-case-71")
        self.assertEqual(result.metadata.caseCount, 1)
        self.assertEqual(result.metadata.exposureState, "synthetic_demo")
        case["expected"]["facts"].clear()
        self.assertTrue(result.cases[0]["expected"]["facts"], "resolver mutation cannot alter the loaded snapshot")
    def test_real_metadata_cannot_authorize_reads_and_errors_are_safe(self):
        case = synthetic_case()
        manifest = manifest_for([case], "sanitized_client")
        resolver = MemoryResolver([case])
        with self.assertRaises(DatasetError) as caught:
            load_dataset(manifest, split="development", resolver=resolver)
        self.assertEqual(caught.exception.code, "DATASET_PERMISSION_DENIED")
        self.assertEqual(resolver.calls, 0)
        self.assertNotIn("opaque-case", str(caught.exception))
    def test_manifest_groups_counts_urls_and_extra_payload_rejected_before_reads(self):
        cases = [synthetic_case("case-a", "same-family", "development"), synthetic_case("case-b", "same-family", "test")]
        variants = [manifest_for(cases)]
        good = manifest_for(cases[:1])
        wrong_count = deepcopy(good); wrong_count["caseCount"] = 99; variants.append(wrong_count)
        url = deepcopy(good); url["cases"][0]["caseRef"] = "https://forbidden.invalid/raw"; variants.append(url)
        extra = deepcopy(good); extra["payload"] = "SYNTHETIC-PROHIBITED"; variants.append(extra)
        for manifest in variants:
            resolver = MemoryResolver(cases)
            with self.subTest(manifest=manifest.get("caseCount")):
                with self.assertRaises(DatasetError):
                    load_dataset(manifest, split="development", resolver=resolver)
                self.assertEqual(resolver.calls, 0)
    def test_changed_case_identity_or_digest_is_rejected(self):
        case = synthetic_case()
        manifest = manifest_for([case])
        changed = deepcopy(case); changed["bundle"]["request"]["claimVersion"] += 1
        with self.assertRaises(DatasetError) as caught:
            load_dataset(manifest, split="development", resolver=MemoryResolver([changed]))
        self.assertEqual(caught.exception.code, "CASE_INTEGRITY_MISMATCH")
    def test_missing_labels_are_visible_in_development_and_block_final_test(self):
        case = synthetic_case()
        case["expected"] = None
        manifest = manifest_for([case], missing=[case["caseId"]])
        result = load_dataset(manifest, split="development", resolver=MemoryResolver([case]))
        self.assertEqual(result.metadata.unlabelledCaseCount, 1)
        self.assertIsNone(result.cases[0]["expected"])
        test_case = synthetic_case(split="test"); test_case["expected"] = None
        resolver = MemoryResolver([test_case])
        with self.assertRaises(DatasetError) as caught:
            load_dataset(manifest_for([test_case], missing=[test_case["caseId"]]), split="test", resolver=resolver, authority=MockAuthority())
        self.assertEqual(caught.exception.code, "LABELS_REQUIRED")
        self.assertEqual(resolver.calls, 0)
    def test_empty_final_split_and_reused_case_digest_are_rejected_before_reads(self):
        development = synthetic_case()
        resolver = MemoryResolver([development])
        with self.assertRaises(DatasetError):
            load_dataset(manifest_for([development]), split="test", resolver=resolver, authority=MockAuthority())
        self.assertEqual(resolver.calls, 0)
        test = synthetic_case("case-test", "family-test", "test")
        manifest = manifest_for([development, test])
        manifest["cases"][1]["caseDigest"] = manifest["cases"][0]["caseDigest"]
        with self.assertRaises(DatasetError):
            load_dataset(manifest, split="development", resolver=resolver)
        self.assertEqual(resolver.calls, 0)

    def test_mutated_manifest_values_fail_without_serialization_warning(self):
        import warnings
        parsed = DatasetManifest.model_validate(manifest_for([synthetic_case()]))
        object.__setattr__(parsed.cases[0], "caseId", 7)
        with warnings.catch_warnings(record=True) as observed:
            warnings.simplefilter("always")
            with self.assertRaises(DatasetError):
                load_dataset(parsed, split="development", resolver=MemoryResolver([]))
        self.assertEqual(observed, [])

    def test_mutated_grant_values_fail_without_serialization_warning(self):
        import warnings
        case = synthetic_case()
        class MutatedAuthority:
            def authorize(self, manifest, split):
                grant = MockAuthority().authorize(manifest, split)
                object.__setattr__(grant, "permissionRef", 7)
                return grant
        with warnings.catch_warnings(record=True) as observed:
            warnings.simplefilter("always")
            with self.assertRaises(DatasetError):
                load_dataset(manifest_for([case]), split="development", resolver=MemoryResolver([case]), authority=MutatedAuthority())
        self.assertEqual(observed, [])

    def test_revoked_or_changed_authority_stops_case_retention_and_next_read(self):
        case = synthetic_case()
        class RevocableAuthority(MockAuthority):
            revoked = False
            def authorize(self, manifest, split):
                if self.revoked:
                    raise RuntimeError("SYNTHETIC-PROHIBITED")
                return super().authorize(manifest, split)
        authority = RevocableAuthority()
        class RevokingResolver(MemoryResolver):
            def resolve(self, descriptor):
                result = super().resolve(descriptor)
                authority.revoked = True
                return result
        resolver = RevokingResolver([case])
        with self.assertRaises(DatasetError) as caught:
            load_dataset(manifest_for([case]), split="development", resolver=resolver, authority=authority)
        self.assertEqual(caught.exception.code, "DATASET_PERMISSION_DENIED")
        class ChangingAuthority(MockAuthority):
            def authorize(self, manifest, split):
                grant = super().authorize(manifest, split)
                return grant.model_copy(update={"permissionRef": "permission-" + str(self.calls)})
        untouched = MemoryResolver([case])
        with self.assertRaises(DatasetError):
            load_dataset(manifest_for([case]), split="development", resolver=untouched, authority=ChangingAuthority())
        self.assertEqual(untouched.calls, 0)

    def test_relabelled_envelope_cannot_move_same_source_documents_across_splits(self):
        development = synthetic_case("dev-case", "dev-family", "development")
        test = deepcopy(development)
        test.update(caseId="test-case", family="test-family", split="test")
        self.assertNotEqual(case_digest(development), case_digest(test))
        self.assertEqual(source_digest(development), source_digest(test))
        resolver = MemoryResolver([development, test])
        with self.assertRaises(DatasetError):
            load_dataset(manifest_for([development, test]), split="development", resolver=resolver)
        self.assertEqual(resolver.calls, 0)

    def test_declared_source_digest_is_verified_after_authorized_resolution(self):
        case = synthetic_case()
        manifest = manifest_for([case])
        manifest["cases"][0]["sourceDigest"] = "f" * 64
        resolver = MemoryResolver([case])
        with self.assertRaises(DatasetError) as caught:
            load_dataset(manifest, split="development", resolver=resolver)
        self.assertEqual(caught.exception.code, "CASE_INTEGRITY_MISMATCH")
        self.assertEqual(resolver.calls, 1)

    def test_final_synthetic_metadata_never_claims_unseen_client_holdout(self):
        case = synthetic_case(split="test")
        loaded = load_dataset(manifest_for([case]), split="test", resolver=MemoryResolver([case]), authority=MockAuthority(unseen=True))
        self.assertEqual(loaded.metadata.heldOutCaseCount, 1)
        self.assertEqual(loaded.metadata.exposureState, "synthetic_demo")
        self.assertEqual(loaded.metadata.custody, "trusted_custodian")


if __name__ == "__main__":
    unittest.main()
