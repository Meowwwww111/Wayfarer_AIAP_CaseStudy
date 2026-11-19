"""Strict concrete API-01/02/03 projection of WAYFARER-POC-SHARED-v0.1.

This projection awaits Person 2 review. All facts remain unverified candidates.
Synthetic bundles and separately authorized sanitized references use distinct projections.
"""
from __future__ import annotations

from datetime import date, datetime
import re
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .errors import BoundaryError

SCHEMA_VERSION = "1.0"
CONTRACT_VERSION = "WAYFARER-POC-SHARED-v0.1"
FOUNDATION_SHA256 = "551afc3730b4be5f412da6abebfff954bddaf9534f41cbf954eb5d80bb7cd412"
PROMPT_VERSION = "fixture-prompt-v1"
CONFIGURATION_VERSION = "local-fixture-v1"
EXTRACTOR_VERSION = "fixture-extractor-v1"

Identifier = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=80, pattern=r"^[A-Za-z][A-Za-z0-9_.-]*$")]
Digest = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9a-f]{64}$")]
FieldName = Literal["leaderRef", "tourRef", "tripStartDate", "tripEndDate", "scheduledDeparture", "actualDeparture", "timeZone", "passengerCount", "staffStatus", "claimedAmount", "currency"]
FIELD_UNITS = {
    "leaderRef": "reference", "tourRef": "reference",
    "tripStartDate": "date", "tripEndDate": "date",
    "scheduledDeparture": "datetime", "actualDeparture": "datetime",
    "timeZone": "timeZone", "passengerCount": "persons",
    "staffStatus": "status", "claimedAmount": "decimal", "currency": "currency",
}
ReasonCode = Literal["MISSING", "UNREADABLE", "CONFLICTING", "AMBIGUOUS", "POLICY_MISSING"]
Unit = Literal["reference", "date", "datetime", "timeZone", "persons", "status", "decimal", "currency"]
PositiveInt = Annotated[int, Field(strict=True, ge=1)]
NonnegativeInt = Annotated[int, Field(strict=True, ge=0)]
DecimalText = Annotated[str, StringConstraints(strict=True, max_length=30, pattern=r"^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")]


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, validate_default=True)


class Limits(ContractModel):
    maxAttempts: Annotated[int, Field(ge=1, le=3)] = 2
    timeoutSeconds: Annotated[float, Field(gt=0, le=30, allow_inf_nan=False)] = 5.0
    maxPages: Annotated[int, Field(ge=1, le=50)] = 20
    maxInputTokens: Annotated[int, Field(ge=1, le=50000)] = 10000
    maxOutputTokens: Annotated[int, Field(ge=1, le=50000)] = 10000
    maxCostUsd: DecimalText = "0"


class EvidenceReference(ContractModel):
    evidenceId: Identifier
    claimId: Identifier
    artifactId: Identifier
    version: Identifier
    digest: Digest
    documentType: Literal["claim", "manifest", "rooming_list", "boarding_pass", "policy", "hr"]
    origin: Literal["synthetic"] = "synthetic"
    attestationRef: Identifier
    validationState: Literal["permitted"] = "permitted"
    pages: Annotated[list[PositiveInt], Field(min_length=1, max_length=50)]
    policyId: Identifier | None = None
    authorityRef: Identifier | None = None
    policyStatus: Literal["approved"] | None = None

    @model_validator(mode="after")
    def valid_policy_and_pages(self) -> Self:
        if len(set(self.pages)) != len(self.pages):
            raise ValueError("duplicate pages")
        policy_values = (self.policyId, self.authorityRef, self.policyStatus)
        if self.documentType == "policy" and any(v is None for v in policy_values):
            raise ValueError("policy authority required")
        if self.documentType != "policy" and any(v is not None for v in policy_values):
            raise ValueError("policy metadata on non-policy evidence")
        return self


