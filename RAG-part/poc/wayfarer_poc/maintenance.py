"""Isolated training-demo investigation, versioning, evaluation and activation."""
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
from threading import Thread
from time import perf_counter
from uuid import uuid4

from poc.wayfarer_workflow.operations import finish_operation, reserve_operation
from poc.wayfarer_workflow.runner import MODEL_FIELDS
from poc.wayfarer_workflow.store import WorkflowError, canonical, fingerprint
from .common import minimized_note, require_role, text
from .maintenance_scoring import score_training


INITIAL_VERSION = 'historical-azure-v1'
FIELD_LABELS = dict(scheduled_departure='Scheduled departure', rooming_guests='Hotel guests',
                    claimed_amount='Claimed amount', ops_status='Ops employment status',
                    ops_daily_rate='Ops daily rate', ops_total='Ops total')


def _now():
    return datetime.now(timezone.utc).isoformat()


def _bundle():
    from .maintenance_data import load_demo_bundle
    return load_demo_bundle()


def _body(body, required=(), optional=()):
    if (type(body) is not dict or not set(required) <= set(body)
            or set(body) - set(required) - set(optional) - {'operation_key'}):
        raise WorkflowError('INVALID_REQUEST')


def _read(db, table, key, value, error):
    row = db.execute(f'SELECT payload FROM {table} WHERE {key}=?', (value,)).fetchone()
    if row is None:
        raise WorkflowError(error)
    return json.loads(row['payload'])


def _event(db, kind, actor_id, **details):
    db.execute('INSERT INTO app_maintenance_events(payload) VALUES(?)',
               (canonical({'kind': kind, 'actor_id': actor_id, 'created_at': _now(), **details}),))


def _reserve(db, user, body, action):
    operation = reserve_operation(db, body.get('operation_key'), 'maintenance.' + action,
                                  user.actor_id, 'training-demo', body)
    return operation['new'], operation['result']


def _manifest(addendum):
    from poc.wayfarer_workflow.azure import effective_prompt_digest
    files = ('azure.py', 'runner.py', 'rules.py')
    code_digest = hashlib.sha256(b''.join((Path(__file__).parents[1] / 'wayfarer_workflow' / name).read_bytes() for name in files)).hexdigest()
    return {'executor': 'azure-workflow-sections-v3', 'prompt_digest': effective_prompt_digest(addendum),
            'code_digest': code_digest, 'schema': 'wayfarer-workflow-v1', 'prompt_addendum': addendum}


def _check_candidate(candidate):
    if (candidate['manifest'] != _manifest(candidate['prompt_addendum'])
            or fingerprint(candidate['manifest']) != candidate['configuration_digest']):
        raise WorkflowError('CONFIGURATION_CONFLICT')


def _scorer_digest():
    return hashlib.sha256(Path(__file__).with_name('maintenance_scoring.py').read_bytes()).hexdigest()


def _usage(value, pricing):
    if value is None:
        return None
    usage = deepcopy(value)
    usage['billing_usd'] = None
    usage['estimated_cost_usd'] = None
    for direction in ('input', 'output'):
        if usage.get(f'unknown_{direction}_token_calls'):
            usage[f'model_{direction}_tokens'] = None
    counts = [usage.get(f'model_{direction}_tokens') for direction in ('input', 'output')]
    if pricing and all(type(count) is int and count >= 0 for count in counts):
        estimate = sum(Decimal(count) * Decimal(pricing[direction + '_usd_per_million'])
                       for count, direction in zip(counts, ('input', 'output'))) / Decimal(1_000_000)
        usage.update(estimated_cost_usd=float(estimate), pricing=deepcopy(pricing), cost_kind='Configured token-price estimate')
    return usage


