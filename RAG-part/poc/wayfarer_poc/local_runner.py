"""Bounded offline fixture executors. These are not AI models or accuracy claims.

Executors receive trusted source facts, never expected labels. The current
fixture deliberately drops a large-group field; the candidate preserves it.
That controlled difference makes comparisons reproducible without a provider.
"""
from copy import deepcopy
import hashlib
from pathlib import Path
from time import perf_counter

from poc.wayfarer_workflow.runner import build_batch
from poc.wayfarer_workflow.store import fingerprint


MAX_SOURCE_CLAIMS = 500
RUNNER_DIGEST = hashlib.sha256(Path(__file__).read_bytes() + b''.join(
    (Path(__file__).parents[1] / 'wayfarer_workflow' / name).read_bytes()
    for name in ('rules.py', 'runner.py'))).hexdigest()


def configurations():
    return [dict(version=version, label=label, kind='offline_fixture',
                 configuration_digest=fingerprint({'version': version, 'code_digest': RUNNER_DIGEST}),
                 code_digest=RUNNER_DIGEST, current=current, provider=None,
                 description=description)
            for version, label, current, description in (
                ('offline-current-v1', 'Current offline fixture', True,
                 'Controlled fixture: omits guest count for large groups. No model or provider.'),
                ('offline-candidate-v1', 'Candidate offline fixture', False,
                 'Copies trusted source facts. No model or provider.'))]


def execute(pack, version):
    if version not in {v['version'] for v in configurations()}:
        raise ValueError('CONFIGURATION_NOT_FOUND')
    if (not isinstance(pack, dict) or pack.get('metadata', {}).get('classification') != 'fictional_benchmark'
            or pack.get('metadata', {}).get('labels_loaded') is not False
            or not isinstance(pack.get('claims'), list) or not 0 < len(pack['claims']) <= MAX_SOURCE_CLAIMS):
        raise ValueError('INVALID_LOCAL_SOURCE')
    started = perf_counter()
    source = deepcopy(pack)
    if version == 'offline-current-v1':
        for claim in source['claims']:
            if type(claim.get('rooming_guests')) is int and claim['rooming_guests'] >= 31:
                claim['rooming_guests'] = None
                claim['issues'] = sorted(set(claim.get('issues', []) + ['AI_MISSING_ROOMING_GUESTS']))
    batch = build_batch(source)
    return {'inputs': {v['claim_id']: v for v in batch['inputs']},
            'calculations': {v['claim_id']: v for v in batch['claims']},
            'elapsed_ms': round((perf_counter() - started) * 1000, 3),
            'attempts': 1, 'usage': {'external_calls': 0, 'model_input_tokens': None,
                                   'model_output_tokens': None, 'billing_usd': None}}


def development_dataset():
    policy = {'version': 'offline-fixture-policy-v1',
              'daily_rates': {'AS': {'staff': '70.00', 'freelancer': '60.00'}},
              'midnight_amount': '60.00', 'large_group_amount': '100.00'}
    variants = [({}, '350.00', False),
                ({'scheduled_departure': '00:20', 'claimed_amount': '410.00'}, '410.00', False),
                ({'rooming_guests': 31, 'claimed_amount': '450.00'}, '450.00', False),
                ({'claimed_amount': '360.00'}, '350.00', True),
                ({'rooming_guests': None, 'issues': ['MISSING_ROOMING_GUESTS']}, None, True),
                ({'ops_daily_rate': '70.00'}, '350.00', True),
                ({'scheduled_departure': '00:20', 'rooming_guests': 31,
                  'claimed_amount': '510.00'}, '510.00', False),
                ({'scheduled_departure': None, 'issues': ['MISSING_SCHEDULED_DEPARTURE']}, None, True)]
    claims, cases = [], []
    for index, (patch, amount, issue) in enumerate(variants, 1):
        cid = f'C-OFFLINE-{index}'
        claim = dict(claim_id=cid, tour_code=f'AS-OFFLINE-{index}', tour_leader_id=f'TL-OFFLINE-{index}',
                     days=5, region='AS', hr_status='staff', scheduled_departure='09:00',
                     rooming_guests=19, claimed_amount='350.00', ops_status=None,
                     ops_daily_rate=None, ops_total=None, replaces_claim_id=None, issues=[])
        claim.update(deepcopy(patch))
        claim['sections'] = [{'document': f'claims/{cid}/source.pdf', 'page': 1,
            'kind': 'claim', 'text': 'Fictional fixture facts: ' + str({k: v for k, v in claim.items() if k != 'issues'})}]
        claim['citations'] = [{'field': field, 'document': claim['sections'][0]['document'],
                              'page': 1, 'quote': claim['sections'][0]['text']}
                             for field in ('claimed_amount', 'scheduled_departure', 'rooming_guests', 'days')]
        claims.append(claim)
        cases.append(dict(case_id=f'offline-{index}', run_id='offline-development-source', claim_id=cid,
                          expected_amount=amount, expected_issue=issue, source_digest=fingerprint(claim)))
    pack = {'metadata': {'classification': 'fictional_benchmark', 'labels_loaded': False,
                         'source_sha256': fingerprint(claims)}, 'policy': policy, 'claims': claims}
    return {'dataset_id': 'offline-development-v1', 'label': 'Exposed offline development fixtures',
            'purpose': 'development', 'classification': 'fictional_benchmark',
            'visibility': 'Exposed fictional labels; not client acceptance or unseen accuracy.',
            'sources': [{'run_id': 'offline-development-source', 'pack': pack,
                         'source_digest': fingerprint(pack), 'context_digest': fingerprint({'policy': policy})}],
            'cases': cases}
