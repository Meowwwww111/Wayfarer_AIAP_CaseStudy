"""Persistent engineering evidence without financial or provider authority."""
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import json
import re
from time import perf_counter
from uuid import uuid4

from poc.wayfarer_workflow.harness import FinanceHarness
from poc.wayfarer_workflow.operations import reserve_operation, finish_operation
from poc.wayfarer_workflow.runner import INPUT_FIELDS, MODEL_FIELDS
from poc.wayfarer_workflow.store import WorkflowError, canonical, fingerprint
from .common import require_role, text
from . import local_runner


MAX_CASES = 100
MAX_FLAGS = 30
KINDS = ('evaluation', 'comparison', 'shadow', 'reprocess')
PENDING = ('New', 'Investigating', 'Confirmed', 'Fixing')
NOTICE = ('Measured local offline fixture execution, not AI accuracy or client acceptance. '
          'Labels are never passed to executors. No provider calls; tokens and billing are unavailable.')


def _now():
    return datetime.now(timezone.utc).isoformat()


def _table(db, name):
    return db.execute('SELECT 1 FROM sqlite_master WHERE type=? AND name=?', ('table', name)).fetchone() is not None


def _id(value):
    value = text(value, maximum=256)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/-]*', value):
        raise WorkflowError('INVALID_REQUEST')
    return value


def _ids(value, maximum):
    if not isinstance(value, list) or not 0 < len(value) <= maximum:
        raise WorkflowError('JOB_LIMIT_EXCEEDED')
    result = [_id(v) for v in value]
    if len(set(result)) != len(result):
        raise WorkflowError('INVALID_REQUEST')
    return result


def _issue(calculation):
    return calculation.get('status') not in ('ReviewReady', 'Superseded') or bool(
        set(calculation.get('reasons', [])) & {'CLAIM_AMOUNT_MISMATCH', 'OPS_AMENDMENT_REVIEW'})


def _dataset_header(value):
    return {key: value[key] for key in ('dataset_id', 'label', 'purpose', 'classification',
                                       'visibility', 'dataset_digest', 'case_count')}


