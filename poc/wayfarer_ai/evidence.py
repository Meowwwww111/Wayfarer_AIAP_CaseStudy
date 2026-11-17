"""API-03 development broker: exact scoped synthetic section reads.

This is a local broker simulation. It neither ingests raw files nor sanitizes
client data. Production input attestation and policy authority belong to Person 2.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
import re

from pydantic import ValidationError

from .contracts import (
    Citation, EvidencePage, EvidenceReference, ExtractionRequestV1, ExtractionRequestV1_1, ExtractionRequestV1_2,
    SyntheticBundle, SyntheticBundleV1_1, SyntheticBundleV1_2, validate_bundle, validate_request,
)
from .errors import BoundaryError


@dataclass(frozen=True)
class Passage:
    citation: Citation
    text: str
    readable: bool


def canonical_digest(pages: list[EvidencePage] | list[dict]) -> str:
    """SHA256 canonical UTF-8 JSON of the complete sanitized/synthetic pages."""
    records = [p.model_dump(warnings=False) if isinstance(p, EvidencePage) else p for p in pages]
    canonical = json.dumps(records, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _refs(request: ExtractionRequestV1 | ExtractionRequestV1_1 | ExtractionRequestV1_2) -> list[EvidenceReference]:
    return request.evidenceRefs + request.policyRefs + request.hrRefs


def _same_reference_except_pages(left: EvidenceReference, right: EvidenceReference) -> bool:
    return left.model_dump(exclude={"pages"}, warnings=False) == right.model_dump(exclude={"pages"}, warnings=False)


class EvidenceBroker:
    def __init__(self, bundle: SyntheticBundle | SyntheticBundleV1_1 | SyntheticBundleV1_2):
        # Revalidate copies: model_copy/update and in-process mutable model instances
        # must never bypass the boundary. Capture an immutable independent snapshot.
        try:
            if type(bundle) not in (SyntheticBundle, SyntheticBundleV1_1, SyntheticBundleV1_2) or bundle.dataClassification != "synthetic":
                raise BoundaryError("PRIVACY_BLOCKED")
            self._bundle = validate_bundle(bundle)
        except ValidationError:
            raise BoundaryError("INVALID_SCHEMA") from None
        self._artifacts = {}
        artifact_ids = set()
        self._passages = {}
        for artifact in self._bundle.artifacts:
            ref = artifact.reference
            if ref.claimId != self._bundle.request.claimId:
                raise BoundaryError("UNAUTHORIZED_SCOPE")
            if ref.evidenceId in self._artifacts or ref.artifactId in artifact_ids:
                raise BoundaryError("INVALID_PROVENANCE")
            artifact_ids.add(ref.artifactId)
            if canonical_digest(artifact.pages) != ref.digest:
                raise BoundaryError("INVALID_PROVENANCE")
            actual_pages = [p.page for p in artifact.pages]
            if len(set(actual_pages)) != len(actual_pages) or set(actual_pages) != set(ref.pages):
                raise BoundaryError("INVALID_PROVENANCE")
            for page in artifact.pages:
                for section in page.sections:
                    key = (ref.evidenceId, page.page, section.section, section.anchor)
                    if key in self._passages:
                        raise BoundaryError("INVALID_PROVENANCE")
                    # Synthetic sentinels test the refusal path. This is not an
                    # OCR/masking pipeline and not a privacy guarantee for raw data.
                    if re.search(r"passport|credential|api[ _-]?key|SYNTHETIC-PROHIBITED|^P<[A-Z]", section.text, re.IGNORECASE | re.MULTILINE):
                        raise BoundaryError("PRIVACY_BLOCKED")
                    citation = Citation(evidenceId=ref.evidenceId, version=ref.version, digest=ref.digest, page=page.page, section=section.section, anchor=section.anchor)
                    self._passages[key] = Passage(citation=citation, text=section.text, readable=section.readable)
            self._artifacts[ref.evidenceId] = artifact
        self._issued_refs = {r.evidenceId: r for r in _refs(self._bundle.request)}
        self._issued_categories = {r.evidenceId: category for category in ("evidenceRefs", "policyRefs", "hrRefs") for r in getattr(self._bundle.request, category)}
        self._check_request(self._bundle.request)

    def _check_request(self, request: ExtractionRequestV1 | ExtractionRequestV1_1 | ExtractionRequestV1_2) -> ExtractionRequestV1 | ExtractionRequestV1_1 | ExtractionRequestV1_2:
        if type(request) not in (ExtractionRequestV1, ExtractionRequestV1_1, ExtractionRequestV1_2):
            raise BoundaryError("INVALID_SCHEMA")
        # Check scope before schema errors so callers receive an actionable safe
        # scope code without reflecting any mismatched source value.
        if request.claimId != self._bundle.request.claimId:
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        if request.claimVersion != self._bundle.request.claimVersion:
            raise BoundaryError("STALE_VERSION")
        if (request.operationId != self._bundle.request.operationId
                or request.correlationId != self._bundle.request.correlationId):
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        for name in ("schemaVersion", "promptVersion", "configurationVersion", "spendPolicy"):
            if getattr(request, name, None) != getattr(self._bundle.request, name, None):
                raise BoundaryError("UNAUTHORIZED_SCOPE")
        for category in ("evidenceRefs", "policyRefs", "hrRefs"):
            for ref in getattr(request, category):
                if self._issued_categories.get(ref.evidenceId) != category:
                    raise BoundaryError("UNAUTHORIZED_SCOPE")
        try:
            checked = validate_request(request)
        except ValidationError:
            raise BoundaryError("INVALID_SCHEMA") from None
        issued_limits = self._bundle.request.limits
        for name in ("maxAttempts", "timeoutSeconds", "maxPages", "maxInputTokens", "maxOutputTokens"):
            if getattr(checked.limits, name) > getattr(issued_limits, name):
                raise BoundaryError("UNAUTHORIZED_SCOPE")
        if checked.limits.maxCostUsd is None or issued_limits.maxCostUsd is None:
            if checked.limits.maxCostUsd != issued_limits.maxCostUsd:
                raise BoundaryError("UNAUTHORIZED_SCOPE")
        elif Decimal(checked.limits.maxCostUsd) > Decimal(issued_limits.maxCostUsd):
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        if sum(len(ref.pages) for ref in _refs(checked)) > checked.limits.maxPages:
            raise BoundaryError("BUDGET_EXHAUSTED")
        if not set(checked.allowedFields).issubset(self._bundle.request.allowedFields):
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        for ref in _refs(checked):
            issued = self._issued_refs.get(ref.evidenceId)
            artifact = self._artifacts.get(ref.evidenceId)
            if issued is None or artifact is None:
                raise BoundaryError("UNAUTHORIZED_SCOPE")
            if ref.version != issued.version or ref.version != artifact.reference.version:
                raise BoundaryError("STALE_VERSION")
            if not _same_reference_except_pages(ref, issued) or not _same_reference_except_pages(ref, artifact.reference):
                raise BoundaryError("INVALID_PROVENANCE")
            if not set(ref.pages).issubset(issued.pages) or not set(ref.pages).issubset(artifact.reference.pages):
                raise BoundaryError("UNAUTHORIZED_SCOPE")
        return checked

    def read(self, request: ExtractionRequestV1 | ExtractionRequestV1_1 | ExtractionRequestV1_2, ref: EvidenceReference, page: int) -> list[Passage]:
        checked = self._check_request(request)
        allowed = next((r for r in _refs(checked) if r.evidenceId == ref.evidenceId), None)
        if allowed is None or page not in allowed.pages:
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        if ref.version != allowed.version:
            raise BoundaryError("STALE_VERSION")
        if ref.model_dump(warnings=False) != allowed.model_dump(warnings=False):
            raise BoundaryError("INVALID_PROVENANCE")
        return [Passage(p.citation.model_copy(deep=True), p.text, p.readable)
                for key, p in self._passages.items() if key[0] == ref.evidenceId and key[1] == page]

    def retrieve(self, request: ExtractionRequestV1 | ExtractionRequestV1_1 | ExtractionRequestV1_2) -> list[Passage]:
        checked = self._check_request(request)
        results = []
        for ref in _refs(checked):
            for page in ref.pages:
                results.extend(self.read(checked, ref, page))
        return results

    def resolve(self, request: ExtractionRequestV1 | ExtractionRequestV1_1 | ExtractionRequestV1_2, citation: Citation) -> Passage:
        checked = self._check_request(request)
        allowed = next((r for r in _refs(checked) if r.evidenceId == citation.evidenceId), None)
        if allowed is None or citation.page not in allowed.pages:
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        if citation.version != allowed.version:
            raise BoundaryError("STALE_VERSION")
        if citation.digest != allowed.digest:
            raise BoundaryError("INVALID_PROVENANCE")
        key = (citation.evidenceId, citation.page, citation.section, citation.anchor)
        result = self._passages.get(key)
        if result is None:
            raise BoundaryError("INVALID_PROVENANCE")
        return Passage(result.citation.model_copy(deep=True), result.text, result.readable)
