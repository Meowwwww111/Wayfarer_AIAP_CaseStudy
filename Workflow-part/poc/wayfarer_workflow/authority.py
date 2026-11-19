"""Server-owned fictional pack custody and independent candidate admission.

Classification strings, input fingerprints and model approval flags never confer
authority. The host creates PackAuthority from its label-free pack loader; the
returned context is a copy of that trusted snapshot, not candidate metadata.
"""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from pathlib import PurePosixPath
import re

from pydantic import ValidationError

from .rules import calculate_batch
from .runner import INPUT_FIELDS, MODEL_FIELDS
from .store import WorkflowError, canonical, fingerprint


_BATCH_FIELDS = frozenset({'schema_version', 'run_id', 'classification', 'measurement_kind',
    'extractor', 'source_sha256', 'code_sha256', 'provider_configuration_sha256',
    'expected_labels_used', 'policy', 'inputs', 'claims', 'usage', 'limits', 'context'})
_RESULT_FIELDS = frozenset({'claim_id', 'tour_code', 'status', 'claimed_amount',
    'calculated_amount', 'delta', 'line_items', 'reasons', 'citations',
    'input_fingerprint', 'superseded_by', 'policy_version', 'daily_rate'})
_CITATION_FIELDS = frozenset({'field', 'document', 'page', 'quote'})
_SOURCE_FIELDS = ('tour_code', 'tour_leader_id', 'days', 'region', 'hr_status', 'replaces_claim_id')
_DIGEST = re.compile(r'[a-f0-9]{64}\Z')
_CODE = re.compile(r'[A-Z][A-Z0-9_]{1,63}\Z')


def _same(left, right):
    """Canonical comparison keeps booleans distinct from integer values."""
    return canonical(left) == canonical(right)


def _citations(claim, source):
    citations = claim.get('citations')
    if type(citations) is not list or not citations:
        raise WorkflowError('INVALID_CITATION')
    for citation in citations:
        if type(citation) is not dict or set(citation) != _CITATION_FIELDS:
            raise WorkflowError('INVALID_CITATION')
        field, document, page, quote = (citation[k] for k in ('field', 'document', 'page', 'quote'))
        if (type(field) is not str or field not in INPUT_FIELDS or type(document) is not str
                or type(quote) is not str or not quote.strip() or len(quote) > 10000):
            raise WorkflowError('INVALID_CITATION')
        if page is None:
            if not any(_same(citation, item) for item in source.get('citations', [])):
                raise WorkflowError('INVALID_CITATION')
            continue
        parts = PurePosixPath(document).parts
        if (type(page) is not int or page < 1 or '\\' in document or ':' in document
                or len(parts) < 3 or parts[:2] != ('claims', claim['claim_id'])
                or any(part in ('.', '..') for part in parts)):
            raise WorkflowError('INVALID_CITATION')
        if not any(section.get('document') == document and section.get('page') == page
                   and quote in section.get('text', '') for section in source.get('sections', [])):
            raise WorkflowError('INVALID_CITATION')
    return deepcopy(citations)