class ExtractionRequestV1(ContractModel):
    schemaVersion: Literal["1.0"] = SCHEMA_VERSION
    contractVersion: Literal["WAYFARER-POC-SHARED-v0.1"] = CONTRACT_VERSION
    operationId: Identifier
    correlationId: Identifier
    claimId: Identifier
    claimVersion: PositiveInt
    evidenceRefs: Annotated[list[EvidenceReference], Field(max_length=50)]
    policyRefs: Annotated[list[EvidenceReference], Field(max_length=20)] = Field(default_factory=list)
    hrRefs: Annotated[list[EvidenceReference], Field(max_length=20)] = Field(default_factory=list)
    allowedFields: Annotated[list[FieldName], Field(min_length=1, max_length=11)]
    promptVersion: Literal["fixture-prompt-v1"] = PROMPT_VERSION
    configurationVersion: Literal["local-fixture-v1"] = CONFIGURATION_VERSION
    limits: Limits = Field(default_factory=Limits)

    @model_validator(mode="after")
    def scoped_lists(self) -> Self:
        if len(set(self.allowedFields)) != len(self.allowedFields):
            raise ValueError("duplicate fields")
        all_refs = self.evidenceRefs + self.policyRefs + self.hrRefs
        if len({r.evidenceId for r in all_refs}) != len(all_refs):
            raise ValueError("duplicate evidence IDs")
        if any(r.claimId != self.claimId for r in all_refs):
            raise ValueError("claim scope mismatch")
        if any(r.documentType in ("policy", "hr") for r in self.evidenceRefs):
            raise ValueError("wrong reference category")
        if any(r.documentType != "policy" for r in self.policyRefs):
            raise ValueError("wrong policy category")
        if any(r.documentType != "hr" for r in self.hrRefs):
            raise ValueError("wrong HR category")
        return self


class Citation(ContractModel):
    evidenceId: Identifier
    version: Identifier
    digest: Digest
    page: PositiveInt
    section: Identifier
    anchor: Identifier


class Fact(ContractModel):
    factId: Identifier
    claimId: Identifier
    field: FieldName
    value: Annotated[str, Field(max_length=120)] | int | None
    unit: Unit
    citations: Annotated[list[Citation], Field(max_length=100)]
    status: Literal["unverified"] = "unverified"

    @model_validator(mode="after")
    def field_type_and_unit(self) -> Self:
        if self.unit != FIELD_UNITS[self.field]:
            raise ValueError("unit does not match field")
        value = self.value
        if value is None:
            return self
        if self.field == "passengerCount":
            if type(value) is not int or value < 0 or value > 100000:
                raise ValueError("invalid count candidate")
            return self
        if not isinstance(value, str):
            raise ValueError("text candidate required")
        if self.field in ("leaderRef", "tourRef") and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,79}", value):
            raise ValueError("invalid permitted reference")
        if self.field in ("tripStartDate", "tripEndDate"):
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                raise ValueError("ISO date required")
            date.fromisoformat(value)
        if self.field in ("scheduledDeparture", "actualDeparture"):
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-9]{2})", value):
                raise ValueError("offset ISO datetime required")
            dt = datetime.fromisoformat(value)
            if dt.utcoffset() is None:
                raise ValueError("offset required")
        if self.field == "timeZone":
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError):
                raise ValueError("known timezone required") from None
        if self.field == "staffStatus" and value not in ("staff", "freelancer", "unknown"):
            raise ValueError("invalid status candidate")
        if self.field == "claimedAmount" and not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", value):
            raise ValueError("exact nonnegative decimal text required")
        if self.field == "currency" and not re.fullmatch(r"[A-Z]{3}", value):
            raise ValueError("currency code required")
        return self


class Issue(ContractModel):
    field: FieldName | None
    reason: ReasonCode
    citations: Annotated[list[Citation], Field(max_length=100)] = Field(default_factory=list)


class Usage(ContractModel):
    mode: Literal["fixture"] = "fixture"
    attempts: Annotated[int, Field(ge=0, le=3)] = 0
    retries: Annotated[int, Field(ge=0, le=2)] = 0
    pagesRead: NonnegativeInt = 0
    inputTokensEstimated: NonnegativeInt = 0
    outputTokensEstimated: NonnegativeInt = 0
    elapsedMs: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0
    externalCalls: Literal[0] = 0
    modelInputTokens: None = None
    modelOutputTokens: None = None
    modelCostUsd: None = None


