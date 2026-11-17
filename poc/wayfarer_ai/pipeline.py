"""Bounded, read-only synthetic orchestration and independent candidate checks."""
from __future__ import annotations

import asyncio
import copy
import json
import math
import time
from pathlib import Path

from pydantic import ValidationError
from .contracts import ExtractionRequestV1, ExtractionCandidateV1, ExtractionFailureV1, SyntheticBundle, Usage
from .evidence import EvidenceBroker
from .errors import BoundaryError
from .parsing import labelled_values, observe, value_key
from .providers import FixtureProvider, TransientProviderError

CONTRACT_VERSION = 'WAYFARER-POC-SHARED-v0.1'
SCHEMA_VERSION = '1.0'
PROMPT_VERSION = 'fixture-prompt-v1'
CONFIGURATION_VERSION = 'local-fixture-v1'
EXTRACTOR_VERSION = 'fixture-extractor-v1'
PROMPT = Path(__file__).resolve().parents[1].joinpath('prompts/extraction-v1.txt').read_text()


def _pairs_without_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise BoundaryError('INVALID_SCHEMA')
        result[key] = value
    return result


def parse_json(text):
    """No duplicate keys or non-finite JSON numbers; never include raw text in errors."""
    try:
        return json.loads(text, object_pairs_hook=_pairs_without_duplicates,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, TypeError, RecursionError, UnicodeError):
        raise BoundaryError('INVALID_SCHEMA') from None


def _citation_key(citation):
    return (citation.evidenceId, citation.version, citation.digest, citation.page,
            citation.section, citation.anchor)


def _issue_key(issue):
    return (issue.field, issue.reason, frozenset(_citation_key(c) for c in issue.citations))


def validate_candidate(candidate, request: ExtractionRequestV1,
                       broker: EvidenceBroker) -> ExtractionCandidateV1:
    """Validate the API-02 projection and support in the admitted fixture grammar.

    This protects the AI seam; it is not Person 2's authoritative business
    validator and cannot establish a monetary result or approve a claim.
    """
    try:
        candidate = ExtractionCandidateV1.model_validate(
            candidate.model_dump(warnings=False) if isinstance(candidate, ExtractionCandidateV1) else candidate)
        if not isinstance(candidate, ExtractionCandidateV1):
            raise BoundaryError('INVALID_SCHEMA')
        for name in ('schemaVersion', 'contractVersion', 'operationId', 'correlationId',
                     'claimId', 'claimVersion', 'promptVersion', 'configurationVersion'):
            if getattr(candidate, name) != getattr(request, name):
                raise BoundaryError('UNAUTHORIZED_SCOPE' if name in {'claimId', 'operationId', 'correlationId'} else 'STALE_VERSION')
        if candidate.extractorVersion != EXTRACTOR_VERSION:
            raise BoundaryError('UNSUPPORTED_VERSION')
        passages = broker.retrieve(request)
        observations, unreadable, policies = observe(request, passages)
        source_policy_ids = {ref.evidenceId for ref in request.policyRefs}
        seen_ids = set()
        seen_values = {field: set() for field in request.allowedFields}
        for fact in candidate.facts:
            if fact.claimId != request.claimId or fact.field not in request.allowedFields:
                raise BoundaryError('UNAUTHORIZED_SCOPE')
            if fact.factId in seen_ids or value_key(fact.value) in seen_values[fact.field]:
                raise BoundaryError('INVALID_SCHEMA')
            seen_ids.add(fact.factId)
            seen_values[fact.field].add(value_key(fact.value))
            if not fact.citations:
                raise BoundaryError('INVALID_PROVENANCE')
            keys = [_citation_key(c) for c in fact.citations]
            if len(keys) != len(set(keys)):
                raise BoundaryError('INVALID_PROVENANCE')
            for citation in fact.citations:
                passage = broker.resolve(request, citation)
                if not passage.readable or citation.evidenceId in source_policy_ids:
                    raise BoundaryError('INVALID_PROVENANCE')
                if not any(field == fact.field and value_key(value) == value_key(fact.value)
                           for field, value in labelled_values(passage.text, request.allowedFields)):
                    raise BoundaryError('INVALID_PROVENANCE')
        # Prevent omission of a conflicting/unknown source value and preserve all
        # supporting source references in this labelled synthetic baseline.
        for field, entries in observations.items():
            if seen_values[field] != set(entries):
                raise BoundaryError('INVALID_PROVENANCE')
            for fact in (f for f in candidate.facts if f.field == field):
                expected = {_citation_key(c) for c in entries[value_key(fact.value)]['citations']}
                if {_citation_key(c) for c in fact.citations} != expected:
                    raise BoundaryError('INVALID_PROVENANCE')
        expected_missing = set()
        expected_conflicts = set()
        for field, entries in observations.items():
            keys = frozenset(_citation_key(c) for e in entries.values() for c in e['citations'])
            if not entries:
                expected_missing.add((field, 'MISSING', frozenset()))
            if any(e['value'] is None for e in entries.values()):
                expected_missing.add((field, 'AMBIGUOUS', keys))
            if len([e for e in entries.values() if e['value'] is not None]) > 1:
                expected_conflicts.add((field, 'CONFLICTING', keys))
        if unreadable:
            expected_missing.add((None, 'UNREADABLE', frozenset(_citation_key(c) for c in unreadable)))
        if not policies:
            expected_missing.add((None, 'POLICY_MISSING', frozenset()))
        for issue in candidate.missingInformation + candidate.discrepancies:
            for citation in issue.citations:
                broker.resolve(request, citation)
        if (len(candidate.missingInformation) != len(expected_missing)
                or {_issue_key(i) for i in candidate.missingInformation} != expected_missing
                or len(candidate.discrepancies) != len(expected_conflicts)
                or {_issue_key(i) for i in candidate.discrepancies} != expected_conflicts):
            raise BoundaryError('INVALID_SCHEMA')
        for citation in candidate.policyPassages:
            broker.resolve(request, citation)
        if (len(candidate.policyPassages) != len(policies)
                or {_citation_key(c) for c in candidate.policyPassages} != {_citation_key(c) for c in policies}):
            raise BoundaryError('INVALID_PROVENANCE')
        referral = bool(expected_missing or expected_conflicts)
        if candidate.outcome != ('NeedsInformation' if referral else 'ExtractedUnverified'):
            raise BoundaryError('INVALID_SCHEMA')
        if candidate.explanation != ('REVIEW_REQUIRED' if referral else 'UNVERIFIED_CANDIDATES'):
            raise BoundaryError('INVALID_SCHEMA')
        return candidate
    except ValidationError:
        raise BoundaryError('INVALID_SCHEMA') from None


