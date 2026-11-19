"""Trusted-host admission of frozen measurements, never financial authority.

There is deliberately no browser write route for these methods. The runner owns
the freeze/read boundary; this consumer independently binds reports to the
admitted source run and preserves only measured metadata, not answer labels.
"""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import math
import re

from poc.wayfarer_workflow.store import WorkflowError, canonical, fingerprint


_HASH = re.compile(r'[a-f0-9]{64}\Z')
_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z')
_MONEY = re.compile(r'(?:0|[1-9][0-9]{0,12})\.[0-9]{2}\Z')
_OUTCOMES = {'Correct', 'Underpayment', 'Overpayment', 'Missing', 'Duplicate', 'Abstained', 'Failed'}


def _invalid():
    raise WorkflowError('INVALID_BENCHMARK')


def _hash(value):
    if type(value) is not str or not _HASH.fullmatch(value):
        _invalid()
    return value


def _ids(value, count):
    if (type(value) is not list or len(value) != count
            or any(type(v) is not str or not _ID.fullmatch(v) for v in value)
            or len(set(value)) != count):
        _invalid()
    return value


def _amount(value):
    if value is None:
        return None
    if type(value) is not str or not _MONEY.fullmatch(value):
        _invalid()
    return Decimal(value)


def _freeze(value):
    if type(value) is not dict or type(value.get('partition')) is not dict:
        _invalid()
    partition = value['partition']
    if partition.get('prior_exposure') is not True or partition.get('independent_holdout') is not False:
        _invalid()
    train, test = _ids(partition.get('train_ids'), 20), _ids(partition.get('test_ids'), 10)
    if set(train) & set(test) or partition.get('classification') != 'fictional_benchmark':
        _invalid()
    if _hash(value.get('partition_sha256')) != fingerprint(partition):
        _invalid()
    try:
        target = Decimal(partition.get('target'))
    except (InvalidOperation, TypeError, ValueError):
        _invalid()
    if not target.is_finite() or not 0 <= target <= 1:
        _invalid()
    frozen = {key: _hash(value.get(key)) for key in ('code_sha256', 'configuration_sha256',
              'partition_sha256', 'training_predictions_sha256', 'source_sha256')}
    if 'pipeline_sha256' in value:
        frozen['pipeline_sha256'] = _hash(value['pipeline_sha256'])
    frozen['train_ids'], frozen['test_ids'] = list(train), list(test)
    return frozen, target


def _report(report, split, ids, target):
    if type(report) is not dict or type(report.get('dataset')) is not dict or type(report.get('metrics')) is not dict:
        _invalid()
    dataset, metrics, cases = report['dataset'], report['metrics'], report.get('cases')
    if (dataset.get('split') != split or dataset.get('prior_exposure') is not True
            or dataset.get('independentHoldout') is not False or dataset.get('productionQualified') is not False or type(cases) is not list
            or len(cases) != len(ids)):
        _invalid()
    seen, counts, view = set(), Counter(), []
    for case in cases:
        if type(case) is not dict or case.get('claim_id') not in ids or case['claim_id'] in seen:
            _invalid()
        seen.add(case['claim_id'])
        outcome, correct = case.get('outcome'), case.get('correct')
        if outcome not in _OUTCOMES or type(correct) is not bool or correct != (outcome == 'Correct'):
            _invalid()
        predicted, expected = _amount(case.get('calculated_amount')), _amount(case.get('expected_amount'))
        if expected is None:
            _invalid()
        if outcome in ('Correct', 'Underpayment', 'Overpayment'):
            if predicted is None:
                _invalid()
            computed = 'Correct' if predicted == expected else 'Underpayment' if predicted < expected else 'Overpayment'
            if computed != outcome:
                _invalid()
        elif predicted is not None:
            _invalid()
        counts[outcome] += 1
        view.append({'claim_id': case['claim_id'], 'calculated_amount': case.get('calculated_amount'),
                     'outcome': outcome, 'correct': correct})
    numeric = {key: metrics.get(key) for key in ('correctCount', 'totalExpected', 'missing', 'failed',
        'duplicateClaims', 'duplicatePredictions', 'extraClaims', 'extraPredictions', 'invalidPredictions',
        'abstained', 'underpayments', 'overpayments')}
    if any(type(v) is not int or v < 0 for v in numeric.values()):
        _invalid()
    if (numeric['correctCount'] != counts['Correct'] or numeric['totalExpected'] != len(ids)
            or numeric['missing'] != counts['Missing'] or numeric['duplicateClaims'] != counts['Duplicate']
            or numeric['failed'] != counts['Failed'] + counts['Abstained']
            or numeric['abstained'] != counts['Abstained'] or numeric['underpayments'] != counts['Underpayment']
            or numeric['overpayments'] != counts['Overpayment']):
        _invalid()
    if numeric['duplicatePredictions'] < numeric['duplicateClaims'] or numeric['extraPredictions'] < numeric['extraClaims']:
        _invalid()
    accuracy = metrics.get('accuracy')
    observed = Decimal(numeric['correctCount']) >= target * len(ids)
    if (type(accuracy) not in (int, float) or not math.isfinite(accuracy)
            or abs(accuracy - numeric['correctCount'] / len(ids)) > 1e-12
            or metrics.get('observedTargetMet') is not observed):
        _invalid()
    try:
        if Decimal(metrics.get('target')) != target:
            _invalid()
    except (InvalidOperation, TypeError, ValueError):
        _invalid()
    hashes = report.get('fingerprints', {})
    if type(hashes) is not dict:
        _invalid()
    hashes = {key: _hash(value) for key, value in hashes.items() if key.endswith('Sha256')}
    execution = report.get('execution', {})
    if type(execution) is not dict:
        _invalid()
    elapsed = execution.get('elapsed_ms')
    if elapsed is not None and (type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0):
        _invalid()
    measured = {'elapsed_ms': elapsed}
    if 'usage' in execution:
        measured['usage'] = _usage(execution['usage'])
    return {'dataset': {'classification': 'fictional_benchmark', 'split': split, 'prior_exposure': True,
             'independentHoldout': False, 'productionQualified': False, 'expectedClaimCount': len(ids),
             'accuracyPercentagePointsPerClaim': 100 / len(ids)},
            'metrics': {**numeric, 'accuracy': accuracy, 'target': str(target), 'observedTargetMet': observed},
            'cases': view, 'fingerprints': hashes, 'execution': measured}


