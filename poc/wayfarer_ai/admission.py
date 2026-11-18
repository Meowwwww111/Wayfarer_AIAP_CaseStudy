"""Trusted permitted-evidence admission, exact scoped reads and revocation checks.

Nothing in a request JSON is permission. Person 2 must inject the authority and
source hooks. The default denies access before any bytes are fetched or decoded.
This module retains only an in-memory parsed evidence snapshot; it never writes
raw artifacts, prompts or provider exception text.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from typing import Literal, Protocol, Self

from pydantic import ValidationError, model_validator

from .contracts import (
    Citation, ContractModel, Digest, EvidencePage, EvidenceReferenceV1_3,
    ExtractionRequestV1_3, Identifier, validate_request,
)
from .errors import BoundaryError
from .evidence import Passage

MAX_ARTIFACT_BYTES = 5_000_000
MAX_TOTAL_TEXT = 200_000
ALLOWED_MEDIA_TYPES = frozenset({"application/vnd.wayfarer.sections+json", "application/pdf"})


@dataclass(frozen=True)
class AdmittedDocument:
    reference: EvidenceReferenceV1_3
    mediaType: str
    content: bytes = field(repr=False)


class AdmittedSource(Protocol):
    def fetch(self, reference: EvidenceReferenceV1_3) -> AdmittedDocument: ...


class DocumentDecoder(Protocol):
    def decode(self, document: AdmittedDocument, allowed_pages: list[int]) -> list[EvidencePage]: ...


class AdmissionGrant(ContractModel):
    grantId: Identifier
    requestDigest: Digest
    providerFingerprint: Digest
    processingContextRef: Identifier
    processingLocationRef: Identifier
    retentionPolicyRef: Identifier
    clientPermissionRef: Identifier
    passportBoundaryRef: Identifier
    permissionsVerified: Literal[True]
    passportBoundaryVerified: Literal[True]
    expiresAt: str

    @model_validator(mode="before")
    @classmethod
    def explicit_verified_flags(cls, value):
        if isinstance(value, dict) and (value.get("permissionsVerified") is not True
                                        or value.get("passportBoundaryVerified") is not True):
            raise ValueError("explicit verified flags required")
        return value

    @model_validator(mode="after")
    def aware_expiry(self) -> Self:
        try:
            expiry = datetime.fromisoformat(self.expiresAt)
        except (ValueError, TypeError):
            raise ValueError("aware ISO expiry required") from None
        if expiry.tzinfo is None or expiry.utcoffset() is None:
            raise ValueError("aware ISO expiry required")
        return self


class AdmissionAuthority(Protocol):
    def authorize(self, request: ExtractionRequestV1_3, provider_fingerprint: str) -> AdmissionGrant: ...


class DenyAdmissionAuthority:
    def authorize(self, request: ExtractionRequestV1_3, provider_fingerprint: str) -> AdmissionGrant:
        raise BoundaryError("PRIVACY_BLOCKED")


def request_digest(request: ExtractionRequestV1_3) -> str:
    """Bind every field/default/page/budget in a revalidated 1.3 request."""
    try:
        checked = validate_request(request)
        if type(checked) is not ExtractionRequestV1_3:
            raise BoundaryError("INVALID_SCHEMA")
        value = checked.model_dump(mode="json", warnings=False)
        canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    except ValidationError:
        raise BoundaryError("INVALID_SCHEMA") from None


def _all_refs(request: ExtractionRequestV1_3) -> list[EvidenceReferenceV1_3]:
    return request.evidenceRefs + request.policyRefs + request.hrRefs


class PermittedEvidenceBroker:
    def __init__(self, request: ExtractionRequestV1_3, *, authority: AdmissionAuthority | None = None,
                 source: AdmittedSource, decoder: DocumentDecoder, provider_fingerprint: str):
        try:
            checked = validate_request(request)
            if type(checked) is not ExtractionRequestV1_3:
                raise BoundaryError("PRIVACY_BLOCKED")
            # Validate the fingerprint without accepting arbitrary provider IDs.
            if type(provider_fingerprint) is not str or len(provider_fingerprint) != 64 or any(c not in "0123456789abcdef" for c in provider_fingerprint):
                raise BoundaryError("UNAUTHORIZED_SCOPE")
            self._request = checked
            self._request_digest = request_digest(checked)
        except ValidationError:
            raise BoundaryError("INVALID_SCHEMA") from None
        self._authority = authority if authority is not None else DenyAdmissionAuthority()
        self._source = source
        self._decoder = decoder
        self._provider_fingerprint = provider_fingerprint
        self._grant_signature = None
        self._passages = {}
        self._refs = {r.evidenceId: r for r in _all_refs(self._request)}
        self.authorize_processing(provider_fingerprint)
        refs = _all_refs(self._request)
        if sum(len(ref.pages) for ref in refs) > self._request.limits.maxPages:
            raise BoundaryError("BUDGET_EXHAUSTED")
        if len({ref.artifactId for ref in refs}) != len(refs):
            raise BoundaryError("INVALID_PROVENANCE")
        total_text = 0
        for ref in refs:
            self.authorize_processing(provider_fingerprint)
            document = self._fetch(ref)
            self.authorize_processing(provider_fingerprint)
            pages = self._decode(document, ref.pages)
            self.authorize_processing(provider_fingerprint)
            if len(pages) != len(ref.pages) or {page.page for page in pages} != set(ref.pages):
                raise BoundaryError("INVALID_PROVENANCE")
            for page in pages:
                for section in page.sections:
                    key = (ref.evidenceId, page.page, section.section, section.anchor)
                    if key in self._passages:
                        raise BoundaryError("INVALID_PROVENANCE")
                    total_text += len(section.text)
                    if total_text > MAX_TOTAL_TEXT:
                        raise BoundaryError("BUDGET_EXHAUSTED")
                    citation = Citation(evidenceId=ref.evidenceId, version=ref.version, digest=ref.digest,
                                        page=page.page, section=section.section, anchor=section.anchor)
                    self._passages[key] = Passage(citation=citation, text=section.text, readable=section.readable)

    def authorize_processing(self, fingerprint: str) -> None:
        """Reauthorize exact captured context immediately before each use."""
        if fingerprint != self._provider_fingerprint:
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        try:
            value = self._authority.authorize(self._request.model_copy(deep=True), fingerprint)
            if type(value) is not AdmissionGrant:
                raise BoundaryError("PRIVACY_BLOCKED")
            grant = AdmissionGrant.model_validate(value.model_dump(warnings=False))
        except BoundaryError:
            raise
        except Exception:
            raise BoundaryError("PRIVACY_BLOCKED") from None
        if (grant.requestDigest != self._request_digest or grant.providerFingerprint != fingerprint
                or grant.processingContextRef != self._request.processingContextRef):
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        if datetime.fromisoformat(grant.expiresAt) <= datetime.now(timezone.utc):
            raise BoundaryError("PRIVACY_BLOCKED")
        signature = grant.model_dump(exclude={"expiresAt"}, warnings=False)
        if self._grant_signature is None:
            self._grant_signature = signature
        elif signature != self._grant_signature:
            raise BoundaryError("STALE_VERSION")

    def _fetch(self, reference: EvidenceReferenceV1_3) -> AdmittedDocument:
        try:
            document = self._source.fetch(reference.model_copy(deep=True))
            if type(document) is not AdmittedDocument:
                raise BoundaryError("INVALID_PROVENANCE")
            if type(document.content) is not bytes:
                raise BoundaryError("INVALID_SCHEMA")
            if len(document.content) > MAX_ARTIFACT_BYTES:
                raise BoundaryError("BUDGET_EXHAUSTED")
            if document.mediaType not in ALLOWED_MEDIA_TYPES:
                raise BoundaryError("INVALID_PROVENANCE")
            actual = EvidenceReferenceV1_3.model_validate(document.reference.model_dump(warnings=False))
            if actual.claimId != reference.claimId or actual.evidenceId != reference.evidenceId:
                raise BoundaryError("UNAUTHORIZED_SCOPE")
            if actual.version != reference.version:
                raise BoundaryError("STALE_VERSION")
            if actual.model_dump(warnings=False) != reference.model_dump(warnings=False):
                raise BoundaryError("INVALID_PROVENANCE")
            if hashlib.sha256(document.content).hexdigest() != reference.digest:
                raise BoundaryError("INVALID_PROVENANCE")
            return AdmittedDocument(reference.model_copy(deep=True), document.mediaType, document.content)
        except BoundaryError:
            raise
        except ValidationError:
            raise BoundaryError("INVALID_SCHEMA") from None
        except Exception:
            raise BoundaryError("INVALID_PROVENANCE") from None

    def _decode(self, document: AdmittedDocument, allowed_pages: list[int]) -> list[EvidencePage]:
        try:
            pages = self._decoder.decode(document, list(allowed_pages))
            if type(pages) is not list or len(pages) > self._request.limits.maxPages:
                raise BoundaryError("INVALID_PROVENANCE")
            checked = []
            for page in pages:
                if type(page) is not EvidencePage:
                    raise BoundaryError("INVALID_SCHEMA")
                checked.append(EvidencePage.model_validate(page.model_dump(warnings=False)))
            return checked
        except BoundaryError:
            raise
        except ValidationError:
            raise BoundaryError("INVALID_SCHEMA") from None
        except Exception:
            raise BoundaryError("INVALID_PROVENANCE") from None

    def _check_request(self, request: ExtractionRequestV1_3) -> ExtractionRequestV1_3:
        try:
            checked = validate_request(request)
        except (ValidationError, TypeError, AttributeError):
            raise BoundaryError("INVALID_SCHEMA") from None
        if type(checked) is not ExtractionRequestV1_3:
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        if checked.claimId != self._request.claimId:
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        if checked.claimVersion != self._request.claimVersion:
            raise BoundaryError("STALE_VERSION")
        if request_digest(checked) != self._request_digest:
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        return checked

    def retrieve(self, request: ExtractionRequestV1_3) -> list[Passage]:
        self._check_request(request)
        self.authorize_processing(self._provider_fingerprint)
        return [Passage(p.citation.model_copy(deep=True), p.text, p.readable) for p in self._passages.values()]

    def read(self, request: ExtractionRequestV1_3, ref: EvidenceReferenceV1_3, page: int) -> list[Passage]:
        self._check_request(request)
        self.authorize_processing(self._provider_fingerprint)
        try:
            checked_ref = EvidenceReferenceV1_3.model_validate(ref.model_dump(warnings=False))
        except (ValidationError, AttributeError, TypeError):
            raise BoundaryError("INVALID_SCHEMA") from None
        allowed = self._refs.get(checked_ref.evidenceId)
        if allowed is None or type(page) is not int or page not in allowed.pages:
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        if checked_ref.version != allowed.version:
            raise BoundaryError("STALE_VERSION")
        if checked_ref.model_dump(warnings=False) != allowed.model_dump(warnings=False):
            raise BoundaryError("INVALID_PROVENANCE")
        return [Passage(p.citation.model_copy(deep=True), p.text, p.readable) for key, p in self._passages.items()
                if key[0] == allowed.evidenceId and key[1] == page]

    def resolve(self, request: ExtractionRequestV1_3, citation: Citation) -> Passage:
        self._check_request(request)
        self.authorize_processing(self._provider_fingerprint)
        try:
            checked = Citation.model_validate(citation.model_dump(warnings=False))
        except (ValidationError, AttributeError, TypeError):
            raise BoundaryError("INVALID_SCHEMA") from None
        allowed = self._refs.get(checked.evidenceId)
        if allowed is None or checked.page not in allowed.pages:
            raise BoundaryError("UNAUTHORIZED_SCOPE")
        if checked.version != allowed.version:
            raise BoundaryError("STALE_VERSION")
        if checked.digest != allowed.digest:
            raise BoundaryError("INVALID_PROVENANCE")
        passage = self._passages.get((checked.evidenceId, checked.page, checked.section, checked.anchor))
        if passage is None:
            raise BoundaryError("INVALID_PROVENANCE")
        return Passage(passage.citation.model_copy(deep=True), passage.text, passage.readable)