class ExtractionCandidateV1(ContractModel):
    schemaVersion: Literal["1.0"] = SCHEMA_VERSION
    contractVersion: Literal["WAYFARER-POC-SHARED-v0.1"] = CONTRACT_VERSION
    operationId: Identifier
    correlationId: Identifier
    claimId: Identifier
    claimVersion: PositiveInt
    facts: Annotated[list[Fact], Field(max_length=200)]
    missingInformation: Annotated[list[Issue], Field(max_length=100)]
    discrepancies: Annotated[list[Issue], Field(max_length=100)]
    policyPassages: Annotated[list[Citation], Field(max_length=100)]
    explanation: Literal["UNVERIFIED_CANDIDATES", "REVIEW_REQUIRED"]
    outcome: Literal["ExtractedUnverified", "NeedsInformation"]
    extractorVersion: Identifier
    promptVersion: Literal["fixture-prompt-v1"] = PROMPT_VERSION
    configurationVersion: Literal["local-fixture-v1"] = CONFIGURATION_VERSION
    usage: Usage = Field(default_factory=Usage)

    @model_validator(mode="after")
    def valid_fact_identity(self) -> Self:
        if len({f.factId for f in self.facts}) != len(self.facts):
            raise ValueError("duplicate fact IDs")
        if any(f.claimId != self.claimId for f in self.facts):
            raise ValueError("fact claim mismatch")
        return self


BoundaryCode = Literal[
    "INVALID_SCHEMA", "INVALID_PROVENANCE", "UNAUTHORIZED_SCOPE",
    "PRIVACY_BLOCKED", "POLICY_BLOCKED", "BUDGET_EXHAUSTED",
    "TRANSIENT_PROVIDER_FAILURE", "PROVIDER_FAILURE", "PROVIDER_DISABLED",
    "STALE_VERSION", "TIMEOUT", "UNSUPPORTED_VERSION",
]


class FailureReason(ContractModel):
    code: BoundaryCode
    # Orchestration has exhausted or safely stopped this attempt. A caller may
    # begin another authorized operation; the response never requests auto-retry.
    retryable: Literal[False] = False


class ExtractionFailureV1(ContractModel):
    """Safe API-02 failure envelope; never document/provider exception prose."""
    schemaVersion: Literal["1.0"] = SCHEMA_VERSION
    contractVersion: Literal["WAYFARER-POC-SHARED-v0.1"] = CONTRACT_VERSION
    operationId: Identifier | None
    correlationId: Identifier | None
    claimId: Identifier | None
    claimVersion: PositiveInt | None
    outcome: Literal["Failed", "PolicyBlocked"]
    error: FailureReason
    usage: Usage = Field(default_factory=Usage)


class EvidenceSection(ContractModel):
    section: Identifier
    anchor: Identifier
    text: Annotated[str, Field(max_length=20000)]
    readable: bool = True


class EvidencePage(ContractModel):
    page: PositiveInt
    sections: Annotated[list[EvidenceSection], Field(min_length=1, max_length=100)]


class SyntheticArtifact(ContractModel):
    reference: EvidenceReference
    pages: Annotated[list[EvidencePage], Field(min_length=1, max_length=50)]


class SyntheticBundle(ContractModel):
    dataClassification: Literal["synthetic"]
    request: ExtractionRequestV1
    artifacts: Annotated[list[SyntheticArtifact], Field(max_length=90)]


# The fixture projection above remains API 1.0. Azure usage and configuration are
# an explicit API 1.1 projection; provider output never chooses these versions.
AZURE_SCHEMA_VERSION = "1.1"
AZURE_PROMPT_VERSION = "azure-extraction-prompt-v1"
AZURE_CONFIGURATION_VERSION = "azure-synthetic-v1"
AZURE_EXTRACTOR_VERSION = "azure-extractor-v1"


class ExtractionRequestV1_1(ExtractionRequestV1):
    schemaVersion: Literal["1.1"] = AZURE_SCHEMA_VERSION
    promptVersion: Literal["azure-extraction-prompt-v1"] = AZURE_PROMPT_VERSION
    configurationVersion: Literal["azure-synthetic-v1"] = AZURE_CONFIGURATION_VERSION