def _estimate_tokens(text):
    # Explicit fixture sizing unit, not a tokenizer/provider usage measurement.
    return math.ceil(len(text.encode('utf-8')) / 4)


def _error(code, request, usage):
    blocked = code in {'PRIVACY_BLOCKED', 'POLICY_BLOCKED', 'PROVIDER_DISABLED'}
    return ExtractionFailureV1.model_validate({
        'schemaVersion': SCHEMA_VERSION, 'contractVersion': CONTRACT_VERSION,
        'operationId': request.operationId if request else None,
        'correlationId': request.correlationId if request else None,
        'claimId': request.claimId if request else None,
        'claimVersion': request.claimVersion if request else None,
        'outcome': 'PolicyBlocked' if blocked else 'Failed',
        'error': {'code': code, 'retryable': False}, 'usage': usage,
    }).model_dump(mode='json')


async def _execute(request, broker, provider, started) -> dict:
    usage = Usage().model_dump(mode='json')
    try:
        if (request.promptVersion != PROMPT_VERSION
                or request.configurationVersion != CONFIGURATION_VERSION):
            raise BoundaryError('UNSUPPORTED_VERSION')
        deadline = started + request.limits.timeoutSeconds
        page_count = sum(len(ref.pages) for ref in request.evidenceRefs + request.policyRefs + request.hrRefs)
        if page_count > request.limits.maxPages:
            raise BoundaryError('BUDGET_EXHAUSTED')
        passages = broker.retrieve(request)
        usage['pagesRead'] = page_count
        context = json.dumps([{'citation': p.citation.model_dump(mode='json'),
                               'text': p.text, 'readable': p.readable} for p in passages],
                             separators=(',', ':'))
        input_estimate = _estimate_tokens(PROMPT + request.model_dump_json() + context)
        adapter = provider if provider is not None else FixtureProvider()
        raw = None
        for attempt in range(request.limits.maxAttempts):
            if time.monotonic() >= deadline:
                raise BoundaryError('TIMEOUT')
            if usage['inputTokensEstimated'] + input_estimate > request.limits.maxInputTokens:
                raise BoundaryError('BUDGET_EXHAUSTED')
            usage['attempts'] += 1
            usage['retries'] = attempt
            usage['inputTokensEstimated'] += input_estimate
            try:
                raw = await asyncio.wait_for(adapter.extract(request.model_copy(deep=True), copy.deepcopy(passages)),
                                             timeout=deadline - time.monotonic())
                break
            except TransientProviderError:
                if attempt + 1 == request.limits.maxAttempts:
                    raise BoundaryError('TRANSIENT_PROVIDER_FAILURE') from None
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise BoundaryError('TIMEOUT')
                await asyncio.sleep(min(0.01 * (attempt + 1), remaining))
            except TimeoutError:
                raise BoundaryError('TIMEOUT') from None
        if not isinstance(raw, str):
            raise BoundaryError('INVALID_SCHEMA')
        usage['outputTokensEstimated'] = _estimate_tokens(raw)
        if usage['outputTokensEstimated'] > request.limits.maxOutputTokens:
            raise BoundaryError('BUDGET_EXHAUSTED')
        candidate = validate_candidate(parse_json(raw), request, broker)
        if time.monotonic() >= deadline:
            raise BoundaryError('TIMEOUT')
        usage['elapsedMs'] = round((time.monotonic() - started) * 1000, 3)
        return candidate.model_copy(update={'usage': Usage.model_validate(usage)}).model_dump(mode='json')
    except ValidationError:
        code = 'INVALID_SCHEMA'
    except BoundaryError as exc:
        code = exc.code
    except Exception:
        # Deliberately do not serialize or log arbitrary provider exceptions.
        code = 'PROVIDER_FAILURE'
    usage['elapsedMs'] = round((time.monotonic() - started) * 1000, 3)
    return _error(code, request, usage)


