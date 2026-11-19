"""Versioned Azure orchestration, synthetic-only, with no fixture fallback.

The model proposes directly cited values. Local checks prove coordinate/value
resolution, not natural-language truth or entitlement; Person 2 adjudicates.
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
from decimal import Decimal
import json
import re
import time
import unicodedata

from pydantic import Field, ValidationError
from typing import Annotated
from .contracts import (
    AzureUsage, AzureUnpricedUsage, Citation, ContractModel, Fact, FieldName, FIELD_UNITS, Issue,
    ExtractionRequestV1_1, ExtractionCandidateV1_1, ExtractionFailureV1_1,
    ExtractionRequestV1_2, ExtractionCandidateV1_2, ExtractionFailureV1_2,
    ExtractionRequestV1_3, ExtractionCandidateV1_3, ExtractionFailureV1_3,
    SyntheticBundleV1_1, validate_bundle, validate_request,
)
from .evidence import EvidenceBroker
from .admission import PermittedEvidenceBroker
from .errors import BoundaryError
from .pipeline import parse_json, _citation_key, _issue_key


class _ModelFact(ContractModel):
    field: FieldName
    value: Annotated[str, Field(max_length=120)] | int | None
    citations: Annotated[list[Citation], Field(max_length=100)]


class _ModelContent(ContractModel):
    facts: Annotated[list[_ModelFact], Field(max_length=200)]


def _supported(value, text):
    if value is None:
        return True  # Null never supplies an authoritative calculation input.
    normalized = unicodedata.normalize('NFKC', text)
    token = unicodedata.normalize('NFKC', str(value))
    if isinstance(value, str):
        # A sentence-ending period is punctuation; a dot followed by another
        # identifier character is part of a longer value and cannot ground it.
        pattern = r'(?<![A-Za-z0-9_.-])' + re.escape(token) + r'(?![A-Za-z0-9_-]|\.[A-Za-z0-9])'
    else:
        pattern = r'(?<![0-9.])' + re.escape(token) + r'(?![0-9.])'
    return re.search(pattern, normalized) is not None


def _policies(request, passages):
    allowed = {ref.evidenceId for ref in request.policyRefs}
    keywords = set(request.allowedFields)
    keywords.update(re.sub(r'([a-z])([A-Z])', r'\1 \2', field).lower() for field in request.allowedFields)
    return [p.citation for p in passages if p.readable and p.citation.evidenceId in allowed
            and any(keyword.casefold() in p.text.casefold() for keyword in keywords)]


def _issues(request, facts, passages):
    missing, conflicts = [], []
    for field in request.allowedFields:
        selected = [f for f in facts if f.field == field]
        citations = list({_citation_key(c): c for f in selected for c in f.citations}.values())
        if not selected:
            missing.append(Issue(field=field, reason='MISSING', citations=[]))
        if any(f.value is None for f in selected):
            missing.append(Issue(field=field, reason='AMBIGUOUS', citations=citations))
        if len({json.dumps(f.value) for f in selected if f.value is not None}) > 1:
            conflicts.append(Issue(field=field, reason='CONFLICTING', citations=citations))
    policy_ids = {ref.evidenceId for ref in request.policyRefs}
    unreadable = [p.citation for p in passages if not p.readable and p.citation.evidenceId not in policy_ids]
    if unreadable:
        missing.append(Issue(field=None, reason='UNREADABLE', citations=unreadable))
    policies = _policies(request, passages)
    if not policies:
        missing.append(Issue(field=None, reason='POLICY_MISSING', citations=[]))
    return missing, conflicts, policies


def validate_azure_candidate(candidate, request, broker):
    """Validate V1.1 source coordinates/literal support, never monetary truth."""
    try:
        request = validate_request(request)
        if not isinstance(request, ExtractionRequestV1_1):
            raise BoundaryError('UNSUPPORTED_VERSION')
        candidate_model = (ExtractionCandidateV1_3 if isinstance(request, ExtractionRequestV1_3) else
                           ExtractionCandidateV1_2 if isinstance(request, ExtractionRequestV1_2) else ExtractionCandidateV1_1)
        candidate = candidate_model.model_validate(
            candidate.model_dump(warnings=False) if isinstance(candidate, ExtractionCandidateV1_1) else candidate)
        for name in ('schemaVersion', 'operationId', 'correlationId', 'claimId', 'claimVersion',
                     'contractVersion', 'promptVersion', 'configurationVersion'):
            if getattr(candidate, name) != getattr(request, name):
                raise BoundaryError('UNAUTHORIZED_SCOPE')
        if isinstance(request, ExtractionRequestV1_3) and candidate.processingContextRef != request.processingContextRef:
            raise BoundaryError('UNAUTHORIZED_SCOPE')
        if candidate.extractorVersion != 'azure-extractor-v1':
            raise BoundaryError('UNSUPPORTED_VERSION')
        passages = broker.retrieve(request)
        policy_ids = {ref.evidenceId for ref in request.policyRefs}
        seen = set()
        for fact in candidate.facts:
            if fact.field not in request.allowedFields or fact.claimId != request.claimId:
                raise BoundaryError('UNAUTHORIZED_SCOPE')
            key = (fact.field, json.dumps(fact.value))
            if key in seen or not fact.citations:
                raise BoundaryError('INVALID_SCHEMA')
            seen.add(key)
            citation_keys = [_citation_key(c) for c in fact.citations]
            if len(citation_keys) != len(set(citation_keys)):
                raise BoundaryError('INVALID_PROVENANCE')
            for citation in fact.citations:
                passage = broker.resolve(request, citation)
                if not passage.readable or citation.evidenceId in policy_ids or not _supported(fact.value, passage.text):
                    raise BoundaryError('INVALID_PROVENANCE')
        missing, conflicts, policies = _issues(request, candidate.facts, passages)
        for actual, expected in [(candidate.missingInformation, missing), (candidate.discrepancies, conflicts)]:
            if len(actual) != len(expected) or {_issue_key(i) for i in actual} != {_issue_key(i) for i in expected}:
                raise BoundaryError('INVALID_SCHEMA')
        if (len(candidate.policyPassages) != len(policies)
                or {_citation_key(c) for c in candidate.policyPassages} != {_citation_key(c) for c in policies}):
            raise BoundaryError('INVALID_PROVENANCE')
        referral = bool(missing or conflicts)
        if (candidate.outcome != ('NeedsInformation' if referral else 'ExtractedUnverified')
                or candidate.explanation != ('REVIEW_REQUIRED' if referral else 'UNVERIFIED_CANDIDATES')):
            raise BoundaryError('INVALID_SCHEMA')
        return candidate
    except ValidationError:
        raise BoundaryError('INVALID_SCHEMA') from None


def _assemble(content, request, broker, usage):
    try:
        parsed = _ModelContent.model_validate(parse_json(content))
        grouped = {}
        for item in parsed.facts:
            if item.value is None and not item.citations:
                # No source supports this unknown: represent absence as a
                # MISSING issue, never manufacture an uncited fact or a zero.
                continue
            key = (item.field, json.dumps(item.value))
            if key not in grouped:
                grouped[key] = Fact(factId=f'fact-{len(grouped) + 1}', claimId=request.claimId,
                                    field=item.field, value=item.value, unit=FIELD_UNITS[item.field], citations=[])
            known = {_citation_key(c) for c in grouped[key].citations}
            grouped[key].citations.extend(c for c in item.citations if _citation_key(c) not in known)
        facts = list(grouped.values())
        missing, conflicts, policies = _issues(request, facts, broker.retrieve(request))
        referral = bool(missing or conflicts)
        candidate_model = (ExtractionCandidateV1_3 if isinstance(request, ExtractionRequestV1_3) else
                           ExtractionCandidateV1_2 if isinstance(request, ExtractionRequestV1_2) else ExtractionCandidateV1_1)
        context = {'processingContextRef': request.processingContextRef} if isinstance(request, ExtractionRequestV1_3) else {}
        result = candidate_model(
            operationId=request.operationId, correlationId=request.correlationId,
            claimId=request.claimId, claimVersion=request.claimVersion,
            facts=facts, missingInformation=missing, discrepancies=conflicts,
            policyPassages=policies, outcome='NeedsInformation' if referral else 'ExtractedUnverified',
            explanation='REVIEW_REQUIRED' if referral else 'UNVERIFIED_CANDIDATES',
            extractorVersion='azure-extractor-v1', usage=usage, **context,
        )
        return validate_azure_candidate(result, request, broker)
    except ValidationError:
        raise BoundaryError('INVALID_SCHEMA') from None


def _failure(code, request, usage, started):
    usage['elapsedMs'] = round((time.monotonic() - started) * 1000, 3)
    unpriced = isinstance(request, ExtractionRequestV1_2) or usage.get('spendPolicy') == 'user_approved_unpriced'
    permitted = isinstance(request, ExtractionRequestV1_3)
    failure_model = ExtractionFailureV1_3 if permitted else ExtractionFailureV1_2 if unpriced else ExtractionFailureV1_1
    usage_model = AzureUnpricedUsage if unpriced else AzureUsage
    context = {'processingContextRef': request.processingContextRef} if permitted else {}
    return failure_model(
        operationId=request.operationId if request else None,
        correlationId=request.correlationId if request else None,
        claimId=request.claimId if request else None,
        claimVersion=request.claimVersion if request else None,
        outcome='PolicyBlocked' if code in {'PRIVACY_BLOCKED', 'POLICY_BLOCKED', 'PROVIDER_DISABLED'} else 'Failed',
        error={'code': code, 'retryable': False}, usage=usage_model.model_validate(usage), **context,
    ).model_dump(mode='json')


async def _execute(request, broker, provider, started):
    from .azure_provider import AzureRetryableError, reserve_attempt, input_token_reservation
    unpriced = isinstance(request, ExtractionRequestV1_2)
    usage_model = AzureUnpricedUsage if unpriced else AzureUsage
    usage = usage_model().model_dump(mode='json')
    try:
        if provider is None or not provider.allow_external:
            raise BoundaryError('PROVIDER_DISABLED')
        if isinstance(request, ExtractionRequestV1_3):
            if type(broker) is not PermittedEvidenceBroker:
                raise BoundaryError('PRIVACY_BLOCKED')
            fingerprint = hashlib.sha256((provider.config.endpoint + '|' + provider.config.chatDeployment).encode()).hexdigest()
            broker.authorize_processing(fingerprint)
        price = provider.config.tokenPriceCeilingUsdPerMillion
        if unpriced:
            if not getattr(provider, 'allow_unpriced', False):
                raise BoundaryError('PROVIDER_DISABLED')
            budget = None
        else:
            if price is None or not price.is_finite() or price <= 0 or not provider.config.pricingReference:
                raise BoundaryError('PROVIDER_DISABLED')
            budget = Decimal(request.limits.maxCostUsd)
            if budget <= 0:
                raise BoundaryError('BUDGET_EXHAUSTED')
        passages = broker.retrieve(request)
        usage['pagesRead'] = sum(len(r.pages) for r in request.evidenceRefs + request.policyRefs + request.hrRefs)
        payload = provider.request_payload(request.model_copy(deep=True), copy.deepcopy(passages), request.limits.maxOutputTokens)
        # Conservative local reservation, NOT exact provider tokenization. Count
        # full UTF-8 payload bytes plus framing allowance; reserve a second full
        # input for possible separately billed cache writes at the supplied ceiling.
        if unpriced:
            input_reservation, per_attempt = input_token_reservation(payload), None
        else:
            input_reservation, per_attempt = reserve_attempt(payload, request.limits.maxOutputTokens, price)
        deadline = started + request.limits.timeoutSeconds
        reserved = Decimal('0')
        reply = None
        for attempt in range(request.limits.maxAttempts):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise BoundaryError('TIMEOUT')
            if ((not unpriced and reserved + per_attempt > budget)
                    or usage['inputTokensEstimated'] + input_reservation > request.limits.maxInputTokens):
                raise BoundaryError('BUDGET_EXHAUSTED')
            if not unpriced:
                reserved += per_attempt
            usage.update(attempts=attempt + 1, retries=attempt, externalCalls=attempt + 1,
                         reservedCostUsd=None if unpriced else format(reserved, 'f'),
                         inputTokensEstimated=usage['inputTokensEstimated'] + input_reservation)
            # Reject unrepresentable accounting before transport. A later
            # schema/provenance failure must retain the observed call/usage.
            usage_model.model_validate(usage)
            try:
                if isinstance(request, ExtractionRequestV1_3):
                    broker.authorize_processing(fingerprint)
                reply = await asyncio.wait_for(provider.complete(
                    request.model_copy(deep=True), copy.deepcopy(passages),
                    max_output_tokens=request.limits.maxOutputTokens, timeout_seconds=remaining), timeout=remaining)
                break
            except AzureRetryableError as exc:
                usage['billingUnknown'] = True
                if attempt + 1 == request.limits.maxAttempts:
                    raise BoundaryError('TRANSIENT_PROVIDER_FAILURE') from None
                delay = max(0.05 * (2 ** attempt), exc.retry_after_seconds)
                if delay >= deadline - time.monotonic():
                    raise BoundaryError('TIMEOUT') from None
                await asyncio.sleep(delay)
            except TimeoutError:
                usage['billingUnknown'] = True
                raise BoundaryError('TIMEOUT') from None
            except Exception:
                observed = getattr(provider, 'last_usage', None)
                if isinstance(observed, dict) and usage['attempts'] == 1:
                    for source, target in [('inputTokens', 'modelInputTokens'), ('outputTokens', 'modelOutputTokens')]:
                        count = observed.get(source)
                        if type(count) is int and count >= 0:
                            usage[target] = count
                    usage['billingUnknown'] = any(usage[key] is None for key in ['modelInputTokens', 'modelOutputTokens'])
                else:
                    usage['billingUnknown'] = True
                raise
        if reply is None:
            raise BoundaryError('PROVIDER_FAILURE')
        usage['outputTokensEstimated'] = (len(reply.content.encode('utf-8')) + 3) // 4
        known = reply.inputTokens is not None and reply.outputTokens is not None
        if not known:
            usage['billingUnknown'] = True
        if usage['attempts'] == 1 or not usage['billingUnknown']:
            usage['modelInputTokens'] = reply.inputTokens
            usage['modelOutputTokens'] = reply.outputTokens
        if ((reply.inputTokens is not None and reply.inputTokens > input_reservation)
                or (reply.outputTokens is not None and reply.outputTokens > request.limits.maxOutputTokens)):
            raise BoundaryError('BUDGET_EXHAUSTED')
        if reply.cacheWriteTokens is not None and reply.cacheWriteTokens > input_reservation:
            usage['billingUnknown'] = True
            raise BoundaryError('BUDGET_EXHAUSTED')
        candidate = _assemble(reply.content, request, broker, usage_model.model_validate(usage))
        if time.monotonic() >= deadline:
            raise BoundaryError('TIMEOUT')
        if isinstance(request, ExtractionRequestV1_3):
            broker.authorize_processing(fingerprint)
        usage['elapsedMs'] = round((time.monotonic() - started) * 1000, 3)
        return candidate.model_copy(update={'usage': usage_model.model_validate(usage)}).model_dump(mode='json')
    except ValidationError:
        code = 'INVALID_SCHEMA'
    except BoundaryError as exc:
        code = exc.code
    except Exception:
        code = 'PROVIDER_FAILURE'
    return _failure(code, request, usage, started)


async def process_azure_bundle_async(bundle, provider=None):
    started = time.monotonic()
    request = None
    try:
        if not isinstance(bundle, dict):
            raise BoundaryError('INVALID_SCHEMA')
        if bundle.get('dataClassification') != 'synthetic':
            raise BoundaryError('PRIVACY_BLOCKED')
        parsed = validate_bundle(bundle)
        if not isinstance(parsed, SyntheticBundleV1_1):
            raise BoundaryError('UNSUPPORTED_VERSION')
        request = parsed.request
        return await _execute(request, EvidenceBroker(parsed), provider, started)
    except ValidationError:
        code = 'INVALID_SCHEMA'
    except BoundaryError as exc:
        code = exc.code
    except Exception:
        code = 'PROVIDER_FAILURE'
    usage_model = AzureUnpricedUsage if isinstance(request, ExtractionRequestV1_2) else AzureUsage
    return _failure(code, request, usage_model().model_dump(mode='json'), started)


async def process_azure_request_async(request, broker, provider=None):
    started = time.monotonic()
    checked = None
    try:
        checked = validate_request(request)
        if not isinstance(checked, ExtractionRequestV1_1):
            raise BoundaryError('UNSUPPORTED_VERSION')
        if isinstance(checked, ExtractionRequestV1_3):
            if type(broker) is not PermittedEvidenceBroker:
                raise BoundaryError('PRIVACY_BLOCKED')
        elif not isinstance(broker, EvidenceBroker):
            raise BoundaryError('PRIVACY_BLOCKED')
        return await _execute(checked, broker, provider, started)
    except ValidationError:
        code = 'INVALID_SCHEMA'
    except BoundaryError as exc:
        code = exc.code
    except Exception:
        code = 'PROVIDER_FAILURE'
    usage_model = AzureUnpricedUsage if isinstance(checked, ExtractionRequestV1_2) else AzureUsage
    return _failure(code, checked, usage_model().model_dump(mode='json'), started)


def process_azure_bundle(bundle, provider=None):
    return asyncio.run(process_azure_bundle_async(bundle, provider))


def process_azure_request(request, broker, provider=None):
    return asyncio.run(process_azure_request_async(request, broker, provider))