class AzureUsage(ContractModel):
    mode: Literal["azure"] = "azure"
    attempts: Annotated[int, Field(ge=0, le=3)] = 0
    retries: Annotated[int, Field(ge=0, le=2)] = 0
    pagesRead: NonnegativeInt = 0
    inputTokensEstimated: NonnegativeInt = 0
    outputTokensEstimated: NonnegativeInt = 0
    elapsedMs: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0
    externalCalls: NonnegativeInt = 0
    modelInputTokens: NonnegativeInt | None = None
    modelOutputTokens: NonnegativeInt | None = None
    modelCostUsd: None = None
    reservedCostUsd: DecimalText = "0"
    billingUnknown: bool = False


class ExtractionCandidateV1_1(ExtractionCandidateV1):
    schemaVersion: Literal["1.1"] = AZURE_SCHEMA_VERSION
    promptVersion: Literal["azure-extraction-prompt-v1"] = AZURE_PROMPT_VERSION
    configurationVersion: Literal["azure-synthetic-v1"] = AZURE_CONFIGURATION_VERSION
    usage: AzureUsage = Field(default_factory=AzureUsage)


class ExtractionFailureV1_1(ExtractionFailureV1):
    schemaVersion: Literal["1.1"] = AZURE_SCHEMA_VERSION
    promptVersion: Literal["azure-extraction-prompt-v1"] = AZURE_PROMPT_VERSION
    configurationVersion: Literal["azure-synthetic-v1"] = AZURE_CONFIGURATION_VERSION
    usage: AzureUsage = Field(default_factory=AzureUsage)


class SyntheticBundleV1_1(SyntheticBundle):
    request: ExtractionRequestV1_1


AZURE_UNPRICED_SCHEMA_VERSION = "1.2"
AZURE_UNPRICED_CONFIGURATION_VERSION = "azure-synthetic-unpriced-v1"


class AzureUnpricedLimits(Limits):
    maxAttempts: Annotated[int, Field(ge=1, le=3)] = 1
    maxCostUsd: None = None


class ExtractionRequestV1_2(ExtractionRequestV1_1):
    schemaVersion: Literal["1.2"] = AZURE_UNPRICED_SCHEMA_VERSION
    configurationVersion: Literal["azure-synthetic-unpriced-v1"] = AZURE_UNPRICED_CONFIGURATION_VERSION
    limits: AzureUnpricedLimits = Field(default_factory=AzureUnpricedLimits)
    spendPolicy: Literal["user_approved_unpriced"]


class AzureUnpricedUsage(AzureUsage):
    reservedCostUsd: None = None
    spendPolicy: Literal["user_approved_unpriced"] = "user_approved_unpriced"
    pricingStatus: Literal["unverified"] = "unverified"


class ExtractionCandidateV1_2(ExtractionCandidateV1_1):
    schemaVersion: Literal["1.2"] = AZURE_UNPRICED_SCHEMA_VERSION
    configurationVersion: Literal["azure-synthetic-unpriced-v1"] = AZURE_UNPRICED_CONFIGURATION_VERSION
    usage: AzureUnpricedUsage = Field(default_factory=AzureUnpricedUsage)


class ExtractionFailureV1_2(ExtractionFailureV1_1):
    schemaVersion: Literal["1.2"] = AZURE_UNPRICED_SCHEMA_VERSION
    configurationVersion: Literal["azure-synthetic-unpriced-v1"] = AZURE_UNPRICED_CONFIGURATION_VERSION
    usage: AzureUnpricedUsage = Field(default_factory=AzureUnpricedUsage)


class SyntheticBundleV1_2(SyntheticBundleV1_1):
    request: ExtractionRequestV1_2


PERMITTED_SCHEMA_VERSION = "1.3"
PERMITTED_CONFIGURATION_VERSION = "azure-permitted-v1"


class EvidenceReferenceV1_3(EvidenceReference):
    """Upstream sanitized reference; authority is an out-of-band trusted hook."""
    origin: Literal["sanitized"] = "sanitized"


