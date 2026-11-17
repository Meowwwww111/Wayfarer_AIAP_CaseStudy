"""Provider seam. Only the labelled fixture implementation is enabled."""
from __future__ import annotations

from typing import Protocol
from .contracts import ExtractionCandidateV1, Issue, Fact, Usage
from .errors import BoundaryError
from .parsing import UNITS, observe


class Provider(Protocol):
    version: str
    async def extract(self, request, passages) -> str:
        """Return strict API-02 JSON; async implementations must be cancellable.

        No tools, credentials, filesystem paths, live APIs or state mutation are
        provided here. Actual transport and pricing remain unimplemented.
        """
        ...


class TransientProviderError(Exception):
    """Explicitly retryable, read-only transient adapter failure."""


class DisabledProvider:
    version = 'actual-provider-disabled'
    async def extract(self, request, passages) -> str:
        raise BoundaryError('PROVIDER_DISABLED')


class FixtureProvider:
    """Deterministic parser for labelled synthetic sections, not model output."""
    version = 'fixture-extractor-v1'

    async def extract(self, request, passages) -> str:
        observations, unreadable, policies = observe(request, passages)
        facts = []
        missing = []
        discrepancies = []
        for field, entries in observations.items():
            if not entries:
                missing.append(Issue(field=field, reason='MISSING', citations=[]))
                continue
            for entry in entries.values():
                facts.append(Fact(
                    factId=f'fact-{len(facts) + 1}', claimId=request.claimId,
                    field=field, value=entry['value'], unit=UNITS[field],
                    citations=entry['citations'], status='unverified',
                ))
            citations = [c for entry in entries.values() for c in entry['citations']]
            if any(entry['value'] is None for entry in entries.values()):
                missing.append(Issue(field=field, reason='AMBIGUOUS', citations=citations))
            if len([e for e in entries.values() if e['value'] is not None]) > 1:
                discrepancies.append(Issue(field=field, reason='CONFLICTING', citations=citations))
        if unreadable:
            missing.append(Issue(field=None, reason='UNREADABLE', citations=unreadable))
        if not policies:
            missing.append(Issue(field=None, reason='POLICY_MISSING', citations=[]))
        referral = bool(missing or discrepancies)
        return ExtractionCandidateV1(
            schemaVersion=request.schemaVersion, contractVersion=request.contractVersion,
            operationId=request.operationId, correlationId=request.correlationId,
            claimId=request.claimId, claimVersion=request.claimVersion,
            outcome='NeedsInformation' if referral else 'ExtractedUnverified',
            facts=facts, missingInformation=missing, discrepancies=discrepancies,
            policyPassages=policies,
            explanation='REVIEW_REQUIRED' if referral else 'UNVERIFIED_CANDIDATES',
            extractorVersion=self.version, promptVersion=request.promptVersion,
            configurationVersion=request.configurationVersion, usage=Usage(),
        ).model_dump_json()