class MaintenanceMixin:
    def configure_maintenance_pricing(self, input_rate, output_rate, reference):
        """Trusted host configuration; rates are recorded with each evaluation."""
        try:
            rates = [Decimal(str(rate)) for rate in (input_rate, output_rate)]
            if any(not rate.is_finite() or not 0 <= rate <= 1_000_000 for rate in rates):
                raise ValueError
            reference = text(reference, maximum=512)
        except (InvalidOperation, ValueError, TypeError):
            raise WorkflowError('INVALID_CONFIGURATION') from None
        self.maintenance_pricing = {'input_usd_per_million': str(rates[0]),
                                    'output_usd_per_million': str(rates[1]), 'reference': reference}

    @staticmethod
    def initialize_maintenance(db):
        for table, key in (('flags', 'flag_id'), ('candidates', 'candidate_id'), ('jobs', 'job_id')):
            db.execute(f'CREATE TABLE IF NOT EXISTS app_maintenance_{table}({key} TEXT PRIMARY KEY,payload TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS app_maintenance_events(sequence INTEGER PRIMARY KEY AUTOINCREMENT,payload TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS app_maintenance_release(id INTEGER PRIMARY KEY CHECK(id=1),payload TEXT NOT NULL)')
        release = {'active_version': INITIAL_VERSION, 'previous_version': None, 'generation': 0,
                   'job_id': None, 'previous_job_id': None, 'scope': 'training-demo',
                   'evidence_mode': 'recorded', 'previous_evidence_mode': None}
        db.execute('INSERT OR IGNORE INTO app_maintenance_release VALUES(1,?)', (canonical(release),))
        # A restarted process never repeats an uncertain network send.
        for row in db.execute('SELECT job_id,payload FROM app_maintenance_jobs').fetchall():
            job = json.loads(row['payload'])
            if job['state'] == 'Running':
                job.update(state='OutcomeUnknown', passed=False, completed_at=_now(),
                           error='Execution interrupted. Inspect retained attempts before starting a new evaluation.')
                db.execute('UPDATE app_maintenance_jobs SET payload=? WHERE job_id=?', (canonical(job), row['job_id']))

    def _maintenance_command(self, user, body, action, apply):
        require_role(user, 'engineer')
        with self._tx() as db:
            new, previous = _reserve(db, user, body, action)
            if not new:
                return previous
            result = apply(db)
            _event(db, action, user.actor_id)
            finish_operation(db, body['operation_key'], result)
            return result

    def maintenance_overview(self, user):
        require_role(user, 'engineer')
        bundle = _bundle()
        baseline = score_training(bundle, bundle['baseline'])
        with self._tx() as db:
            records = {name: [json.loads(r['payload']) for r in db.execute(
                f'SELECT payload FROM app_maintenance_{name} ORDER BY rowid DESC')]
                       for name in ('flags', 'candidates', 'jobs')}
            release = json.loads(db.execute('SELECT payload FROM app_maintenance_release WHERE id=1').fetchone()[0])
            activity = [json.loads(r[0]) for r in db.execute('SELECT payload FROM app_maintenance_events ORDER BY sequence DESC LIMIT 50')]
        return {'dataset': {'dataset_id': bundle['dataset_id'], 'case_count': len(bundle['train_ids']),
                            'source_digest': bundle['source_digest'], 'labels_digest': bundle['labels_digest'],
                            'field_label_provenance': next(iter(bundle['labels'].values()))['provenance'],
                            'scope': 'Training demo — 20 cases', 'train_ids': bundle['train_ids']},
                'baseline': {'version': INITIAL_VERSION, 'label': 'Recorded historical Azure v1',
                             'mode': 'recorded', 'metrics': baseline['metrics'], 'usage': None,
                             'elapsed_ms': None, 'recorded_at': bundle['baseline'].get('recorded_at')},
                'flags': list(reversed(records['flags'])), 'candidates': records['candidates'],
                'evaluations': records['jobs'], 'release': release, 'activity': activity,
                'live_available': callable(getattr(self, 'maintenance_live_runner', None))}

    def maintenance_seed(self, user, body):
        _body(body)
        def apply(db):
            for flag in _bundle()['seed_flags']:
                value = {**flag, 'state': 'New', 'seeded': True, 'created_at': _now()}
                db.execute('INSERT OR IGNORE INTO app_maintenance_flags VALUES(?,?)', (value['flag_id'], canonical(value)))
            return {'flags': [json.loads(r[0]) for r in db.execute('SELECT payload FROM app_maintenance_flags ORDER BY flag_id')]}
        return self._maintenance_command(user, body, 'seed', apply)

    def maintenance_flag(self, user, body):
        _body(body, ('flag_id', 'state'), ('note',))
        state = body['state']
        if state not in ('Investigating', 'Fixing', 'Verified'):
            raise WorkflowError('INVALID_FLAG_TRANSITION')
        note = minimized_note(body.get('note', 'Reviewed seeded training report.'), maximum=1200)
        def apply(db):
            flag = _read(db, 'app_maintenance_flags', 'flag_id', body['flag_id'], 'FLAG_NOT_FOUND')
            transitions = {'New': ('Investigating',), 'Investigating': ('Fixing',), 'Fixing': ('Verified',), 'Verified': ()}
            if state != flag['state'] and state not in transitions[flag['state']]:
                raise WorkflowError('INVALID_FLAG_TRANSITION')
            if state == 'Verified':
                jobs = [json.loads(r[0]) for r in db.execute('SELECT payload FROM app_maintenance_jobs')]
                if not any(j['state'] == 'Completed' and j['passed'] and any(
                        c['claim_id'] == flag['claim_id'] and c['correct_amount']
                        for c in j['result']['cases']) for j in jobs):
                    raise WorkflowError('MAINTENANCE_EVALUATION_REQUIRED')
            flag.update(state=state, resolution_note=note, updated_at=_now())
            db.execute('UPDATE app_maintenance_flags SET payload=? WHERE flag_id=?', (canonical(flag), body['flag_id']))
            return flag
        return self._maintenance_command(user, body, 'flag', apply)

    def maintenance_candidate(self, user, body):
        _body(body, ('label', 'change_note'), ('prompt_addendum',))
        label = text(body['label'], maximum=120)
        note = minimized_note(body['change_note'], maximum=2000)
        addendum = text(body.get('prompt_addendum', ''), maximum=4000, empty=True)
        def apply(db):
            from .maintenance_data import PREPARED_REPLAY_MANIFEST_SHA256
            manifest = _manifest(addendum)
            value = {'candidate_id': 'candidate-' + uuid4().hex[:16], 'label': label,
                     'change_note': note, 'prompt_addendum': addendum, 'configuration_digest': fingerprint(manifest),
                     'manifest': manifest, 'created_at': _now(),
                     'replay_compatible': fingerprint(manifest) == PREPARED_REPLAY_MANIFEST_SHA256}
            db.execute('INSERT INTO app_maintenance_candidates VALUES(?,?)', (value['candidate_id'], canonical(value)))
            return value
        return self._maintenance_command(user, body, 'candidate', apply)

    def maintenance_evaluate(self, user, body):
        _body(body, ('candidate_id', 'mode'))
        require_role(user, 'engineer')
        if body['mode'] not in ('replay', 'live'):
            raise WorkflowError('INVALID_REQUEST')
        bundle = _bundle()
        def apply(db):
            candidate = _read(db, 'app_maintenance_candidates', 'candidate_id', body['candidate_id'], 'MAINTENANCE_CANDIDATE_NOT_FOUND')
            _check_candidate(candidate)
            if body['mode'] == 'live' and not callable(getattr(self, 'maintenance_live_runner', None)):
                raise WorkflowError('MAINTENANCE_LIVE_DISABLED')
            if body['mode'] == 'replay' and not candidate['replay_compatible']:
                raise WorkflowError('MAINTENANCE_REPLAY_MISMATCH')
            if any(json.loads(r[0])['state'] == 'Running' for r in db.execute('SELECT payload FROM app_maintenance_jobs')):
                raise WorkflowError('MAINTENANCE_JOB_RUNNING')
            value = {'job_id': 'maintenance-' + uuid4().hex[:16], 'candidate_id': candidate['candidate_id'],
                     'configuration_digest': candidate['configuration_digest'], 'source_digest': bundle['source_digest'],
                     'labels_digest': bundle['labels_digest'], 'scorer_digest': _scorer_digest(),
                     'mode': body['mode'], 'created_at': _now(),
                     'completed_at': None, 'state': 'Running', 'passed': False,
                     'pricing': deepcopy(getattr(self, 'maintenance_pricing', None)),
                     'result': {'measurement_label': 'Live training evaluation' if body['mode'] == 'live' else 'Recorded training replay',
                                'metrics': {}, 'usage': None, 'elapsed_ms': None, 'cases': []}, 'attempts': []}
            if body['mode'] == 'replay':
                scored = score_training(bundle, bundle['replay'])
                value.update(state='Completed', passed=scored['passed'], completed_at=_now())
                value['result'].update(scored, usage=_usage(bundle['replay'].get('usage'), value['pricing']),
                                       elapsed_ms=bundle['replay'].get('elapsed_ms'),
                                       recorded_at=bundle['replay'].get('recorded_at'),
                                       recorded_version=bundle['replay']['version'],
                                       provenance='Retained provider outputs. No new provider calls were made.')
            db.execute('INSERT INTO app_maintenance_jobs VALUES(?,?)', (value['job_id'], canonical(value)))
            return value
        job = self._maintenance_command(user, body, 'evaluate', apply)
        if job['mode'] == 'live' and job['state'] == 'Running':
            # Start at most one thread for a persisted operation, even on replay.
            with self._maintenance_lock:
                with self._tx() as db:
                    current = _read(db, 'app_maintenance_jobs', 'job_id', job['job_id'], 'MAINTENANCE_JOB_NOT_FOUND')
                if current['state'] == 'Running' and job['job_id'] not in self._maintenance_threads:
                    thread = Thread(target=self._maintenance_run, args=(job['job_id'],), daemon=True)
                    self._maintenance_threads[job['job_id']] = thread
                    thread.start()
        return job

    def _maintenance_run(self, job_id):
        started = perf_counter()
        bundle = _bundle()
        with self._tx() as db:
            job = _read(db, 'app_maintenance_jobs', 'job_id', job_id, 'MAINTENANCE_JOB_NOT_FOUND')
            candidate = _read(db, 'app_maintenance_candidates', 'candidate_id', job['candidate_id'], 'MAINTENANCE_CANDIDATE_NOT_FOUND')
        def on_attempt(claim_id, phase, observation=None, usage=None):
            if claim_id not in bundle['train_ids']:
                raise WorkflowError('MAINTENANCE_CASE_NOT_FOUND')
            with self._tx() as db:
                current = _read(db, 'app_maintenance_jobs', 'job_id', job_id, 'MAINTENANCE_JOB_NOT_FOUND')
                attempt = next((a for a in current['attempts'] if a['claim_id'] == claim_id), None)
                if phase == 'Sending':
                    if attempt is not None:
                        raise WorkflowError('OUTCOME_UNKNOWN')
                    current['attempts'].append({'claim_id': claim_id, 'phase': phase, 'at': _now()})
                else:
                    if attempt is None:
                        raise WorkflowError('INVALID_REQUEST')
                    attempt.update(phase=phase, completed_at=_now(), observation=observation)
                    current['result']['usage'] = usage
                db.execute('UPDATE app_maintenance_jobs SET payload=? WHERE job_id=?', (canonical(current), job_id))
        try:
            _check_candidate(candidate)
            # The executor receives only source material and the candidate, never labels.
            batch = self.maintenance_live_runner(deepcopy(bundle['source_pack']), candidate, on_attempt)
            scored = score_training(bundle, batch)
            with self._tx() as db:
                current = _read(db, 'app_maintenance_jobs', 'job_id', job_id, 'MAINTENANCE_JOB_NOT_FOUND')
                usage = _usage(batch.get('usage'), current['pricing'])
                # Completion describes execution, while passing describes the
                # measured result. A returned abstention remains inspectable.
                current.update(state='Completed', passed=scored['passed'], completed_at=_now())
                current['result'].update(scored, usage=usage, elapsed_ms=round((perf_counter() - started) * 1000, 3),
                                         provider_configuration_digest=batch.get('provider_configuration_sha256'),
                                         effective_prompt_digest=batch.get('effective_prompt_sha256'),
                                         provenance='Fresh live provider extraction; expected labels used only after predictions returned.')
                db.execute('UPDATE app_maintenance_jobs SET payload=? WHERE job_id=?', (canonical(current), job_id))
                _event(db, 'evaluation_completed', 'maintenance-worker', job_id=job_id)
        except Exception:
            with self._tx() as db:
                current = _read(db, 'app_maintenance_jobs', 'job_id', job_id, 'MAINTENANCE_JOB_NOT_FOUND')
                uncertain = any(a['phase'] == 'Sending' for a in current['attempts'])
                current.update(state='OutcomeUnknown' if uncertain else 'Failed', passed=False, completed_at=_now(),
                               error='Evaluation did not finish. Retained attempts were not resent.')
                current['result']['elapsed_ms'] = round((perf_counter() - started) * 1000, 3)
                db.execute('UPDATE app_maintenance_jobs SET payload=? WHERE job_id=?', (canonical(current), job_id))
                _event(db, 'evaluation_interrupted', 'maintenance-worker', job_id=job_id)

    def maintenance_activate(self, user, body):
        _body(body, ('job_id', 'expected_generation'))
        def apply(db):
            release = json.loads(db.execute('SELECT payload FROM app_maintenance_release WHERE id=1').fetchone()[0])
            self._maintenance_generation(release, body['expected_generation'])
            job = _read(db, 'app_maintenance_jobs', 'job_id', body['job_id'], 'MAINTENANCE_JOB_NOT_FOUND')
            bundle = _bundle()
            candidate = _read(db, 'app_maintenance_candidates', 'candidate_id', job['candidate_id'], 'MAINTENANCE_CANDIDATE_NOT_FOUND')
            _check_candidate(candidate)
            if (job['state'] != 'Completed' or not job['passed'] or job['source_digest'] != bundle['source_digest']
                    or job['labels_digest'] != bundle['labels_digest'] or job.get('scorer_digest') != _scorer_digest()
                    or job['configuration_digest'] != candidate['configuration_digest']):
                raise WorkflowError('MAINTENANCE_EVALUATION_REQUIRED')
            if release['active_version'] == job['candidate_id'] and release.get('job_id') == job['job_id']:
                return release
            release.update(previous_version=release['active_version'], previous_job_id=release.get('job_id'),
                           previous_evidence_mode=release.get('evidence_mode', 'recorded'),
                           active_version=job['candidate_id'], job_id=job['job_id'], generation=release['generation'] + 1,
                           evidence_mode=job['mode'], activated_at=_now())
            db.execute('UPDATE app_maintenance_release SET payload=? WHERE id=1', (canonical(release),))
            return release
        return self._maintenance_command(user, body, 'activate', apply)

    @staticmethod
    def _maintenance_generation(release, expected):
        if type(expected) is not int or expected != release['generation']:
            raise WorkflowError('MAINTENANCE_RELEASE_CONFLICT')

    def maintenance_rollback(self, user, body):
        _body(body, ('expected_generation',))
        def apply(db):
            release = json.loads(db.execute('SELECT payload FROM app_maintenance_release WHERE id=1').fetchone()[0])
            self._maintenance_generation(release, body['expected_generation'])
            if not release['previous_version']:
                raise WorkflowError('MAINTENANCE_NO_PREVIOUS_VERSION')
            release.update(active_version=release['previous_version'], job_id=release.get('previous_job_id'),
                           previous_version=release['active_version'], previous_job_id=release.get('job_id'),
                           evidence_mode=release.get('previous_evidence_mode', 'recorded'),
                           previous_evidence_mode=release.get('evidence_mode', 'recorded'),
                           generation=release['generation'] + 1, activated_at=_now())
            db.execute('UPDATE app_maintenance_release SET payload=? WHERE id=1', (canonical(release),))
            return release
        return self._maintenance_command(user, body, 'rollback', apply)

    def maintenance_reset(self, user, body):
        _body(body)
        def apply(db):
            if any(json.loads(r[0])['state'] == 'Running' for r in db.execute('SELECT payload FROM app_maintenance_jobs')):
                raise WorkflowError('MAINTENANCE_JOB_RUNNING')
            release = json.loads(db.execute('SELECT payload FROM app_maintenance_release WHERE id=1').fetchone()[0])
            release = {'active_version': INITIAL_VERSION, 'previous_version': None, 'job_id': None,
                       'previous_job_id': None, 'generation': release['generation'] + 1, 'scope': 'training-demo',
                       'evidence_mode': 'recorded', 'previous_evidence_mode': None}
            db.execute('UPDATE app_maintenance_release SET payload=? WHERE id=1', (canonical(release),))
            db.execute('DELETE FROM app_maintenance_flags')
            return release
        return self._maintenance_command(user, body, 'reset', apply)

    def maintenance_case(self, user, claim_id, job_id=None):
        require_role(user, 'engineer')
        bundle = _bundle()
        if claim_id not in bundle['train_ids']:
            raise WorkflowError('MAINTENANCE_CASE_NOT_FOUND')
        with self._tx() as db:
            flags = [json.loads(r[0]) for r in db.execute('SELECT payload FROM app_maintenance_flags')]
            release = json.loads(db.execute('SELECT payload FROM app_maintenance_release WHERE id=1').fetchone()[0])
            selected_job = job_id or release.get('job_id')
            job = _read(db, 'app_maintenance_jobs', 'job_id', selected_job, 'MAINTENANCE_JOB_NOT_FOUND') if selected_job else None
        source = next(s for s in bundle['source_pack']['claims'] if s['claim_id'] == claim_id)
        baseline = next(s for s in bundle['baseline']['inputs'] if s['claim_id'] == claim_id)
        truth = bundle['labels'][claim_id]
        case = next((c for c in job['result']['cases'] if c['claim_id'] == claim_id), None) if job else None
        candidate = case.get('input', {}) if case else {}
        documents = []
        for name in dict.fromkeys(s['document'] for s in source.get('sections', [])):
            sections = [s for s in source['sections'] if s['document'] == name]
            documents.append({'document_id': name, 'name': Path(name).name, 'kind': sections[0].get('kind', 'source'),
                              'text': '\n\n'.join(s.get('text', '') for s in sections),
                              'pages': [{'page': s.get('page'), 'text': s.get('text', '')} for s in sections],
                              'original_available': name.lower().endswith('.pdf')})
        fields = []
        for field in MODEL_FIELDS:
            expected = truth['fields'][field]
            citations = candidate.get('citations', []) if case else baseline.get('citations', [])
            citation = next((c for c in citations if c.get('field') == field), None)
            expected_citation = next((c for c in truth.get('citations', []) if c.get('field') == field), None)
            fields.append({'field': field, 'label': FIELD_LABELS[field], 'baseline': baseline.get(field),
                           'candidate': candidate.get(field), 'expected': expected,
                           'baseline_correct': baseline.get(field) == expected,
                           'candidate_correct': candidate.get(field) == expected if case else None,
                           'citation': citation or expected_citation, 'expected_citation': expected_citation})
        baseline_calc = next(s for s in bundle['baseline']['claims'] if s['claim_id'] == claim_id)
        return {'claim_id': claim_id, 'flag': next((f for f in flags if f['claim_id'] == claim_id), None),
                'documents': documents, 'fields': fields, 'expected_amount': truth['amount'],
                'baseline_amount': baseline_calc.get('calculated_amount'),
                'candidate_amount': case.get('calculated_amount') if case else None,
                'candidate_state': job['state'] if job else None, 'job_id': selected_job,
                'active_version': release['active_version'], 'field_label_provenance': truth['provenance']}

    def maintenance_document(self, user, claim_id, document_id):
        require_role(user, 'engineer')
        from .maintenance_data import original_document
        try:
            return original_document(claim_id, document_id)
        except (ValueError, KeyError, FileNotFoundError):
            raise WorkflowError('MAINTENANCE_DOCUMENT_NOT_FOUND') from None
