"""SYNTHETIC authority/source simulation for the new permitted interface.

This fixture cannot establish client permission, sanitization or real identity.
It generates its own synthetic bytes and never reads files or credentials.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from poc.wayfarer_ai.admission import AdmittedDocument, AdmissionGrant, request_digest
from poc.wayfarer_ai.contracts import ExtractionRequestV1_3, EvidenceReferenceV1_3
from poc.wayfarer_ai.errors import BoundaryError
from .pdf_factory import synthetic_pdf


class SyntheticAuthority:
    def __init__(self):
        self.revoked = False
    def authorize(self, request, provider_fingerprint):
        if self.revoked or request.claimId != 'SYNTHETIC-PERMITTED-CLAIM':
            raise BoundaryError('PRIVACY_BLOCKED')
        return AdmissionGrant(grantId='synthetic-grant', requestDigest=request_digest(request),
            providerFingerprint=provider_fingerprint, processingContextRef=request.processingContextRef,
            processingLocationRef='synthetic-location', retentionPolicyRef='synthetic-retention',
            clientPermissionRef='synthetic-permission', passportBoundaryRef='synthetic-boundary',
            permissionsVerified=True, passportBoundaryVerified=True,
            expiresAt=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat())


class SyntheticSource:
    def __init__(self, documents):
        self.documents = documents
        self.calls = 0
    def fetch(self, reference):
        self.calls += 1
        document = self.documents.get(reference.evidenceId)
        if document is None:
            raise BoundaryError('UNAUTHORIZED_SCOPE')
        return AdmittedDocument(document.reference.model_copy(deep=True), document.mediaType, document.content)


def make_example():
    claim = synthetic_pdf(['SYNTHETIC tour reference is SYNTHETIC-TOUR.', ''])
    policy = json.dumps([{'page':1,'sections':[{'section':'synthetic-rule','anchor':'synthetic-policy',
                         'text':'SYNTHETIC policy: tourRef is evidence only. No entitlement rule or real rate is defined.', 'readable':True}]}],sort_keys=True,separators=(',',':')).encode()
    def reference(identity, content, kind, pages):
        data=dict(evidenceId=identity,claimId='SYNTHETIC-PERMITTED-CLAIM',artifactId=identity+'-artifact',version='synthetic-v1',
                  digest=hashlib.sha256(content).hexdigest(),documentType=kind,origin='sanitized',
                  attestationRef='synthetic-attestation',validationState='permitted',pages=pages)
        if kind=='policy':data.update(policyId='synthetic-policy',authorityRef='synthetic-finance',policyStatus='approved')
        return EvidenceReferenceV1_3.model_validate(data)
    claim_ref=reference('synthetic-pdf',claim,'claim',[1,2])
    policy_ref=reference('synthetic-policy',policy,'policy',[1])
    request=ExtractionRequestV1_3(operationId='synthetic-operation',correlationId='synthetic-correlation',
        claimId='SYNTHETIC-PERMITTED-CLAIM',claimVersion=1,evidenceRefs=[claim_ref],policyRefs=[policy_ref],hrRefs=[],
        allowedFields=['tourRef'],processingContextRef='synthetic-processing-context',
        limits={'maxAttempts':1,'maxCostUsd':'1.00','timeoutSeconds':10.0,'maxInputTokens':20000,'maxOutputTokens':1200})
    source=SyntheticSource({claim_ref.evidenceId:AdmittedDocument(claim_ref,'application/pdf',claim),
                           policy_ref.evidenceId:AdmittedDocument(policy_ref,'application/vnd.wayfarer.sections+json',policy)})
    return request, source, SyntheticAuthority()