class ExtractionRequestV1_3(ExtractionRequestV1_1):
    schemaVersion: Literal["1.3"] = PERMITTED_SCHEMA_VERSION
    configurationVersion: Literal["azure-permitted-v1"] = PERMITTED_CONFIGURATION_VERSION
    evidenceRefs: Annotated[list[EvidenceReferenceV1_3], Field(max_length=50)]
    policyRefs: Annotated[list[EvidenceReferenceV1_3], Field(max_length=20)] = Field(default_factory=list)
    hrRefs: Annotated[list[EvidenceReferenceV1_3], Field(max_length=20)] = Field(default_factory=list)
    processingContextRef: Identifier


class ExtractionCandidateV1_3(ExtractionCandidateV1_1):
    schemaVersion: Literal["1.3"] = PERMITTED_SCHEMA_VERSION
    configurationVersion: Literal["azure-permitted-v1"] = PERMITTED_CONFIGURATION_VERSION
    processingContextRef: Identifier


class ExtractionFailureV1_3(ExtractionFailureV1_1):
    schemaVersion: Literal["1.3"] = PERMITTED_SCHEMA_VERSION
    configurationVersion: Literal["azure-permitted-v1"] = PERMITTED_CONFIGURATION_VERSION
    processingContextRef: Identifier | None = None


def _request_model(value: object) -> type[ExtractionRequestV1] | type[ExtractionRequestV1_1] | type[ExtractionRequestV1_2] | type[ExtractionRequestV1_3]:
    version = value.get("schemaVersion", SCHEMA_VERSION) if isinstance(value, dict) else SCHEMA_VERSION
    if version == SCHEMA_VERSION:
        return ExtractionRequestV1
    if version == AZURE_SCHEMA_VERSION:
        return ExtractionRequestV1_1
    if version == AZURE_UNPRICED_SCHEMA_VERSION:
        return ExtractionRequestV1_2
    if version == PERMITTED_SCHEMA_VERSION:
        return ExtractionRequestV1_3
    raise BoundaryError("UNSUPPORTED_VERSION")


def validate_request(value: object) -> ExtractionRequestV1 | ExtractionRequestV1_1 | ExtractionRequestV1_2 | ExtractionRequestV1_3:
    """Select a supported projection and revalidate mutable in-process models."""
    instance_type = type(value) if isinstance(value, BaseModel) else None
    if instance_type is not None:
        if instance_type not in (ExtractionRequestV1, ExtractionRequestV1_1, ExtractionRequestV1_2, ExtractionRequestV1_3):
            raise BoundaryError("INVALID_SCHEMA")
        value = value.model_dump(warnings=False)
    model = _request_model(value)
    if instance_type is not None and instance_type is not model:
        raise BoundaryError("INVALID_SCHEMA")
    parsed = model.model_validate(value)
    return model.model_validate(parsed.model_dump(warnings=False))


def validate_bundle(value: object) -> SyntheticBundle | SyntheticBundleV1_1 | SyntheticBundleV1_2:
    """Admit only versioned synthetic bundles; never infer a real intake path."""
    instance_type = type(value) if isinstance(value, BaseModel) else None
    if instance_type is not None:
        expected_request = {SyntheticBundle: ExtractionRequestV1,
                            SyntheticBundleV1_1: ExtractionRequestV1_1,
                            SyntheticBundleV1_2: ExtractionRequestV1_2}.get(instance_type)
        if expected_request is None or type(value.request) is not expected_request:
            raise BoundaryError("INVALID_SCHEMA")
        value = value.model_dump(warnings=False)
    request = value.get("request") if isinstance(value, dict) else None
    if isinstance(request, BaseModel) and getattr(request, "schemaVersion", None) == PERMITTED_SCHEMA_VERSION:
        raise BoundaryError("PRIVACY_BLOCKED")
    request_model = _request_model(request)
    if request_model is ExtractionRequestV1_3:
        raise BoundaryError("PRIVACY_BLOCKED")
    model = {ExtractionRequestV1: SyntheticBundle, ExtractionRequestV1_1: SyntheticBundleV1_1,
             ExtractionRequestV1_2: SyntheticBundleV1_2}[request_model]
    if instance_type is not None and instance_type is not model:
        raise BoundaryError("INVALID_SCHEMA")
    parsed = model.model_validate(value)
    return model.model_validate(parsed.model_dump(warnings=False))