class EngineeringMixin:
    @staticmethod
    def initialize_engineering(db):
        db.execute('CREATE TABLE IF NOT EXISTS app_configurations(version TEXT PRIMARY KEY,payload TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS app_datasets(dataset_id TEXT PRIMARY KEY,payload TEXT NOT NULL,created_at TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS app_jobs(job_id TEXT PRIMARY KEY,kind TEXT NOT NULL,state TEXT NOT NULL,payload TEXT NOT NULL,result TEXT NOT NULL,created_at TEXT NOT NULL,completed_at TEXT)')
        db.execute('''CREATE TABLE IF NOT EXISTS app_reprocess_candidates(
            candidate_id TEXT PRIMARY KEY,run_id TEXT,claim_id TEXT,revision_token TEXT,
            context_digest TEXT,source_digest TEXT,configuration_version TEXT,
            payload TEXT NOT NULL,state TEXT NOT NULL,created_at TEXT NOT NULL)''')
        db.execute('CREATE TABLE IF NOT EXISTS app_engineering_events(sequence INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,record_id TEXT,actor_id TEXT,created_at TEXT)')
        for config in local_runner.configurations():
            old = db.execute('SELECT payload FROM app_configurations WHERE version=?', (config['version'],)).fetchone()
            if old is not None and json.loads(old[0]) != config:
                raise WorkflowError('CONFIGURATION_CONFLICT')
            db.execute('INSERT OR IGNORE INTO app_configurations VALUES(?,?)', (config['version'], canonical(config)))
        value = local_runner.development_dataset()
        value['case_count'] = len(value['cases'])
        value['dataset_digest'] = fingerprint(value)
        old = db.execute('SELECT payload FROM app_datasets WHERE dataset_id=?', (value['dataset_id'],)).fetchone()
        if old is not None and json.loads(old[0]) != value:
            raise WorkflowError('DATASET_CONFLICT')
        db.execute('INSERT OR IGNORE INTO app_datasets VALUES(?,?,?)', (value['dataset_id'], canonical(value), _now()))

    @staticmethod
    def _configuration(db, version):
        row = db.execute('SELECT payload FROM app_configurations WHERE version=?', (_id(version),)).fetchone()
        if row is None:
            raise WorkflowError('CONFIGURATION_NOT_FOUND')
        stored = json.loads(row[0])
        current = next((c for c in local_runner.configurations() if c['version'] == version), None)
        if current is None or stored != current:
            raise WorkflowError('CONFIGURATION_CONFLICT')
        return stored

    @staticmethod
    def _dataset(db, dataset_id):
        row = db.execute('SELECT payload FROM app_datasets WHERE dataset_id=?', (_id(dataset_id),)).fetchone()
        if row is None:
            raise WorkflowError('DATASET_NOT_FOUND')
        return json.loads(row[0])

    def _trusted_pack(self, db, run_id):
        pack = self._source_pack(db, run_id)
        if (pack.get('metadata', {}).get('classification') != 'fictional_benchmark'
                or pack.get('metadata', {}).get('labels_loaded') is not False
                or not isinstance(pack.get('claims'), list)
                or not 0 < len(pack['claims']) <= local_runner.MAX_SOURCE_CLAIMS):
            raise WorkflowError('INVALID_LOCAL_SOURCE')
        # _source_pack is a trusted application port, nevertheless restrict its
        # stored projection to the exact source input contract.
        pack = deepcopy(pack)
        pack['claims'] = [{k: v for k, v in claim.items() if k in INPUT_FIELDS} for claim in pack['claims']]
        return pack

    def register_dataset(self, user, body):
        require_role(user, 'engineer')
        if (not isinstance(body, dict) or set(body) - {'label', 'name', 'purpose', 'classification', 'cases', 'operation_key'}
                or body.get('classification') != 'fictional_benchmark'
                or body.get('purpose') not in ('development', 'validation', 'holdout')):
            raise WorkflowError('INVALID_DATASET')
        label = text(body.get('label', body.get('name')), maximum=120)
        cases = body.get('cases')
        if not isinstance(cases, list) or not 0 < len(cases) <= MAX_CASES:
            raise WorkflowError('INVALID_DATASET')
        with self._tx() as db:
            op = reserve_operation(db, body.get('operation_key'), 'poc.dataset', user.actor_id, 'engineering', body)
            replay = FinanceHarness._replay(op)
            if replay is not None:
                return replay
            frozen, sources, seen_ids, seen_source = [], {}, set(), set()
            for case in cases:
                if (not isinstance(case, dict) or set(case) != {'case_id', 'run_id', 'claim_id', 'expected_amount', 'expected_issue'}
                        or type(case['expected_issue']) is not bool):
                    raise WorkflowError('INVALID_DATASET')
                amount = case['expected_amount']
                if amount is not None and (type(amount) is not str or not re.fullmatch(r'(?:0|[1-9][0-9]{0,12})\.[0-9]{2}', amount)):
                    raise WorkflowError('INVALID_DATASET')
                cid, run, claim_id = (_id(case[k]) for k in ('case_id', 'run_id', 'claim_id'))
                if cid in seen_ids or (run, claim_id) in seen_source:
                    raise WorkflowError('INVALID_DATASET')
                seen_ids.add(cid)
                seen_source.add((run, claim_id))
                if run not in sources:
                    pack = self._trusted_pack(db, run)
                    if sum(len(v['pack']['claims']) for v in sources.values()) + len(pack['claims']) > local_runner.MAX_SOURCE_CLAIMS:
                        raise WorkflowError('JOB_LIMIT_EXCEEDED')
                    context = json.loads(db.execute('SELECT context FROM h_runs WHERE run_id=?', (run,)).fetchone()[0])
                    sources[run] = {'run_id': run, 'pack': pack, 'source_digest': fingerprint(pack),
                                    'context_digest': fingerprint(context)}
                source = next((v for v in sources[run]['pack']['claims'] if v['claim_id'] == claim_id), None)
                if source is None:
                    raise WorkflowError('CLAIM_NOT_FOUND')
                claim = self._claim(db, run, claim_id)
                frozen.append({**case, 'source_digest': fingerprint(source),
                               'context_digest': sources[run]['context_digest'],
                               'revision': claim['revision'], 'revision_token': claim['revision_token']})
            fingerprints = {c['source_digest'] for c in frozen}
            for row in db.execute('SELECT payload FROM app_datasets'):
                existing = json.loads(row[0])
                if existing['purpose'] != body['purpose'] and fingerprints & {c['source_digest'] for c in existing['cases']}:
                    raise WorkflowError('DATASET_SPLIT_OVERLAP')
            value = {'label': label, 'purpose': body['purpose'], 'classification': 'fictional_benchmark',
                     'visibility': 'Developer-provided fictional labels; independence and gold accuracy are not established.',
                     'cases': frozen, 'sources': list(sources.values()), 'case_count': len(frozen)}
            value['dataset_digest'] = fingerprint(value)
            value['dataset_id'] = 'dataset-' + value['dataset_digest'][:24]
            old = db.execute('SELECT payload FROM app_datasets WHERE dataset_id=?', (value['dataset_id'],)).fetchone()
            if old is not None and json.loads(old[0]) != value:
                raise WorkflowError('DATASET_CONFLICT')
            db.execute('INSERT OR IGNORE INTO app_datasets VALUES(?,?,?)', (value['dataset_id'], canonical(value), _now()))
            db.execute('INSERT INTO app_engineering_events(kind,record_id,actor_id,created_at) VALUES(?,?,?,?)',
                       ('dataset_registered', value['dataset_id'], user.actor_id, _now()))
            result = _dataset_header(value)
            result['labeled_feedback_count'] = self._label_feedback(db, user, value)
            finish_operation(db, body['operation_key'], result)
            return result

    @staticmethod
    def _label_feedback(db, user, dataset):
        """Link explicit labels only to the exact frozen feedback source case.

        Report confirmation, model output and fixture results never create a
        label. Registration and these links share the operation transaction;
        replay returns its receipt before considering any later queued reports.
        """
        if not _table(db, 'app_feedback_candidates'):
            return 0
        reviewed_at, count = _now(), 0
        pins = ('run_id', 'claim_id', 'revision', 'source_digest', 'context_digest')
        for case in dataset['cases']:
            rows = db.execute('''SELECT candidate_id,snapshot FROM app_feedback_candidates
                WHERE run_id=? AND claim_id=? AND state='Unlabeled' AND label IS NULL''',
                (case['run_id'], case['claim_id'])).fetchall()
            for row in rows:
                snapshot = json.loads(row['snapshot'])
                if (type(snapshot.get('revision')) is not int
                        or any(snapshot.get(pin) != case[pin] for pin in pins)):
                    continue
                label = {key: case[key] for key in (*pins, 'expected_amount', 'expected_issue', 'case_id')}
                label.update(dataset_id=dataset['dataset_id'], dataset_digest=dataset['dataset_digest'],
                             reviewed_by=user.actor_id, reviewed_at=reviewed_at,
                             label_kind='developer_provided_fictional', independence='not_established')
                changed = db.execute('''UPDATE app_feedback_candidates SET state='Labeled',label=?
                    WHERE candidate_id=? AND state='Unlabeled' AND label IS NULL''',
                    (canonical(label), row['candidate_id'])).rowcount
                if changed:
                    count += 1
                    db.execute('INSERT INTO app_engineering_events(kind,record_id,actor_id,created_at) VALUES(?,?,?,?)',
                               ('feedback_labeled', row['candidate_id'], user.actor_id, reviewed_at))
        return count

    @staticmethod
    def _evaluate(dataset, version):
        outputs, failures, timings = {}, {}, {}
        for source in dataset['sources']:
            started = perf_counter()
            try:
                outputs[source['run_id']] = local_runner.execute(source['pack'], version)
            except Exception:
                # Local executor failures count in every denominator. Do not
                # surface raw exceptions/source text in technical projections.
                failures[source['run_id']] = 'LOCAL_EXECUTION_FAILED'
            timings[source['run_id']] = round((perf_counter() - started) * 1000, 3)
        counts = Counter(total_cases=len(dataset['cases']))
        records = []
        for case in dataset['cases']:
            output = outputs.get(case['run_id'])
            calculation = output['calculations'].get(case['claim_id']) if output else None
            if calculation is None:
                counts['failed_cases'] += 1
                # Fail closed for issue detection, but an executor error never
                # earns a correct classification/amount score.
                predicted_issue = None
                correct = False
                counts['false_negatives' if case['expected_issue'] else 'false_positives'] += 1
            else:
                predicted_issue = _issue(calculation)
                correct = calculation.get('calculated_amount') == case['expected_amount']
                counts['correct_amounts'] += int(correct)
                key = ('true_positives' if predicted_issue else 'false_negatives') if case['expected_issue'] else (
                    'false_positives' if predicted_issue else 'true_negatives')
                counts[key] += 1
            records.append({'case_id': case['case_id'], 'run_id': case['run_id'], 'claim_id': case['claim_id'],
                            'source_digest': case['source_digest'], 'expected_amount': case['expected_amount'],
                            'expected_issue': case['expected_issue'], 'predicted_issue': predicted_issue,
                            'calculated_amount': calculation.get('calculated_amount') if calculation else None,
                            'status': calculation.get('status') if calculation else 'ExecutionFailed',
                            'reasons': calculation.get('reasons', []) if calculation else ['LOCAL_EXECUTION_FAILED'],
                            'correct_amount': correct, 'execution_failed': calculation is None})
        metrics = {k: counts[k] for k in ('total_cases', 'correct_amounts', 'failed_cases', 'true_positives',
                                         'true_negatives', 'false_positives', 'false_negatives')}
        tp, fp, fn = (metrics[k] for k in ('true_positives', 'false_positives', 'false_negatives'))
        metrics.update(amount_accuracy=counts['correct_amounts'] / counts['total_cases'],
                       issue_precision=tp / (tp + fp) if tp + fp else None,
                       issue_recall=tp / (tp + fn) if tp + fn else None)
        return {'configuration_version': version, 'metrics': metrics, 'cases': records,
                'failure_scoring': 'Failed cases earn no correct score and count as errors for their expected class.',
                'execution': [{'run_id': s['run_id'], 'attempts': 1,
                               'elapsed_ms': timings[s['run_id']],
                               'state': 'Failed' if s['run_id'] in failures else 'Completed'} for s in dataset['sources']]}

    def run_job(self, user, body):
        require_role(user, 'engineer')
        if (not isinstance(body, dict) or set(body) - {'kind', 'dataset_id', 'baseline_version', 'candidate_version',
                                                     'operation_key', 'run_id', 'claim_ids', 'flag_ids'}
                or body.get('kind') not in KINDS):
            raise WorkflowError('INVALID_JOB')
        with self._tx() as db:
            op = reserve_operation(db, body.get('operation_key'), 'poc.job', user.actor_id, 'engineering', body)
            replay = FinanceHarness._replay(op)
            if replay is not None:
                return replay
            baseline = self._configuration(db, body.get('baseline_version'))
            candidate = self._configuration(db, body.get('candidate_version'))
            dataset = self._dataset(db, body.get('dataset_id'))
            payload = {'actor_id': user.actor_id, 'kind': body['kind'], 'dataset_id': dataset['dataset_id'],
                       'dataset_digest': dataset['dataset_digest'], 'dataset_purpose': dataset['purpose'],
                       'dataset_visibility': dataset['visibility'], 'classification': dataset['classification'],
                       'baseline_version': baseline['version'], 'candidate_version': candidate['version'],
                       'baseline_digest': baseline['configuration_digest'], 'candidate_digest': candidate['configuration_digest'],
                       'source_digest': fingerprint(dataset['sources']),
                       'sources': [{k: s[k] for k in ('run_id', 'source_digest', 'context_digest')} for s in dataset['sources']],
                       'case_scope': [{k: c[k] for k in ('case_id', 'run_id', 'claim_id', 'source_digest')} for c in dataset['cases']],
                       'run_id': body.get('run_id'), 'claim_ids': [], 'flag_ids': [], 'measurement_notice': NOTICE}
            if body.get('claim_ids') is not None:
                payload['claim_ids'] = _ids(body['claim_ids'], MAX_CASES)
            if body.get('run_id') is not None:
                payload['run_id'] = _id(body['run_id'])
            if body.get('flag_ids') is not None:
                payload['flag_ids'] = _ids(body['flag_ids'], MAX_FLAGS)
            job_id, created = 'job-' + uuid4().hex, _now()
            started = perf_counter()
            baseline_result = self._evaluate(dataset, baseline['version'])
            candidate_result = self._evaluate(dataset, candidate['version'])
            result = {'baseline': baseline_result, 'candidate': candidate_result,
                      'cases': candidate_result['cases'], 'flag_verifications': [], 'reprocess_candidates': [],
                      'usage': {'external_calls': 0, 'model_input_tokens': None, 'model_output_tokens': None,
                                'billing_usd': None}, 'attempts': 1, 'measurement_notice': NOTICE}
            if payload['flag_ids']:
                result['flag_verifications'] = self._flag_verifications(db, payload, candidate['version'])
            if body['kind'] == 'reprocess':
                result['reprocess_candidates'] = self._stage_reprocess(db, payload, candidate['version'], job_id)
            payload['source_digest'] = fingerprint(payload['sources'])
            metrics = candidate_result['metrics']
            result['passed'] = (metrics['failed_cases'] == 0 and metrics['correct_amounts'] == metrics['total_cases']
                                and metrics['false_positives'] == 0 and metrics['false_negatives'] == 0
                                and all(v['passed'] for v in result['flag_verifications'])
                                and payload.get('reprocess_execution', {}).get('state') != 'Failed')
            result['elapsed_ms'] = round((perf_counter() - started) * 1000, 3)
            failed = (baseline_result['metrics']['failed_cases'] or metrics['failed_cases']
                      or payload.get('reprocess_execution', {}).get('state') == 'Failed'
                      or any(v['reason'] == 'LOCAL_EXECUTION_FAILED' for v in result['flag_verifications']))
            state = 'Failed' if failed else 'Completed'
            job = dict(job_id=job_id, kind=body['kind'], state=state, payload=payload, result=result,
                       created_at=created, completed_at=_now())
            db.execute('INSERT INTO app_jobs VALUES(?,?,?,?,?,?,?)',
                       (job_id, job['kind'], state, canonical(payload), canonical(result), created, job['completed_at']))
            db.execute('INSERT INTO app_engineering_events(kind,record_id,actor_id,created_at) VALUES(?,?,?,?)',
                       ('job_' + state.lower(), job_id, user.actor_id, job['completed_at']))
            finish_operation(db, body['operation_key'], job)
            return job

    @staticmethod
    def _job(row):
        return {'job_id': row['job_id'], 'kind': row['kind'], 'state': row['state'],
                'payload': json.loads(row['payload']), 'result': json.loads(row['result']),
                'created_at': row['created_at'], 'completed_at': row['completed_at']}

    def list_jobs(self, user, query=None):
        require_role(user, 'engineer')
        query = query or {}
        if not isinstance(query, dict) or set(query) - {'kind', 'state'}:
            raise WorkflowError('INVALID_REQUEST')
        if query.get('kind') and query['kind'] not in KINDS:
            raise WorkflowError('INVALID_JOB')
        if query.get('state') and query['state'] not in ('Completed', 'Failed'):
            raise WorkflowError('INVALID_JOB')
        with self._tx() as db:
            filters = [(k, v) for k, v in query.items() if v]
            where = ' WHERE ' + ' AND '.join(k + '=?' for k, _ in filters) if filters else ''
            rows = db.execute('SELECT * FROM app_jobs' + where + ' ORDER BY created_at DESC,job_id DESC LIMIT 100',
                              [v for _, v in filters]).fetchall()
            return [self._job(row) for row in rows]

    def job_detail(self, user, job_id):
        require_role(user, 'engineer')
        with self._tx() as db:
            row = db.execute('SELECT * FROM app_jobs WHERE job_id=?', (_id(job_id),)).fetchone()
            if row is None:
                raise WorkflowError('JOB_NOT_FOUND')
            return self._job(row)

    def _stage_reprocess(self, db, payload, version, job_id):
        if not payload['run_id'] or not payload['claim_ids']:
            raise WorkflowError('INVALID_JOB')
        run = payload['run_id']
        pack = self._trusted_pack(db, run)
        context_row = db.execute('SELECT context FROM h_runs WHERE run_id=?', (run,)).fetchone()
        if context_row is None:
            raise WorkflowError('RUN_NOT_FOUND')
        context_digest = fingerprint(json.loads(context_row[0]))
        payload['sources'].append({'run_id': run, 'source_digest': fingerprint(pack),
                                   'context_digest': context_digest, 'purpose': 'reprocess'})
        # Validate the complete requested scope before executing or staging.
        for cid in payload['claim_ids']:
            self._claim(db, run, cid)
        started = perf_counter()
        try:
            output = local_runner.execute(pack, version)
        except Exception:
            payload['reprocess_execution'] = {'attempts': 1, 'state': 'Failed',
                'elapsed_ms': round((perf_counter() - started) * 1000, 3), 'error': 'LOCAL_EXECUTION_FAILED'}
            return []
        records = []
        for cid in payload['claim_ids']:
            current = self._claim(db, run, cid)
            source = next((c for c in pack['claims'] if c['claim_id'] == cid), None)
            if source is None or cid not in output['inputs']:
                raise WorkflowError('SOURCE_NOT_FOUND')
            candidate_id = 'candidate-' + fingerprint([job_id, run, cid, current['revision_token'], version])[:24]
            source_digest = fingerprint(source)
            versions = {**current['source_versions'], 'configuration_version': version,
                        'context_digest': context_digest, 'source_digest': source_digest}
            value = {'input': output['inputs'][cid], 'source_versions': versions, 'job_id': job_id}
            db.execute('INSERT INTO app_reprocess_candidates VALUES(?,?,?,?,?,?,?,?,?,?)',
                       (candidate_id, run, cid, current['revision_token'], context_digest, source_digest,
                        version, canonical(value), 'Pending', _now()))
            records.append({'candidate_id': candidate_id, 'run_id': run, 'claim_id': cid,
                            'revision_token': current['revision_token'], 'source_digest': source_digest,
                            'context_digest': context_digest, 'configuration_version': version, 'state': 'Pending'})
        payload['reprocess_execution'] = {'attempts': output['attempts'], 'state': 'Completed', 'elapsed_ms': output['elapsed_ms'],
                                        'usage': output['usage']}
        return records

    def _flag_verifications(self, db, payload, version):
        if not _table(db, 'app_flags'):
            raise WorkflowError('FLAG_NOT_FOUND')
        result, executions, source_claims = [], {}, 0
        for flag_id in payload['flag_ids']:
            row = db.execute('SELECT * FROM app_flags WHERE flag_id=?', (flag_id,)).fetchone()
            if row is None:
                raise WorkflowError('FLAG_NOT_FOUND')
            flag = dict(row)
            snapshot = json.loads(flag['snapshot'])
            run, cid = snapshot['run_id'], snapshot['claim_id']
            if payload['run_id'] and payload['run_id'] != run or payload['claim_ids'] and cid not in payload['claim_ids']:
                raise WorkflowError('INVALID_JOB_SCOPE')
            proof = {k: snapshot.get(k) for k in ('run_id', 'claim_id', 'revision', 'revision_token',
                     'material_fingerprint', 'context_digest', 'source_digest', 'document_digest')}
            proof.update(flag_id=flag_id, candidate_version=version, snapshot_digest=fingerprint(snapshot),
                         evidence_kind='extraction_source_consistency', passed=False, reason='FLAG_SOURCE_STALE',
                         root_cause=flag['root_cause'], category=flag['category'],
                         limitation='Verifies reproduced extraction field differences only; not policy, calculation, interface, or real-client accuracy.')
            if run not in executions:
                pack = self._trusted_pack(db, run)
                source_claims += len(pack['claims'])
                if source_claims > local_runner.MAX_SOURCE_CLAIMS:
                    raise WorkflowError('JOB_LIMIT_EXCEEDED')
                context = json.loads(db.execute('SELECT context FROM h_runs WHERE run_id=?', (run,)).fetchone()[0])
                baseline_version = payload['baseline_version']
                started = perf_counter()
                try:
                    baseline = local_runner.execute(pack, baseline_version)
                    execution = local_runner.execute(pack, version)
                except Exception:
                    baseline = execution = {'inputs': {}, 'calculations': {}, 'attempts': 1, 'failed': True,
                        'elapsed_ms': round((perf_counter() - started) * 1000, 3)}
                executions[run] = (pack, context, baseline, execution)
                payload['sources'].append({'run_id': run, 'source_digest': fingerprint(pack),
                    'context_digest': fingerprint(context), 'purpose': 'flag_source_verification'})
            pack, context, baseline, execution = executions[run]
            current = self._claim(db, run, cid)
            source = next((c for c in pack['claims'] if c['claim_id'] == cid), None)
            candidate = execution['inputs'].get(cid)
            before = baseline['inputs'].get(cid)
            fresh = (source is not None and current['revision'] == snapshot.get('revision')
                     and current['material_fingerprint'] == snapshot.get('material_fingerprint')
                     and fingerprint(context) == snapshot.get('context_digest')
                     and fingerprint(source) == snapshot.get('source_digest'))
            if flag.get('candidate_version') != version or flag['state'] != 'Fixing':
                proof['reason'] = 'FLAG_CANDIDATE_NOT_PINNED'
            elif execution.get('failed'):
                proof['reason'] = 'LOCAL_EXECUTION_FAILED'
            elif fresh and candidate is not None:
                proof['candidate_fields'] = {k: candidate.get(k) for k in MODEL_FIELDS}
                proof['baseline_fields'] = {k: before.get(k) for k in MODEL_FIELDS} if before else {}
                differences = [k for k in MODEL_FIELDS if before is not None
                               and canonical(before.get(k)) != canonical(source.get(k))]
                selected_fields = list(MODEL_FIELDS)
                if snapshot.get('document_id'):
                    doc = db.execute('SELECT payload FROM app_documents WHERE document_id=?', (snapshot['document_id'],)).fetchone()
                    selected_fields = [field for page in json.loads(doc[0])['pages'] for block in page['blocks']
                        if not snapshot.get('locator') or block['locator'] == snapshot['locator'] for field in block['fields']] if doc else []
                applicable = (flag['root_cause'] == 'extraction' and flag['category'] in ('wrong_fact', 'incorrect_warning')
                              and payload['baseline_version'] == snapshot.get('configuration_version')
                              and before is not None
                              and all(canonical(before.get(k)) == canonical(current['input'].get(k)) for k in MODEL_FIELDS)
                              and baseline['calculations'].get(cid, {}).get('status') == snapshot.get('original_classification')
                              and baseline['calculations'].get(cid, {}).get('claimed_amount') == snapshot.get('claimed_amount')
                              and baseline['calculations'].get(cid, {}).get('calculated_amount') == snapshot.get('calculated_amount')
                              and baseline['calculations'].get(cid, {}).get('reasons') == (current.get('calculation') or {}).get('reasons')
                              and bool(set(differences) & set(selected_fields)))
                proof['reproduced_fields'] = differences
                proof['before'] = {k: baseline['calculations'].get(cid, {}).get(k) for k in ('status', 'calculated_amount', 'reasons')}
                proof['after'] = {k: execution['calculations'].get(cid, {}).get(k) for k in ('status', 'calculated_amount', 'reasons')}
                source_consistent = all(canonical(candidate.get(k)) == canonical(source.get(k)) for k in MODEL_FIELDS)
                proof['passed'] = applicable and source_consistent
                proof['reason'] = ('PROOF_NOT_APPLICABLE' if not applicable else
                                   'SOURCE_CONSISTENT' if source_consistent else 'SOURCE_FACT_MISMATCH')
            proof['observed_revision_token'] = current['revision_token']
            proof['attempts'] = execution['attempts']
            proof['elapsed_ms'] = execution['elapsed_ms']
            result.append(proof)
        payload['verification_scope'] = [{k: v[k] for k in ('flag_id', 'run_id', 'claim_id', 'revision',
            'revision_token', 'source_digest', 'context_digest', 'snapshot_digest')} for v in result]
        return result

    @staticmethod
    def verification_ok(db, flag, job_id):
        """Only explicit, immutable, source-bound passing evidence verifies a report.

        Source-consistency evidence is separate from scored benchmark cases;
        neither confirmation nor verification manufactures an expected label.
        """
        if not isinstance(flag, dict) or not isinstance(flag.get('snapshot'), dict) or not isinstance(job_id, str):
            return False
        row = db.execute('SELECT * FROM app_jobs WHERE job_id=?', (job_id,)).fetchone()
        if row is None or row['state'] != 'Completed':
            return False
        payload, result = json.loads(row['payload']), json.loads(row['result'])
        version, snapshot = flag.get('candidate_version'), flag['snapshot']
        if not version or payload.get('candidate_version') != version or result.get('passed') is not True:
            return False
        try:
            config = EngineeringMixin._configuration(db, version)
            baseline = EngineeringMixin._configuration(db, payload['baseline_version'])
            dataset = EngineeringMixin._dataset(db, payload['dataset_id'])
        except (WorkflowError, KeyError):
            return False
        if (config['configuration_digest'] != payload.get('candidate_digest')
                or baseline['configuration_digest'] != payload.get('baseline_digest')
                or baseline['version'] != snapshot.get('configuration_version')
                or dataset['dataset_digest'] != payload.get('dataset_digest')):
            return False
        if flag.get('root_cause') != 'extraction' or flag.get('category') not in ('wrong_fact', 'incorrect_warning'):
            return False
        # A workflow-only state change preserves source evidence. A changed
        # revision, material fact, source or context requires a fresh check.
        current = db.execute('''SELECT c.revision,r.material_fp,s.source_json,h.context
            FROM h_claims c JOIN h_revisions r ON c.run_id=r.run_id AND c.claim_id=r.claim_id AND c.revision=r.revision
            JOIN h_runs h ON h.run_id=c.run_id
            JOIN app_sources s ON s.run_id=c.run_id AND s.claim_id=c.claim_id AND s.revision=c.revision
            WHERE c.run_id=? AND c.claim_id=?''', (snapshot.get('run_id'), snapshot.get('claim_id'))).fetchone()
        if (current is None or current['revision'] != snapshot.get('revision')
                or current['material_fp'] != snapshot.get('material_fingerprint')
                or fingerprint(json.loads(current['source_json'])) != snapshot.get('source_digest')
                or fingerprint(json.loads(current['context'])) != snapshot.get('context_digest')):
            return False
        flag_id = flag.get('flag_id', flag.get('id'))
        for proof in result.get('flag_verifications', []):
            if (proof.get('flag_id') != flag_id or proof.get('passed') is not True
                    or proof.get('candidate_version') != version or proof.get('snapshot_digest') != fingerprint(snapshot)
                    or proof.get('evidence_kind') != 'extraction_source_consistency'
                    or proof.get('root_cause') != flag.get('root_cause') or proof.get('category') != flag.get('category')
                    or not proof.get('reproduced_fields')):
                continue
            if any(proof.get(k) != snapshot.get(k) for k in ('run_id', 'claim_id', 'revision', 'revision_token',
                    'material_fingerprint', 'context_digest', 'source_digest', 'document_digest')):
                continue
            if any(scope.get('flag_id') == flag_id and scope.get('snapshot_digest') == fingerprint(snapshot)
                   for scope in payload.get('verification_scope', [])):
                return True
        return False

    def _engineering_context(self, db):
        default = self._default_run(db) if _table(db, 'app_settings') else None
        return {'configurations': [json.loads(r[0]) for r in db.execute('SELECT payload FROM app_configurations ORDER BY version')],
                'datasets': [_dataset_header(json.loads(r[0])) for r in db.execute('SELECT payload FROM app_datasets ORDER BY created_at')],
                'allowed_job_kinds': list(KINDS), 'max_cases': MAX_CASES,
                'max_source_claims': local_runner.MAX_SOURCE_CLAIMS, 'max_flags': MAX_FLAGS,
                'measurement_notice': NOTICE,
                'live_intake_enabled': getattr(self, 'intake_worker', None) is not None,
                'default_run_id': default,
                'quality_scope': 'Default admitted claim run' if default else 'All admitted claim runs',
                'runs': [{'run_id': r['run_id'], 'claim_count': r['n'], 'is_default': r['run_id'] == default,
                          'load_fixture': bool(r['all_load'])} for r in db.execute(
                    "SELECT run_id,COUNT(*) AS n,MIN(CASE WHEN claim_id LIKE 'C-DEMO-%' THEN 1 ELSE 0 END) AS all_load FROM h_claims GROUP BY run_id ORDER BY run_id")]}

    @staticmethod
    def _intake_provider_usage(db, provenance):
        """Count retained attempts, without counting their admitted run twice."""
        attempts, represented_runs = [], set()
        if _table(db, 'intake_jobs'):
            for row in db.execute('SELECT predictions FROM intake_jobs WHERE predictions IS NOT NULL'):
                prediction = json.loads(row['predictions'])
                attempts.append(prediction.get('usage', {}))
                represented_runs.add(prediction.get('run_id'))
        attempts.extend(p.get('usage') or {} for p in provenance if p['run_id'] not in represented_runs)
        calls = sum(v.get('external_calls', 0) for v in attempts
                    if type(v.get('external_calls')) is int and v['external_calls'] >= 0)
        result = {'external_calls': calls, 'billing_usd': None,
                  'scope': 'Retained intake responses and source admissions; interrupted calls may have unknown outcomes.'}
        for direction in ('input', 'output'):
            field = f'model_{direction}_tokens'
            metered = [v for v in attempts if type(v.get('external_calls')) is int and v['external_calls'] > 0]
            known = metered and all(type(v.get(field)) is int and v[field] >= 0
                                    and not v.get(f'unknown_{direction}_token_calls') for v in metered)
            result[field] = sum(v[field] for v in metered) if known else None
        return result

    def _engineering_summary(self, db):
        jobs = [self._job(r) for r in db.execute('SELECT * FROM app_jobs ORDER BY created_at DESC,job_id DESC')]
        flags = [dict(r) for r in db.execute('SELECT * FROM app_flags')] if _table(db, 'app_flags') else []
        default = self._default_run(db) if _table(db, 'app_settings') else None
        claims = []
        archived = ({(row['run_id'], row['claim_id']) for row in db.execute(
            'SELECT run_id,claim_id FROM app_preloaded_claim_archive')}
            if _table(db, 'app_preloaded_claim_archive') else set())
        for row in db.execute('SELECT run_id,claim_id FROM h_claims WHERE (? IS NULL OR run_id=?) ORDER BY run_id,claim_id', (default, default)):
            if (row['run_id'], row['claim_id']) in archived:
                continue
            claim = self._claim(db, row['run_id'], row['claim_id'])
            calc = claim['calculation']
            if not calc or calc.get('status') not in ('ReviewReady', 'Superseded') or calc.get('reasons'):
                claims.append({'run_id': row['run_id'], 'claim_id': row['claim_id'], 'revision': claim['revision'],
                               'state': claim['state'], 'status': calc.get('status') if calc else 'Unvalidated',
                               'reasons': calc.get('reasons', []) if calc else ['VALIDATION_REQUIRED']})
        contexts = [{'run_id': r['run_id'], 'context': json.loads(r['context'])} for r in db.execute('SELECT run_id,context FROM h_runs WHERE (? IS NULL OR run_id=?)', (default, default))]
        provenance = [dict(run_id=r['run_id'], **json.loads(r['payload'])) for r in db.execute('SELECT * FROM app_run_provenance')] if _table(db, 'app_run_provenance') else []
        datasets = [json.loads(r[0]) for r in db.execute('SELECT payload FROM app_datasets')]
        feedback = [dict(r) for r in db.execute('SELECT * FROM app_feedback_candidates')] if _table(db, 'app_feedback_candidates') else []
        metrics = {'jobs_completed': sum(j['state'] == 'Completed' for j in jobs),
                   'jobs_failed': sum(j['state'] == 'Failed' for j in jobs), 'jobs_total': len(jobs),
                   'elapsed_ms': round(sum(j['result'].get('elapsed_ms', 0) for j in jobs), 3),
                   'external_calls': sum(j['result']['usage']['external_calls'] for j in jobs),
                   'external_calls_scope': 'Observed local engineering executions only; legacy usage remains separately unavailable.',
                   'model_input_tokens': None, 'model_output_tokens': None, 'billing_usd': None,
                   'intake_provider_usage': self._intake_provider_usage(db, provenance),
                   'latest_candidate_metrics': jobs[0]['result']['candidate']['metrics'] if jobs else None,
                   'pending_flags': sum(f['state'] in PENDING for f in flags),
                   'unlabeled_feedback_candidates': sum(f['label'] is None for f in feedback),
                   'quality_claims': len(claims), 'measurement_notice': NOTICE}
        counts = dict(flags=metrics['pending_flags'], cost=0,
                      evaluations=sum(j['kind'] != 'reprocess' and (j['state'] == 'Failed' or not j['result']['passed']) for j in jobs),
                      runs=metrics['jobs_failed'], quality=len(claims),
                      datasets=metrics['unlabeled_feedback_candidates'], models=0,
                      policies=sum(v['context'].get('policy_approved') is not True or v['context'].get('currency') != 'SGD'
                                   or v['context'].get('rounding') != 'exact_cents' or v['context'].get('applicability') != 'pack_bound' for v in contexts),
                      privacy=0, activity=0)
        return {'counts': counts, 'metrics': metrics, 'context': self._engineering_context(db)}, {
            'jobs': jobs, 'flags': flags, 'claims': claims, 'contexts': contexts,
            'provenance': provenance, 'datasets': datasets, 'feedback': feedback}

    def engineering_overview(self, user):
        require_role(user, 'engineer')
        with self._tx() as db:
            return self._engineering_summary(db)[0]

    def engineering_panel(self, user, panel, query=None):
        require_role(user, 'engineer')
        aliases = {'evals': 'evaluations', 'data_quality': 'quality'}
        panel = aliases.get(panel, panel) if isinstance(panel, str) else ''
        if panel not in ('flags', 'cost', 'evaluations', 'runs', 'quality', 'datasets', 'models', 'policies', 'privacy', 'activity'):
            raise WorkflowError('PANEL_NOT_FOUND')
        query = query or {}
        if not isinstance(query, dict) or set(query) - {'pending', 'search', 'root_cause', 'state', 'category'}:
            raise WorkflowError('INVALID_REQUEST')
        if query.get('pending') not in (None, '', True, False, 'true', 'false'):
            raise WorkflowError('INVALID_REQUEST')
        pending = query.get('pending') in (True, 'true')
        search = text(query.get('search', ''), maximum=200, empty=True).lower()
        with self._tx() as db:
            summary, data = self._engineering_summary(db)
            value = {'panel': panel, **summary, 'records': [], 'availability': 'Measured local records'}
            if panel == 'flags':
                # Full flag notes/context stay in the permission-checked feedback
                # API. This module's technical projection exposes only codes.
                value['records'] = [{k: f.get(k) for k in ('flag_id', 'run_id', 'claim_id', 'category', 'state',
                    'root_cause', 'version', 'candidate_version', 'verification_job_id', 'created_at', 'updated_at')}
                    for f in data['flags'] if not pending or f['state'] in PENDING]
                value['groups'] = dict(Counter(f['root_cause'] or 'unclassified' for f in data['flags'] if f['state'] in PENDING))
            elif panel == 'cost':
                value['records'] = [dict(job_id=j['job_id'], kind=j['kind'], state=j['state'],
                    created_at=j['created_at'], elapsed_ms=j['result']['elapsed_ms'], attempts=j['result']['attempts'],
                    **j['result']['usage']) for j in data['jobs']]
                value['legacy_provenance'] = [{k: p.get(k) for k in ('run_id', 'extractor', 'elapsed_ms', 'usage',
                    'tokens', 'provider_cost_usd', 'classification', 'timing_scope')} for p in data['provenance']]
                value['availability'] = 'Local timing observed; model tokens and provider billing unavailable.'
            elif panel in ('evaluations', 'runs'):
                value['records'] = [j for j in data['jobs'] if panel == 'runs' or j['kind'] != 'reprocess']
                if pending:
                    value['records'] = [j for j in value['records'] if j['state'] == 'Failed' or not j['result']['passed']]
                value['source_runs'] = summary['context']['runs']
                if panel == 'evaluations':
                    if _table(db, 'app_benchmark_evaluations'):
                        from .benchmark import BenchmarkMixin
                        value['benchmark_evaluations'] = BenchmarkMixin._benchmark_views(db)
                    else:
                        value['benchmark_evaluations'] = []
            elif panel == 'quality':
                value['records'] = data['claims']
                value['reason_counts'] = dict(Counter(reason for c in data['claims'] for reason in c['reasons']))
            elif panel == 'datasets':
                value['records'] = [_dataset_header(d) for d in data['datasets']]
                value['feedback_candidates'] = [{k: f.get(k) for k in ('candidate_id', 'flag_id', 'run_id', 'claim_id',
                    'state', 'label', 'created_at')} for f in data['feedback']]
                value['labeling_contract'] = {'classification': 'fictional_benchmark',
                    'purposes': ['development', 'validation', 'holdout'],
                    'case_fields': ['case_id', 'run_id', 'claim_id', 'expected_amount', 'expected_issue'],
                    'automatic_gold_labels': False, 'split_overlap_allowed': False}
            elif panel == 'models':
                value['records'] = summary['context']['configurations']
                value['availability'] = ('Registered offline fixtures for controlled jobs; Azure live intake is configured separately.'
                    if summary['context']['live_intake_enabled'] else
                    'Registered offline fixtures only; live provider execution is not enabled.')
            elif panel == 'policies':
                value['records'] = [{'run_id': v['run_id'], 'policy_version': v['context'].get('policy', {}).get('version'),
                    'policy_approved': v['context'].get('policy_approved'), 'currency': v['context'].get('currency'),
                    'rounding': v['context'].get('rounding'), 'applicability': v['context'].get('applicability'),
                    'context_digest': fingerprint(v['context'])} for v in data['contexts']]
                if pending:
                    value['records'] = [v for v in value['records'] if v['policy_approved'] is not True]
            elif panel == 'privacy':
                provider_usage = summary['metrics']['intake_provider_usage']
                value['records'] = [{'control': 'Provider execution',
                        'state': 'Enabled for live intake' if summary['context']['live_intake_enabled'] else 'Disabled',
                        'observed_external_calls': provider_usage['external_calls'], 'scope': provider_usage['scope']},
                    {'control': 'Usage and billing', 'state': 'Billing unavailable',
                     'model_input_tokens': provider_usage['model_input_tokens'],
                     'model_output_tokens': provider_usage['model_output_tokens'], 'billing_usd': None},
                    {'control': 'Stored sources', 'state': 'Fictional benchmark only'},
                    {'control': 'Privacy monitoring and retention automation', 'state': 'Not configured'}]
                value['availability'] = 'Configuration and observed calls only; no external monitoring assertion.'
            elif panel == 'activity':
                value['records'] = [dict(r) for r in db.execute('SELECT * FROM app_engineering_events ORDER BY sequence DESC LIMIT 100')]
                if _table(db, 'app_flag_events'):
                    value['flag_events'] = [{k: r[k] for k in ('flag_id', 'actor_id', 'from_state', 'to_state', 'at', 'version', 'kind')}
                        for r in db.execute('SELECT * FROM app_flag_events ORDER BY sequence DESC LIMIT 100')]
            for key in ('root_cause', 'state', 'category'):
                if query.get(key):
                    value['records'] = [r for r in value['records'] if r.get(key) == query[key]]
            if search:
                value['records'] = [r for r in value['records'] if search in canonical(r).lower()]
            return value
