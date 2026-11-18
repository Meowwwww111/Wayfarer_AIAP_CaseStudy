"""Metadata-only dataset contracts and trusted, injected case resolution.

Manifests contain opaque references, never documents or labels. An injected
Python authority is a host trust boundary; manifest labels cannot grant access.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Annotated, Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from poc.wayfarer_ai.contracts import Identifier, Digest, Fact, Citation, Issue

DATASET_ERRORS = {
    "INVALID_DATASET": "Dataset metadata does not satisfy the evaluation contract.",
    "DATASET_PERMISSION_DENIED": "The trusted dataset authority did not permit this run.",
    "CASE_RESOLUTION_FAILED": "A permitted case could not be resolved safely.",
    "CASE_INTEGRITY_MISMATCH": "The resolved case does not match its registered metadata and digest.",
    "LABELS_REQUIRED": "The final test requires complete authorized labels.",
    "CUSTODY_REQUIRED": "A trusted custodian assertion is required for the final test.",
    "FREEZE_REQUIRED": "A complete frozen configuration is required for the final test.",
    "FREEZE_MISMATCH": "The observed configuration differs from the frozen configuration.",
    "RUN_ALREADY_CLAIMED": "This final test ledger was already reserved; reconciliation is required.",
    "LEDGER_FAILED": "The final test ledger could not be recorded safely.",
    "EVALUATION_FAILED": "The evaluation stopped safely; its reserved attempt cannot be repeated.",
}


class DatasetError(Exception):
    def __init__(self, code):
        self.code = code if code in DATASET_ERRORS else "INVALID_DATASET"
        super().__init__(DATASET_ERRORS[self.code])


class MetadataModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, validate_default=True, frozen=True)


Count = Annotated[int, Field(ge=0, le=100000)]


class CaseDescriptor(MetadataModel):
    caseId: Identifier
    familyId: Identifier
    split: Literal["development", "test"]
    revision: Annotated[int, Field(ge=1)]
    caseRef: Identifier
    caseDigest: Digest
    sourceDigest: Digest
    labelAuthority: Literal["developer_synthetic", "finance_confirmed"]
    labelRef: Identifier | None = None
    labelVersion: Identifier | None = None
    labelStatus: Literal["labelled", "missing"]

    @model_validator(mode="after")
    def label_identity(self) -> Self:
        if self.labelStatus == "labelled" and (self.labelRef is None or self.labelVersion is None):
            raise ValueError("label reference required")
        if self.labelStatus == "missing" and (self.labelRef is not None or self.labelVersion is not None):
            raise ValueError("missing labels cannot have a label reference")
        return self


class DatasetManifest(MetadataModel):
    schemaVersion: Literal["evaluation-dataset-v1"] = "evaluation-dataset-v1"
    datasetId: Identifier
    version: Identifier
    dataClassification: Literal["synthetic", "sanitized_client"]
    caseCount: Count | None = None
    cases: Annotated[list[CaseDescriptor], Field(max_length=10000)]

    @model_validator(mode="after")
    def inventory_invariants(self) -> Self:
        if self.caseCount is not None and self.caseCount != len(self.cases):
            raise ValueError("inventory count mismatch")
        if len({c.caseId for c in self.cases}) != len(self.cases) or len({c.caseRef for c in self.cases}) != len(self.cases):
            raise ValueError("duplicate case identity")
        family_splits = {}
        digest_splits = {}
        source_splits = {}
        for case in self.cases:
            if case.sourceDigest in source_splits and source_splits[case.sourceDigest] != case.split:
                raise ValueError("source content crosses splits")
            source_splits[case.sourceDigest] = case.split
            if case.caseDigest in digest_splits and digest_splits[case.caseDigest] != case.split:
                raise ValueError("case digest crosses splits")
            digest_splits[case.caseDigest] = case.split
            if case.familyId in family_splits and family_splits[case.familyId] != case.split:
                raise ValueError("family crosses splits")
            family_splits[case.familyId] = case.split
            if self.dataClassification == "sanitized_client" and case.labelAuthority != "finance_confirmed":
                raise ValueError("client labels require Finance authority")
            if self.dataClassification == "synthetic" and case.labelAuthority != "developer_synthetic":
                raise ValueError("synthetic labels must remain synthetic")
        return self


class DatasetAuthorization(MetadataModel):
    datasetFingerprint: Digest
    split: Literal["development", "test"]
    permissionRef: Identifier
    custody: Literal["trusted_custodian", "not_required"]
    exposureState: Literal["synthetic_demo", "custodian_asserted_unseen", "development_exposed"]


class DatasetMetadata(MetadataModel):
    schemaVersion: Literal["evaluation-metadata-v1"] = "evaluation-metadata-v1"
    datasetId: Identifier
    version: Identifier
    classification: Literal["synthetic", "sanitized_client"]
    split: Literal["development", "test"]
    fingerprint: Digest
    caseCount: Count
    inventoryCaseCount: Count
    labelledCaseCount: Count
    unlabelledCaseCount: Count
    heldOutCaseCount: Count
    labelAuthority: Literal["developer_synthetic", "finance_confirmed"]
    custody: Literal["trusted_custodian", "not_required"]
    exposureState: Literal["synthetic_demo", "custodian_asserted_unseen", "development_exposed"]
    permissionRef: Identifier | None = None

    @model_validator(mode="after")
    def counts_and_exposure(self) -> Self:
        if self.caseCount != self.labelledCaseCount + self.unlabelledCaseCount or self.caseCount > self.inventoryCaseCount:
            raise ValueError("metadata count mismatch")
        if self.heldOutCaseCount != (self.caseCount if self.split == "test" else 0):
            raise ValueError("test count mismatch")
        if self.classification == "synthetic" and (self.exposureState != "synthetic_demo" or self.labelAuthority != "developer_synthetic"):
            raise ValueError("synthetic exposure must remain a demonstration")
        if self.classification == "sanitized_client" and self.labelAuthority != "finance_confirmed":
            raise ValueError("Finance label authority required")
        if self.split == "test" and (self.custody != "trusted_custodian" or self.unlabelledCaseCount):
            raise ValueError("final test custody and labels required")
        if self.classification == "sanitized_client" and self.split == "test" and self.exposureState != "custodian_asserted_unseen":
            raise ValueError("final client test requires custodian unseen assertion")
        return self


class CaseResolver(Protocol):
    def resolve(self, descriptor: CaseDescriptor) -> dict: ...


class DatasetAuthority(Protocol):
    def authorize(self, manifest: DatasetManifest, split: str) -> DatasetAuthorization: ...


@dataclass(frozen=True)
class LoadedDataset:
    cases: list[dict]
    metadata: DatasetMetadata


def canonical_copy(value):
    try:
        return json.loads(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError, RecursionError, UnicodeError):
        raise DatasetError("INVALID_DATASET") from None


def case_digest(case):
    try:
        data = json.dumps(case, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
        return hashlib.sha256(data).hexdigest()
    except (TypeError, ValueError, RecursionError, UnicodeError):
        raise DatasetError("INVALID_DATASET") from None


def source_digest(case):
    """Digest primary document content identity independently of case metadata.

    Canonical sorted unique (documentType, digest) pairs exclude claim/operation
    IDs, artifact versions, page selections and field/prompt configuration. If no
    primary references exist, policy/HR content identities are used; reference-
    free demonstrations fall back to the bundle with volatile request IDs removed.
    This detects identical source sets, not independently established families.
    """
    try:
        from pydantic import TypeAdapter
        digest_adapter = TypeAdapter(Digest)
        bundle = canonical_copy(case["bundle"])
        request = bundle.get("request", {})
        primary = request.get("evidenceRefs", [])
        fallback = request.get("policyRefs", []) + request.get("hrRefs", [])
        references = primary if primary else fallback
        if references:
            identities = set()
            for reference in references:
                document_type = reference["documentType"]
                if document_type not in ("claim", "manifest", "rooming_list", "boarding_pass", "policy", "hr"):
                    raise DatasetError("INVALID_DATASET")
                identities.add((document_type, digest_adapter.validate_python(reference["digest"])))
            return case_digest({"sourceContent": sorted(identities)})
        for name in ("operationId", "correlationId", "claimId", "claimVersion", "schemaVersion", "contractVersion", "promptVersion", "configurationVersion", "limits", "allowedFields"):
            request.pop(name, None)
        return case_digest({"referenceFreeBundle": bundle})
    except (ValidationError, TypeError, ValueError, KeyError, AttributeError):
        raise DatasetError("INVALID_DATASET") from None


def parse_manifest(value) -> DatasetManifest:
    try:
        if isinstance(value, DatasetManifest):
            value = value.model_dump(warnings=False)
        return DatasetManifest.model_validate(canonical_copy(value))
    except (ValidationError, TypeError, ValueError):
        raise DatasetError("INVALID_DATASET") from None


def dataset_fingerprint(manifest) -> str:
    return case_digest(parse_manifest(manifest).model_dump(warnings=False))


def prepare_dataset(manifest, *, split, authority=None):
    """Validate metadata and permission before any resolver or case-content read."""
    manifest = parse_manifest(manifest)
    if split not in ("development", "test"):
        raise DatasetError("INVALID_DATASET")
    descriptors = [case for case in manifest.cases if case.split == split]
    if split == "test" and not descriptors:
        raise DatasetError("INVALID_DATASET")
    fingerprint = dataset_fingerprint(manifest)
    grant = None
    if manifest.dataClassification == "sanitized_client" or split == "test" or authority is not None:
        if authority is None:
            raise DatasetError("DATASET_PERMISSION_DENIED" if manifest.dataClassification == "sanitized_client" else "CUSTODY_REQUIRED")
        try:
            grant = authority.authorize(parse_manifest(manifest), split)
            if not isinstance(grant, DatasetAuthorization):
                raise DatasetError("DATASET_PERMISSION_DENIED")
            grant = DatasetAuthorization.model_validate(grant.model_dump(warnings=False))
        except Exception:
            raise DatasetError("DATASET_PERMISSION_DENIED") from None
        if grant.datasetFingerprint != fingerprint or grant.split != split:
            raise DatasetError("DATASET_PERMISSION_DENIED")
    if split == "test":
        if grant is None or grant.custody != "trusted_custodian":
            raise DatasetError("CUSTODY_REQUIRED")
        if any(case.labelStatus != "labelled" for case in descriptors):
            raise DatasetError("LABELS_REQUIRED")
        if manifest.dataClassification == "sanitized_client" and grant.exposureState != "custodian_asserted_unseen":
            raise DatasetError("CUSTODY_REQUIRED")
    labelled = sum(case.labelStatus == "labelled" for case in descriptors)
    metadata = DatasetMetadata(
        datasetId=manifest.datasetId, version=manifest.version, classification=manifest.dataClassification,
        split=split, fingerprint=fingerprint, caseCount=len(descriptors), inventoryCaseCount=len(manifest.cases),
        labelledCaseCount=labelled, unlabelledCaseCount=len(descriptors)-labelled,
        heldOutCaseCount=len(descriptors) if split == "test" else 0,
        labelAuthority="developer_synthetic" if manifest.dataClassification == "synthetic" else "finance_confirmed",
        custody=grant.custody if grant else "not_required",
        permissionRef=grant.permissionRef if grant else None,
        exposureState="synthetic_demo" if manifest.dataClassification == "synthetic" else (grant.exposureState if split == "test" else "development_exposed"),
    )
    return manifest, metadata


def reauthorize_dataset(manifest, metadata, *, authority=None):
    """Recheck the same authority and exact permission/custody binding."""
    _, current = prepare_dataset(manifest, split=metadata.split, authority=authority)
    if current.model_dump(warnings=False) != metadata.model_dump(warnings=False):
        raise DatasetError("DATASET_PERMISSION_DENIED")


def validate_expected(expected):
    """Validate labels without retaining raw validation error text."""
    try:
        if not isinstance(expected, dict) or set(expected) != {"facts", "missingInformation", "discrepancies", "policyPassages", "referral"}:
            raise DatasetError("INVALID_DATASET")
        if type(expected["referral"]) is not bool:
            raise DatasetError("INVALID_DATASET")
        if not all(type(expected[key]) is list for key in ("facts", "missingInformation", "discrepancies", "policyPassages")):
            raise DatasetError("INVALID_DATASET")
        for fact in expected["facts"]:
            if not isinstance(fact, dict) or set(fact) != {"field", "value", "unit", "citations"}:
                raise DatasetError("INVALID_DATASET")
            Fact.model_validate(dict(fact, factId="label-fact", claimId="label-claim"))
        for issue in expected["missingInformation"] + expected["discrepancies"]:
            Issue.model_validate(issue)
        for citation in expected["policyPassages"]:
            Citation.model_validate(citation)
        if expected["referral"] != bool(expected["missingInformation"] or expected["discrepancies"]):
            raise DatasetError("INVALID_DATASET")
    except (ValidationError, TypeError, ValueError, KeyError):
        raise DatasetError("INVALID_DATASET") from None
    return canonical_copy(expected)


def load_dataset(manifest, *, split, resolver: CaseResolver, authority=None) -> LoadedDataset:
    manifest, metadata = prepare_dataset(manifest, split=split, authority=authority)
    cases = []
    for descriptor in manifest.cases:
        if descriptor.split != split:
            continue
        reauthorize_dataset(manifest, metadata, authority=authority)
        try:
            resolved = canonical_copy(resolver.resolve(CaseDescriptor.model_validate(descriptor.model_dump(warnings=False))))
        except Exception:
            raise DatasetError("CASE_RESOLUTION_FAILED") from None
        reauthorize_dataset(manifest, metadata, authority=authority)
        if case_digest(resolved) != descriptor.caseDigest:
            raise DatasetError("CASE_INTEGRITY_MISMATCH")
        if source_digest(resolved) != descriptor.sourceDigest:
            raise DatasetError("CASE_INTEGRITY_MISMATCH")
        if not isinstance(resolved, dict) or set(resolved) != {"caseId", "family", "revision", "split", "bundle", "expected"}:
            raise DatasetError("CASE_INTEGRITY_MISMATCH")
        if any(resolved[key] != wanted for key, wanted in (("caseId", descriptor.caseId), ("family", descriptor.familyId), ("revision", descriptor.revision), ("split", descriptor.split))):
            raise DatasetError("CASE_INTEGRITY_MISMATCH")
        if not isinstance(resolved["bundle"], dict) or resolved["bundle"].get("dataClassification") != manifest.dataClassification:
            raise DatasetError("CASE_INTEGRITY_MISMATCH")
        if descriptor.labelStatus == "missing":
            if resolved["expected"] is not None:
                raise DatasetError("CASE_INTEGRITY_MISMATCH")
        else:
            resolved["expected"] = validate_expected(resolved["expected"])
        cases.append(resolved)
    return LoadedDataset(cases=cases, metadata=metadata)