def _validated_input(claim, source):
    if type(claim) is not dict or set(claim) - INPUT_FIELDS:
        raise WorkflowError('INVALID_INPUT')
    if claim.get('claim_id') != source['claim_id']:
        raise WorkflowError('SOURCE_MISMATCH')
    if type(claim.get('input_fingerprint')) is not str or not _DIGEST.fullmatch(claim['input_fingerprint']):
        raise WorkflowError('INVALID_INPUT')
    for field in _SOURCE_FIELDS:
        if not _same(claim.get(field), source.get(field)):
            raise WorkflowError('SOURCE_MISMATCH')
    if 'sections' in claim and not _same(claim['sections'], source.get('sections')):
        raise WorkflowError('SOURCE_MISMATCH')
    issues = claim.get('issues')
    if type(issues) is not list or any(type(code) is not str or not _CODE.fullmatch(code) for code in issues):
        raise WorkflowError('INVALID_INPUT')
    if not set(source.get('issues', [])).issubset(issues):
        raise WorkflowError('MISSING_SOURCE_ISSUES')
    citations = _citations(claim, source)
    from .azure import _required_ops_fields, _supported
    sections = source.get('sections', [])
    required_ops, unknown_ops = _required_ops_fields({str(index): section for index, section in enumerate(sections)})
    required_ops.update(field for field in ('ops_status', 'ops_daily_rate', 'ops_total')
                        if source.get(field) is not None)
    if ((unknown_ops or any(claim.get(field) is None for field in required_ops))
            and 'AI_UNRESOLVED_OPS_AMENDMENT' not in issues):
        raise WorkflowError('MISSING_SOURCE_ISSUES')
    for field in MODEL_FIELDS:
        value = claim.get(field)
        if value is None:
            continue
        supporting = [citation for citation in citations if citation['field'] == field]
        if not supporting:
            raise WorkflowError('INVALID_CITATION')
        # An AI observation may improve the narrow PDF parser. Recheck its exact
        # source semantics here, regardless of which extractor supplied it.
        for citation in supporting:
            if (_same(value, source.get(field))
                    and any(_same(citation, item) for item in source.get('citations', []))):
                # The loader observed this value at these exact coordinates.
                # This source fact is independent of model and checked answers.
                continue
            supported = False
            for section in sections:
                if (section.get('document') != citation['document']
                        or section.get('page') != citation['page']
                        or citation['quote'] not in section.get('text', '')):
                    continue
                try:
                    supported = _same(_supported(field, value, section, citation['quote']), value)
                except (ValueError, TypeError, KeyError, ArithmeticError):
                    pass
                if supported:
                    break
            if not supported:
                raise WorkflowError('UNSUPPORTED_VALUE')
    result = deepcopy({key: value for key, value in claim.items() if key != 'sections'})
    result['citations'] = citations
    return result