def _usage(value):
    if type(value) is not dict:
        _invalid()
    fields = ('external_calls', 'model_input_tokens', 'model_output_tokens',
              'unknown_input_token_calls', 'unknown_output_token_calls', 'retries')
    result = {}
    for key in fields:
        item = value.get(key)
        if item is not None and (type(item) is not int or item < 0):
            _invalid()
        result[key] = item
    if result['external_calls'] is None:
        _invalid()
    # Recorded token counters are observed; without independently checked prices
    # they cannot manufacture a provider bill or a zero-dollar claim.
    result['external_provider_spend_usd'] = None
    return result


class BenchmarkMixin:
    @staticmethod
    def initialize_benchmark(db):
        db.execute('''CREATE TABLE IF NOT EXISTS app_benchmark_evaluations(
            evaluation_id TEXT PRIMARY KEY,run_id TEXT NOT NULL,partition_sha256 TEXT NOT NULL,
            request_digest TEXT NOT NULL,payload TEXT NOT NULL,created_at TEXT NOT NULL)''')
        db.execute('CREATE TABLE IF NOT EXISTS app_settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)')

    def import_split_results(self, run_id, train_report, test_report, freeze, provider_usage):
        """Trusted operator port; labels never enter claim processing or storage."""
        frozen, target = _freeze(freeze)
        train = _report(train_report, 'training', frozen['train_ids'], target)
        test = _report(test_report, 'retrospective_test', frozen['test_ids'], target)
        for report in (train, test):
            expected = {'partitionSha256': frozen['partition_sha256'], 'codeSha256': frozen['code_sha256'],
                        'configurationSha256': frozen['configuration_sha256']}
            if 'pipeline_sha256' in frozen:
                expected['pipelineSha256'] = frozen['pipeline_sha256']
            if any(report['fingerprints'].get(key) != value for key, value in expected.items()):
                _invalid()
            _hash(report['fingerprints'].get('predictionsSha256'))
        if train['fingerprints']['predictionsSha256'] != frozen['training_predictions_sha256']:
            _invalid()
        gate = test_report.get('freeze')
        if type(gate) is not dict or any(gate.get(key) != frozen[key] for key in
                ('code_sha256', 'configuration_sha256', 'partition_sha256', 'training_predictions_sha256')):
            _invalid()
        payload = {'run_id': run_id, 'measurement_kind': 'Frozen provider extraction and exact-cent scoring',
            'state': 'Completed', 'training': train, 'test': test, 'freeze': frozen,
            'provider_usage': _usage(provider_usage), 'prior_exposure': True,
            'independent_holdout': False, 'model_weight_training': False,
            'limitations': ['All thirty source claims were previously development-exposed.',
                'This ten-case retrospective test does not establish 99% population reliability.',
                'Exact entitlement accuracy does not establish field extraction accuracy or recall.']}
        request_digest = fingerprint(payload)
        evaluation_id = 'benchmark-' + fingerprint([run_id, frozen['partition_sha256'],
            frozen['configuration_sha256'], frozen['training_predictions_sha256'],
            test['fingerprints'].get('predictionsSha256')])[:24]
        with self._tx() as db:
            prior = db.execute('SELECT * FROM app_benchmark_evaluations WHERE evaluation_id=?', (evaluation_id,)).fetchone()
            if prior:
                if prior['request_digest'] != request_digest:
                    raise WorkflowError('BENCHMARK_CONFLICT')
                return {**json.loads(prior['payload']), 'evaluation_id': evaluation_id, 'created_at': prior['created_at']}
            provenance_row = db.execute('SELECT payload FROM app_run_provenance WHERE run_id=?', (run_id,)).fetchone()
            if not provenance_row:
                raise WorkflowError('RUN_NOT_FOUND')
            provenance = json.loads(provenance_row['payload'])
            if (provenance.get('code_sha256') != frozen['code_sha256']
                    or provenance.get('provider_configuration_sha256') != frozen['configuration_sha256']
                    or provenance.get('source_sha256') != frozen['source_sha256']):
                raise WorkflowError('BENCHMARK_SCOPE_MISMATCH')
            members = {r['claim_id'] for r in db.execute('SELECT claim_id FROM h_claims WHERE run_id=?', (run_id,))}
            if members != set(frozen['train_ids']) | set(frozen['test_ids']):
                raise WorkflowError('BENCHMARK_SCOPE_MISMATCH')
            tours, measurement_snapshot = {}, []
            for case in train['cases'] + test['cases']:
                claim = self._claim(db, run_id, case['claim_id'])
                calculation = claim.get('calculation') or {}
                if calculation.get('calculated_amount') != case['calculated_amount']:
                    raise WorkflowError('BENCHMARK_SCOPE_MISMATCH')
                split = 'training' if case['claim_id'] in frozen['train_ids'] else 'test'
                tour = claim['tour_code']
                if tour in tours and tours[tour] != split:
                    raise WorkflowError('BENCHMARK_FAMILY_OVERLAP')
                tours[tour] = split
                measurement_snapshot.append({'claim_id': claim['claim_id'], 'revision': claim['revision'],
                    'material_fingerprint': claim['material_fingerprint'],
                    'context_digest': claim['source_versions'].get('context_digest')})
            payload['measurement_snapshot'] = measurement_snapshot
            at = datetime.now(timezone.utc).isoformat()
            db.execute('INSERT INTO app_benchmark_evaluations VALUES(?,?,?,?,?,?)',
                (evaluation_id, run_id, frozen['partition_sha256'], request_digest, canonical(payload), at))
            return {**payload, 'evaluation_id': evaluation_id, 'created_at': at}

    @staticmethod
    def _benchmark_views(db):
        return [{**json.loads(row['payload']), 'evaluation_id': row['evaluation_id'], 'created_at': row['created_at']}
                for row in db.execute('SELECT * FROM app_benchmark_evaluations ORDER BY created_at DESC,evaluation_id DESC')]

    def default_run_id(self):
        with self._tx() as db:
            return self._default_run(db)

    @staticmethod
    def _default_run(db):
        row = db.execute("SELECT value FROM app_settings WHERE key='default_run_id'").fetchone()
        return json.loads(row['value']) if row else None

    def set_default_run(self, run_id):
        """Change presentation context only, preserving all old financial data."""
        with self._tx() as db:
            if not db.execute('SELECT 1 FROM h_runs WHERE run_id=?', (run_id,)).fetchone():
                raise WorkflowError('RUN_NOT_FOUND')
            db.execute("INSERT INTO app_settings VALUES('default_run_id',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (canonical(run_id),))
            updated = 0
            for row in db.execute('SELECT * FROM app_preferences').fetchall():
                value = json.loads(row['value'])
                queue = value.get('queue')
                if type(queue) is not dict or not set(queue) & {'run_id', 'selected_claim_id', 'list', 'filter', 'search', 'page', 'review_open'}:
                    continue
                old = queue.get('run_id')
                if old == run_id:
                    continue
                if old:
                    ids = [entry['claim_id'] for entry in db.execute('SELECT claim_id FROM h_claims WHERE run_id=?', (old,))]
                    if not ids or any(not cid.startswith('C-DEMO-') for cid in ids):
                        continue
                value['queue'] = {**queue, 'run_id': run_id, 'selected_claim_id': '', 'review_open': False,
                                  'search': '', 'page': 0, 'list': 'pending', 'filter': 'all'}
                db.execute('UPDATE app_preferences SET value=?,version=version+1,updated_at=? WHERE actor_id=?',
                    (canonical(value), datetime.now(timezone.utc).isoformat(), row['actor_id']))
                updated += 1
            return {'run_id': run_id, 'updated_preferences': updated}