async def process_bundle_async(bundle: dict, provider=None) -> dict:
    """Local fixture envelope wrapper, distinct from the API-01 request."""
    started = time.monotonic()
    request = None
    try:
        if not isinstance(bundle, dict):
            raise BoundaryError('INVALID_SCHEMA')
        if bundle.get('dataClassification') != 'synthetic':
            raise BoundaryError('PRIVACY_BLOCKED')
        parsed = SyntheticBundle.model_validate(bundle)
        request = parsed.request
        broker = EvidenceBroker(parsed)
        return await _execute(request, broker, provider, started)
    except ValidationError:
        code = 'INVALID_SCHEMA'
    except BoundaryError as exc:
        code = exc.code
    except Exception:
        code = 'PROVIDER_FAILURE'
    usage = Usage(elapsedMs=round((time.monotonic() - started) * 1000, 3)).model_dump(mode='json')
    return _error(code, request, usage)


async def process_request_async(request, broker: EvidenceBroker, provider=None) -> dict:
    """API-01 + API-03 seam. The enabled broker admits synthetic input only.

    Production broker/transport/identity integration awaits Person 2 and gates;
    callers cannot enable it by declaring their own broker or classification.
    """
    started = time.monotonic()
    checked_request = None
    try:
        checked_request = ExtractionRequestV1.model_validate(
            request.model_dump(warnings=False) if isinstance(request, ExtractionRequestV1) else request)
        if not isinstance(broker, EvidenceBroker):
            raise BoundaryError('PRIVACY_BLOCKED')
        return await _execute(checked_request, broker, provider, started)
    except ValidationError:
        code = 'INVALID_SCHEMA'
    except BoundaryError as exc:
        code = exc.code
    except Exception:
        code = 'PROVIDER_FAILURE'
    usage = Usage(elapsedMs=round((time.monotonic() - started) * 1000, 3)).model_dump(mode='json')
    return _error(code, checked_request, usage)


def process_request(request, broker: EvidenceBroker, provider=None) -> dict:
    """Synchronous API-01/03 integration; async hosts use process_request_async."""
    return asyncio.run(process_request_async(request, broker, provider=provider))


def process_bundle(bundle: dict, provider=None) -> dict:
    """Synchronous fixture wrapper; async hosts use process_bundle_async."""
    return asyncio.run(process_bundle_async(bundle, provider=provider))