class PackAuthority:
    """Immutable server custody of one trusted fictional, label-free pack."""
    def __init__(self, trusted_pack):
        try:
            pack = deepcopy(trusted_pack)
            metadata = pack['metadata']
            if (metadata.get('classification') != 'fictional_benchmark'
                    or metadata.get('labels_loaded') is not False):
                raise WorkflowError('FICTIONAL_ONLY')
            source_digest = metadata['source_sha256']
            if type(source_digest) is not str or not _DIGEST.fullmatch(source_digest):
                raise WorkflowError('INVALID_SOURCE')
            claims = pack['claims']
            if (type(claims) is not list or not claims
                    or any(type(claim) is not dict or set(claim) - INPUT_FIELDS for claim in claims)
                    or len({claim['claim_id'] for claim in claims}) != len(claims)):
                raise WorkflowError('INVALID_SOURCE')
            self._sources = {claim['claim_id']: claim for claim in claims}
            self._source_digest = source_digest
            policy = pack['policy']
            if type(policy) is not dict or not policy.get('version'):
                raise WorkflowError('INVALID_SOURCE')
            hr_statuses = {}
            for claim in claims:
                leader, status = claim.get('tour_leader_id'), claim.get('hr_status')
                if leader is None:
                    continue
                if leader in hr_statuses and hr_statuses[leader] != status:
                    raise WorkflowError('INVALID_SOURCE')
                hr_statuses[leader] = status
            self._context = {
                'policy': policy, 'policy_version': policy['version'], 'policy_digest': fingerprint(policy),
                'policy_approved': True, 'hr_version': 'pack-hr-v1',
                'hr_digest': fingerprint(hr_statuses), 'hr_statuses': hr_statuses,
                'evidence_version': source_digest, 'currency': 'SGD', 'rounding': 'exact_cents',
                'classification': 'fictional_benchmark', 'applicability': 'pack_bound'}
            canonical(self._context)
        except WorkflowError:
            raise
        except (KeyError, TypeError, ValueError, AttributeError):
            raise WorkflowError('INVALID_SOURCE') from None

    def context(self):
        return deepcopy(self._context)

    def admit(self, batch):
        """Validate issued inputs and supplied results, then return canonical copies.

        Older saved predictions need no new code hash or context envelope: the
        server-owned source hash, source facts and recalculation bind them.
        """
        try:
            if type(batch) is not dict or set(batch) - _BATCH_FIELDS:
                raise WorkflowError('INVALID_BATCH')
            if (batch.get('classification') != 'fictional_benchmark'
                    or batch.get('expected_labels_used') is not False):
                raise WorkflowError('FICTIONAL_ONLY')
            if (batch.get('schema_version') != 'wayfarer-workflow-v1'
                    or type(batch.get('run_id')) is not str
                    or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', batch['run_id'])):
                raise WorkflowError('INVALID_BATCH')
            if batch.get('source_sha256') != self._source_digest:
                raise WorkflowError('SOURCE_MISMATCH')
            if not _same(batch.get('policy'), self._context['policy']):
                raise WorkflowError('POLICY_MISMATCH')
            if 'context' in batch and not _same(batch['context'], self._context):
                raise WorkflowError('STALE_CONTEXT')
            inputs, results = batch.get('inputs'), batch.get('claims')
            if (type(inputs) is not list or not 1 <= len(inputs) <= 1000
                    or type(results) is not list or len(inputs) != len(results)
                    or any(type(item) is not dict or set(item) - _RESULT_FIELDS for item in results)
                    or any(type(item) is not dict for item in inputs)
                    or len({item.get('claim_id') for item in inputs}) != len(inputs)):
                raise WorkflowError('INVALID_BATCH')
            provided = {}
            for claim in inputs:
                source = self._sources.get(claim.get('claim_id'))
                if source is None:
                    raise WorkflowError('SOURCE_MISMATCH')
                provided[claim['claim_id']] = _validated_input(claim, source)
            # Reconciliation authority includes every known claim for a tour.
            # A caller cannot hide a duplicate, predecessor or replacement peer
            # to make a standalone claim appear payable.
            tours = {self._sources[claim_id].get('tour_code') for claim_id in provided}
            tours = {tour for tour in tours if type(tour) is str and tour}
            if any(source.get('tour_code') in tours and claim_id not in provided
                   for claim_id, source in self._sources.items()):
                raise WorkflowError('INCOMPLETE_CLAIM_FAMILY')
            # Pack order, rather than IDs or caller order, establishes which
            # explicit correction precedes another. Result arrays are compared
            # by identity because their presentation order carries no authority.
            checked = [provided[claim_id] for claim_id in self._sources if claim_id in provided]
            recalculated = calculate_batch(checked, self._context['policy'])
            provided_results = {claim.get('claim_id'): claim for claim in results}
            if (len(provided_results) != len(results) or set(provided_results) != set(provided)
                    or not _same({claim['claim_id']: claim for claim in recalculated}, provided_results)):
                raise WorkflowError('RESULT_MISMATCH')
            # Caller fingerprints are diagnostic material only. Canonicalization
            # computes fresh ones after all authoritative checks have passed.
            for claim in checked:
                claim['input_fingerprint'] = fingerprint({k: v for k, v in claim.items() if k != 'input_fingerprint'})
            result = deepcopy(batch)
            result.update(inputs=checked, claims=calculate_batch(checked, self._context['policy']),
                          policy=deepcopy(self._context['policy']), context=self.context())
            canonical(result)
            return result
        except WorkflowError:
            raise
        except (TypeError, KeyError, ValueError, AttributeError):
            raise WorkflowError('INVALID_BATCH') from None


def validate_api_candidate(candidate, request, broker, source, policy, source_versions):
    """Reuse API 1.0–1.3 checks, then bind facts to trusted normalized context.

    ``source_versions`` contains the current authority context plus ``request``:
    the authoritative current ExtractionRequest, revalidated with the shared
    contract. This prevents a self-consistent stale request/broker/candidate trio.
    The host, not an HTTP/model body, supplies source, policy and source_versions.
    """
    from poc.wayfarer_ai.contracts import ExtractionRequestV1, validate_request
    from poc.wayfarer_ai.pipeline import validate_candidate
    from poc.wayfarer_ai.azure_pipeline import validate_azure_candidate
    from poc.wayfarer_ai.errors import BoundaryError

    try:
        request = validate_request(request)
        current = validate_request(source_versions['request'])
        if not _same(request.model_dump(mode='json'), current.model_dump(mode='json')):
            raise WorkflowError('STALE_CONTEXT')
        if (source_versions.get('classification') != 'fictional_benchmark'
                or source_versions.get('policy_approved') is not True
                or source_versions.get('currency') != 'SGD'
                or source_versions.get('policy_version') != policy.get('version')
                or source_versions.get('policy_digest') != fingerprint(policy)
                or not _same(source_versions.get('policy'), policy)
                or source_versions.get('rounding') != 'exact_cents'
                or source_versions.get('applicability') != 'pack_bound'
                or not source_versions.get('hr_version') or not source_versions.get('hr_digest')
                or not source_versions.get('evidence_version')):
            raise WorkflowError('STALE_CONTEXT')
        if source.get('claim_id') != request.claimId:
            raise WorkflowError('SOURCE_MISMATCH')
        statuses = source_versions.get('hr_statuses')
        if (type(statuses) is not dict or fingerprint(statuses) != source_versions['hr_digest']
                or not _same(statuses.get(source.get('tour_leader_id')), source.get('hr_status'))):
            raise WorkflowError('SOURCE_MISMATCH')
        checked = (validate_candidate(candidate, request, broker) if type(request) is ExtractionRequestV1
                   else validate_azure_candidate(candidate, request, broker))
        result = deepcopy({key: value for key, value in source.items() if key != 'sections'})
        if set(result) - INPUT_FIELDS:
            raise WorkflowError('INVALID_INPUT')
        facts = {}
        for fact in checked.facts:
            facts.setdefault(fact.field, []).append(fact.value)
        for field, target in [('leaderRef', 'tour_leader_id'), ('tourRef', 'tour_code'), ('staffStatus', 'hr_status')]:
            values = facts.get(field, [])
            if len(values) == 1 and values[0] is not None and not _same(values[0], source.get(target)):
                raise WorkflowError('SOURCE_MISMATCH')
        issues = list(result.get('issues', []))
        for field, target in [('claimedAmount', 'claimed_amount'), ('scheduledDeparture', 'scheduled_departure'),
                              ('passengerCount', 'rooming_guests')]:
            values = facts.get(field, [])
            value = values[0] if len(values) == 1 else None
            if value is not None and field == 'scheduledDeparture':
                timestamp = datetime.fromisoformat(value)
                if timestamp.second or timestamp.microsecond:
                    raise WorkflowError('UNSUPPORTED_VALUE')
                value = timestamp.strftime('%H:%M')
            if value is not None and field == 'claimedAmount':
                if Decimal(value).as_tuple().exponent < -2:
                    raise WorkflowError('UNSUPPORTED_VALUE')
                value = format(Decimal(value), '.2f')
            if value is not None and not _same(value, source.get(target)):
                raise WorkflowError('UNSUPPORTED_VALUE')
            result[target] = value
            if value is None:
                issues.append('API_MISSING_' + target.upper())
        currencies = facts.get('currency', [])
        if currencies != ['SGD']:
            raise WorkflowError('UNSUPPORTED_CURRENCY')
        for issue in checked.missingInformation + checked.discrepancies:
            issues.append('API_' + issue.reason)
        result['issues'] = sorted(set(issues))
        result['input_fingerprint'] = fingerprint({k: v for k, v in result.items() if k != 'input_fingerprint'})
        return result
    except (WorkflowError, BoundaryError):
        raise
    except ValidationError:
        raise WorkflowError('INVALID_API_CANDIDATE') from None
    except (KeyError, TypeError, ValueError, AttributeError, ArithmeticError):
        raise WorkflowError('INVALID_API_CANDIDATE') from None
