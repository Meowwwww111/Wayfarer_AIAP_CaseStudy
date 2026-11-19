"""Label-free orchestration: input references and evidence never include answers."""
from copy import deepcopy
import hashlib
from pathlib import Path
import re

from .rules import calculate_batch
from .store import canonical, fingerprint


INPUT_FIELDS = frozenset({'claim_id', 'tour_code', 'tour_leader_id', 'days', 'region', 'hr_status',
    'scheduled_departure', 'rooming_guests', 'claimed_amount', 'ops_status', 'ops_daily_rate',
    'ops_total', 'replaces_claim_id', 'issues', 'citations', 'input_fingerprint', 'sections'})
MODEL_FIELDS = ('scheduled_departure', 'rooming_guests', 'claimed_amount', 'ops_status',
                'ops_daily_rate', 'ops_total')


def _candidate_citations(source, candidate):
    """Independently resolve model coordinates against the issued safe sections."""
    citations = candidate.get('citations')
    issues = candidate.get('issues', [])
    if (not isinstance(citations, list) or not isinstance(issues, list)
            or any(not isinstance(code, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{1,63}', code) for code in issues)):
        raise ValueError('INVALID_MODEL_CANDIDATE')
    retained = [deepcopy(c) for c in source.get('citations', []) if c.get('field') not in MODEL_FIELDS]
    model_citations = []
    for citation in citations:
        if not isinstance(citation, dict):
            raise ValueError('INVALID_MODEL_CITATION')
        if citation.get('field') not in MODEL_FIELDS:
            if citation not in source.get('citations', []):
                raise ValueError('INVALID_MODEL_CITATION')
            continue
        quote = citation.get('quote')
        if (not isinstance(quote, str) or not quote.strip() or len(quote) > 10000
                or re.search(r'\b[XZ][0-9]{7}[A-Z]\b', quote, re.I)
                or not any(citation.get('document') == s.get('document') and citation.get('page') == s.get('page')
                           and quote in s.get('text', '') for s in source.get('sections', []))):
            raise ValueError('INVALID_MODEL_CITATION')
        model_citations.append({k: citation[k] for k in ('field', 'document', 'page', 'quote')})
    for field in MODEL_FIELDS:
        if candidate.get(field) is not None and not any(c['field'] == field for c in model_citations):
            raise ValueError('MISSING_MODEL_CITATION')
    return retained + model_citations


def build_batch(pack, *, extractor=None, progress=None):
    code_paths = sorted(Path(__file__).parent.glob('*.py'))
    code_digest = hashlib.sha256(b''.join(p.read_bytes() for p in code_paths)).hexdigest()
    metadata = pack['metadata']
    if metadata.get('classification') != 'fictional_benchmark':
        raise ValueError('FICTIONAL_ONLY')
    inputs = []
    for index, original in enumerate(pack['claims'], 1):
        claim = deepcopy({k: v for k, v in original.items() if k in INPUT_FIELDS})
        if re.search(r'\b[XZ][0-9]{7}[A-Z]\b', canonical(claim), re.I):
            raise ValueError('UNSAFE_PROJECTION')
        if extractor is not None:
            try:
                candidate = extractor.extract(deepcopy(claim)) if hasattr(extractor, 'extract') else extractor(deepcopy(claim))
                if not isinstance(candidate, dict) or candidate.get('claim_id') != claim['claim_id']:
                    raise ValueError('INVALID_MODEL_CANDIDATE')
                citations = _candidate_citations(claim, candidate)
                # Assignment/HR identity stays in code; model authority is limited
                # to the explicitly cited PDF fields and its failure information.
                for field in MODEL_FIELDS:
                    claim[field] = candidate.get(field)
                model_issues = candidate.get('issues', [])
                if claim.get('replaces_claim_id') is not None:
                    # A replacement note can omit the old C-ID. The pack adapter
                    # resolves it by exact tour and explicit replacement text.
                    model_issues = [code for code in model_issues if code != 'AI_UNRESOLVED_REPLACEMENT']
                claim['issues'] = sorted(set(claim.get('issues', []) + model_issues))
                claim['citations'] = citations
            except Exception:
                for field in MODEL_FIELDS:
                    claim[field] = None
                claim['issues'] = ['MODEL_EXTRACTION_FAILED']
        claim.pop('sections', None)
        claim['input_fingerprint'] = fingerprint({k: v for k, v in claim.items() if k != 'input_fingerprint'})
        inputs.append(claim)
        if progress is not None:
            progress(index, len(pack['claims']), claim['claim_id'])
    mode = 'azure' if extractor is not None else 'deterministic-pdf'
    usage = deepcopy(getattr(extractor, 'usage', {'external_calls': 0}))
    source = metadata.get('source_sha256') or fingerprint(metadata)
    return {
        'schema_version': 'wayfarer-workflow-v1', 'run_id': f'{mode}-{source[:16]}',
        'classification': 'fictional_benchmark', 'measurement_kind': 'Exposed fictional development benchmark',
        'extractor': getattr(extractor, 'version', mode + '-v1'), 'source_sha256': source, 'code_sha256': code_digest,
        'provider_configuration_sha256': getattr(extractor, 'configuration_fingerprint', None),
        'expected_labels_used': False, 'policy': deepcopy(pack['policy']), 'inputs': inputs,
        'claims': calculate_batch(inputs, pack['policy']), 'usage': usage,
        'limits': ['Fictional pack; no client acceptance or production accuracy established.',
                   'Demo roles are not production identity.', 'Spreadsheet is not Accounting import certified.'],
    }
