"""Versioned feedback and actor-owned workspace state in Finance transactions."""
from datetime import datetime, timezone
import json
import math
import re

from .common import minimized_note, require_role, text
from poc.wayfarer_workflow.operations import finish_operation, reserve_operation
from poc.wayfarer_workflow.store import WorkflowError, canonical, fingerprint


PENDING_FLAG_STATES = ('New', 'Investigating', 'Confirmed', 'Fixing')
FLAG_STATES = (*PENDING_FLAG_STATES, 'Verified', 'Dismissed')
FLAG_CATEGORIES = ('missed_issue', 'incorrect_warning', 'wrong_fact', 'other')
ROOT_CAUSES = ('extraction', 'retrieval', 'policy', 'calculation', 'source_data', 'interface', 'other')
_TRANSITIONS = {
    'New': ('Investigating', 'Dismissed'),
    'Investigating': ('Confirmed', 'Dismissed'),
    'Confirmed': ('Fixing', 'Dismissed'),
    'Fixing': ('Verified', 'Dismissed'),
    'Verified': (), 'Dismissed': (),
}
_PREFERENCE_FIELDS = {'theme', 'density', 'text_size', 'queue', 'panel_context', 'documents', 'shortcuts'}
_DRAFT_FIELDS = {
    'flag': {'category', 'note', 'document_id', 'locator', 'return_reason'},
    'resolution': {'note', 'root_cause', 'verification_job_id', 'candidate_version'},
    'review_note': {'note', 'reason_code'},
}
_SCOPE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,255}\Z')


def _now():
    return datetime.now(timezone.utc).isoformat()


def _body(body, required, optional=()):
    if type(body) is not dict or not set(required) <= set(body) or set(body) - set(required) - set(optional):
        raise WorkflowError('INVALID_REQUEST')


def _version(value):
    if type(value) is not int or value < 1:
        raise WorkflowError('INVALID_REQUEST')
    return value


def _reserve(db, user, body, kind, scope):
    operation = reserve_operation(db, body['operation_key'], kind, user.actor_id, scope,
                                  {key: value for key, value in body.items() if key != 'operation_key'})
    if operation['new']:
        return None
    if operation['status'] != 'Complete':
        raise WorkflowError('OUTCOME_UNKNOWN' if operation['status'] == 'OutcomeUnknown' else 'OPERATION_IN_PROGRESS')
    return operation['result']


def _private_value(value, code, depth=0):
    if depth > 6:
        raise WorkflowError(code)
    if type(value) is dict:
        if len(value) > 100:
            raise WorkflowError(code)
        for key, item in value.items():
            if type(key) is not str or len(key) > 256:
                raise WorkflowError(code)
            normalized = key.lower().replace('-', '_')
            if (any(word in normalized for word in ('password', 'secret', 'credential', 'consent'))
                    or normalized in {'cookie', 'csrf_token', 'session_token', 'access_token', 'refresh_token',
                                      'api_key', 'authorization', 'source_summary', 'projection',
                                      'claimed_amount', 'calculated_amount', 'note', 'notes'}):
                raise WorkflowError(code)
            _private_value(item, code, depth + 1)
    elif type(value) is list:
        if len(value) > 100:
            raise WorkflowError(code)
        for item in value:
            _private_value(item, code, depth + 1)
    elif type(value) is str:
        if len(value) > 512 or any(ord(char) < 32 for char in value):
            raise WorkflowError(code)
    elif value is not None and type(value) not in (bool, int, float):
        raise WorkflowError(code)
    elif type(value) is float and not math.isfinite(value):
        raise WorkflowError(code)


def _preferences_value(value):
    code = 'INVALID_PREFERENCES'
    if type(value) is not dict or set(value) - _PREFERENCE_FIELDS:
        raise WorkflowError(code)
    _private_value(value, code)
    if 'theme' in value and value['theme'] not in ('light', 'dark', 'system'):
        raise WorkflowError(code)
    if 'density' in value and value['density'] not in ('compact', 'comfortable'):
        raise WorkflowError(code)
    if 'text_size' in value and not (value['text_size'] in ('small', 'normal', 'default', 'large')
                                     or type(value['text_size']) is int and 12 <= value['text_size'] <= 20):
        raise WorkflowError(code)
    if any(key in value and type(value[key]) is not dict for key in ('queue', 'panel_context', 'documents')):
        raise WorkflowError(code)
    if 'shortcuts' in value and type(value['shortcuts']) not in (dict, bool):
        raise WorkflowError(code)
    encoded = canonical(value)
    if len(encoded.encode()) > 16_384:
        raise WorkflowError(code)
    return encoded


def _draft_scope(user, kind, scope):
    if type(kind) is not str or kind not in _DRAFT_FIELDS or type(scope) is not str or not _SCOPE.fullmatch(scope):
        raise WorkflowError('INVALID_DRAFT')
    require_role(user, 'engineer' if kind == 'resolution' else 'finance')


def _draft_value(kind, value):
    if type(value) is not dict or set(value) - _DRAFT_FIELDS[kind]:
        raise WorkflowError('INVALID_DRAFT')
    result = {}
    try:
        for key, item in value.items():
            if type(item) is not str:
                raise WorkflowError('INVALID_DRAFT')
            if key == 'note':
                result[key] = minimized_note(item) if item.strip() else ''
            else:
                result[key] = text(item, maximum=256, empty=True)
        if result.get('category') and result['category'] not in FLAG_CATEGORIES:
            raise WorkflowError('INVALID_DRAFT')
        if result.get('root_cause') and result['root_cause'] not in ROOT_CAUSES:
            raise WorkflowError('INVALID_DRAFT')
        encoded = canonical(result)
        if len(encoded.encode()) > 4096:
            raise WorkflowError('INVALID_DRAFT')
        return encoded
    except WorkflowError:
        raise WorkflowError('INVALID_DRAFT') from None


class FeedbackMixin:
    @staticmethod
    def initialize_feedback(db):
        db.execute('''CREATE TABLE IF NOT EXISTS app_flags(
            flag_id TEXT PRIMARY KEY,run_id TEXT NOT NULL,claim_id TEXT NOT NULL,
            claim_revision INTEGER NOT NULL,actor_id TEXT NOT NULL,category TEXT NOT NULL,
            note TEXT NOT NULL,document_id TEXT NOT NULL,locator TEXT NOT NULL,
            snapshot TEXT NOT NULL,state TEXT NOT NULL,root_cause TEXT,version INTEGER NOT NULL,
            created_at TEXT NOT NULL,updated_at TEXT NOT NULL,resolution TEXT NOT NULL,
            verification_job_id TEXT,candidate_version TEXT)''')
        db.execute('''CREATE INDEX IF NOT EXISTS app_flags_scope
            ON app_flags(run_id,claim_id,state)''')
        db.execute('''CREATE TABLE IF NOT EXISTS app_flag_events(
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,flag_id TEXT NOT NULL,actor_id TEXT NOT NULL,
            from_state TEXT,to_state TEXT NOT NULL,note TEXT NOT NULL,at TEXT NOT NULL,
            version INTEGER NOT NULL,kind TEXT NOT NULL,candidate_version TEXT,verification_job_id TEXT)''')
        db.execute('''CREATE TABLE IF NOT EXISTS app_feedback_candidates(
            candidate_id TEXT PRIMARY KEY,flag_id TEXT NOT NULL UNIQUE,run_id TEXT NOT NULL,
            claim_id TEXT NOT NULL,snapshot TEXT NOT NULL,state TEXT NOT NULL,label TEXT,
            created_by TEXT NOT NULL,created_at TEXT NOT NULL)''')
        db.execute('''CREATE TABLE IF NOT EXISTS app_preferences(
            actor_id TEXT PRIMARY KEY,version INTEGER NOT NULL,value TEXT NOT NULL,updated_at TEXT NOT NULL)''')
        db.execute('''CREATE TABLE IF NOT EXISTS app_drafts(
            actor_id TEXT NOT NULL,kind TEXT NOT NULL,scope TEXT NOT NULL,version INTEGER NOT NULL,
            value TEXT NOT NULL,revision_token TEXT,updated_at TEXT NOT NULL,
            PRIMARY KEY(actor_id,kind,scope))''')

    @staticmethod
    def _feedback_row(db, user, flag_id):
        row = db.execute('SELECT * FROM app_flags WHERE flag_id=?', (text(flag_id, maximum=256),)).fetchone()
        if row is None:
            raise WorkflowError('FLAG_NOT_FOUND')
        if user.role == 'finance' and row['actor_id'] != user.actor_id:
            raise WorkflowError('PERMISSION_DENIED')
        return dict(row)

    @staticmethod
    def _feedback_view(db, user, row):
        result = dict(row)
        result['snapshot'] = json.loads(row['snapshot'])
        result['context'] = result['snapshot']
        result['id'] = row['flag_id']
        result['pending'] = row['state'] in PENDING_FLAG_STATES
        result['allowed_transitions'] = list(_TRANSITIONS[row['state']]) if user.role == 'engineer' else []
        result['history'] = [dict(event) for event in db.execute(
            'SELECT * FROM app_flag_events WHERE flag_id=? ORDER BY sequence', (row['flag_id'],))]
        candidate = db.execute('SELECT candidate_id FROM app_feedback_candidates WHERE flag_id=?', (row['flag_id'],)).fetchone()
        result['queued_for_evaluation'] = candidate is not None
        result['evaluation_candidate_id'] = candidate['candidate_id'] if candidate else None
        return result

    @staticmethod
    def _feedback_event(db, flag_id, user, previous, current, note, at, version,
                        kind='TRANSITION', candidate_version=None, verification_job_id=None):
        db.execute('''INSERT INTO app_flag_events
            (flag_id,actor_id,from_state,to_state,note,at,version,kind,candidate_version,verification_job_id)
            VALUES(?,?,?,?,?,?,?,?,?,?)''',
                   (flag_id, user.actor_id, previous, current, note, at, version, kind, candidate_version, verification_job_id))

    def list_flags(self, user, query=None):
        require_role(user, 'finance', 'engineer')
        query = {} if query is None else query
        if type(query) is not dict or set(query) - {'state', 'category', 'search', 'root_cause'}:
            raise WorkflowError('INVALID_REQUEST')
        state = text(query.get('state', ''), maximum=40, empty=True)
        category = text(query.get('category', ''), maximum=40, empty=True)
        cause = text(query.get('root_cause', ''), maximum=40, empty=True)
        search = text(query.get('search', ''), maximum=200, empty=True).lower()
        if (state not in ('', 'all', 'pending', *FLAG_STATES) or category not in ('', 'all', *FLAG_CATEGORIES)
                or cause not in ('', 'all', *ROOT_CAUSES)):
            raise WorkflowError('INVALID_REQUEST')
        with self._tx() as db:
            rows = db.execute('SELECT * FROM app_flags ORDER BY created_at DESC,flag_id').fetchall()
            result = []
            for row in rows:
                if user.role == 'finance' and row['actor_id'] != user.actor_id:
                    continue
                if state == 'pending' and row['state'] not in PENDING_FLAG_STATES:
                    continue
                if state not in ('', 'all', 'pending') and row['state'] != state:
                    continue
                if category not in ('', 'all') and row['category'] != category:
                    continue
                if cause not in ('', 'all') and row['root_cause'] != cause:
                    continue
                if search and search not in ' '.join(str(row[field] or '') for field in ('flag_id', 'claim_id', 'category', 'root_cause', 'note')).lower():
                    continue
                result.append(self._feedback_view(db, user, row))
            return result

    def flag_detail(self, user, flag_id):
        require_role(user, 'finance', 'engineer')
        with self._tx() as db:
            return self._feedback_view(db, user, self._feedback_row(db, user, flag_id))

    def create_flag(self, user, body):
        require_role(user, 'finance')
        _body(body, {'run_id', 'claim_id', 'expected_revision', 'category', 'note', 'document_id', 'locator', 'operation_key'}, {'return_reason'})
        run_id, claim_id = text(body['run_id'], maximum=256), text(body['claim_id'], maximum=256)
        document_id = '' if body['document_id'] is None else text(body['document_id'], maximum=256, empty=True)
        locator = '' if body['locator'] is None else text(body['locator'], maximum=256, empty=True)
        if body['category'] not in FLAG_CATEGORIES:
            raise WorkflowError('INVALID_FLAG_CATEGORY')
        note = minimized_note(body['note'])
        reason = text(body['return_reason'], maximum=80) if 'return_reason' in body else None
        with self._tx() as db:
            replay = _reserve(db, user, body, 'APP_FLAG_CREATE', {'run_id': run_id, 'claim_ids': [claim_id]})
            if replay is not None:
                return replay
            snapshot = self._flag_snapshot(db, user, run_id, claim_id, body['expected_revision'], document_id, locator)
            document_id = snapshot.get('document_id') or ''
            locator = snapshot.get('locator') or ''
            duplicate = db.execute('''SELECT 1 FROM app_flags WHERE actor_id=? AND run_id=? AND claim_id=?
                AND claim_revision=? AND category=? AND document_id=? AND locator=?
                AND state IN ('New','Investigating','Confirmed','Fixing')''',
                                   (user.actor_id, run_id, claim_id, snapshot['revision'], body['category'], document_id, locator)).fetchone()
            if duplicate:
                raise WorkflowError('DUPLICATE_FLAG')
            at = _now()
            flag_id = 'flag-' + fingerprint([user.actor_id, body['operation_key']])[:24]
            db.execute('INSERT INTO app_flags VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (flag_id, run_id, claim_id, snapshot['revision'], user.actor_id, body['category'], note,
                        document_id, locator, canonical(snapshot), 'New', None, 1, at, at, '', None, None))
            self._feedback_event(db, flag_id, user, None, 'New', note, at, 1, 'CREATED')
            if reason is not None:
                self._return_in_transaction(db, user, run_id, claim_id, body['expected_revision'], reason)
            self._audit(db, run_id, 'FLAG_CREATED', user, {'flag_id': flag_id, 'claim_ids': [claim_id], 'category': body['category']})
            result = {'flag': self._feedback_view(db, user, self._feedback_row(db, user, flag_id)),
                      'claim': self._claim(db, run_id, claim_id), 'returned': reason is not None}
            finish_operation(db, body['operation_key'], result)
            return result

    def transition_flag(self, user, body):
        require_role(user, 'engineer')
        _body(body, {'flag_id', 'expected_version', 'to_state', 'note', 'operation_key'},
              {'root_cause', 'verification_job_id', 'candidate_version'})
        expected = _version(body['expected_version'])
        target = body['to_state']
        if type(target) is not str or target not in FLAG_STATES:
            raise WorkflowError('INVALID_FLAG_TRANSITION')
        note = (text(body['note'], maximum=1200, empty=True) if target == 'Investigating' else minimized_note(body['note']))
        if note:
            note = minimized_note(note)
        cause = body.get('root_cause') or None
        if cause is not None and cause not in ROOT_CAUSES:
            raise WorkflowError('INVALID_ROOT_CAUSE')
        with self._tx() as db:
            row = self._feedback_row(db, user, body['flag_id'])
            replay = _reserve(db, user, body, 'APP_FLAG_TRANSITION', {'run_id': row['run_id'], 'claim_ids': [row['claim_id']]})
            if replay is not None:
                return replay
            if row['version'] != expected:
                raise WorkflowError('STALE_FLAG')
            if target not in _TRANSITIONS[row['state']]:
                raise WorkflowError('INVALID_FLAG_TRANSITION')
            candidate = row['candidate_version']
            if target == 'Fixing':
                candidate = text(body.get('candidate_version'), maximum=256)
                if not db.execute('SELECT 1 FROM app_configurations WHERE version=?', (candidate,)).fetchone():
                    raise WorkflowError('INVALID_CONFIGURATION')
            elif 'candidate_version' in body and body['candidate_version'] != candidate:
                raise WorkflowError('INVALID_CONFIGURATION')
            job_id = row['verification_job_id']
            if target == 'Verified':
                job_id = body.get('verification_job_id')
                flag = self._feedback_view(db, user, row)
                flag['root_cause'] = cause or row['root_cause']
                if type(job_id) is not str or not self._verification_ok(db, flag, job_id):
                    raise WorkflowError('VERIFICATION_REQUIRED')
            at, version = _now(), row['version'] + 1
            db.execute('''UPDATE app_flags SET state=?,root_cause=?,version=?,updated_at=?,resolution=?,
                verification_job_id=?,candidate_version=? WHERE flag_id=?''',
                       (target, cause or row['root_cause'], version, at, note if target != 'Investigating' else row['resolution'],
                        job_id, candidate, row['flag_id']))
            self._feedback_event(db, row['flag_id'], user, row['state'], target, note, at, version,
                                 candidate_version=candidate, verification_job_id=job_id)
            self._audit(db, row['run_id'], 'FLAG_TRANSITION', user,
                        {'flag_id': row['flag_id'], 'claim_ids': [row['claim_id']], 'to_state': target,
                         'root_cause': cause or row['root_cause'], 'verification_job_id': job_id})
            result = {'flag': self._feedback_view(db, user, self._feedback_row(db, user, row['flag_id']))}
            finish_operation(db, body['operation_key'], result)
            return result

    def queue_flag_candidate(self, user, body):
        require_role(user, 'engineer')
        _body(body, {'flag_id', 'expected_version', 'operation_key'})
        expected = _version(body['expected_version'])
        with self._tx() as db:
            row = self._feedback_row(db, user, body['flag_id'])
            replay = _reserve(db, user, body, 'APP_FLAG_CANDIDATE', {'run_id': row['run_id'], 'claim_ids': [row['claim_id']]})
            if replay is not None:
                return replay
            if row['version'] != expected:
                raise WorkflowError('STALE_FLAG')
            if row['state'] not in ('Confirmed', 'Fixing', 'Verified'):
                raise WorkflowError('FLAG_NOT_CONFIRMED')
            candidate = db.execute('SELECT * FROM app_feedback_candidates WHERE flag_id=?', (row['flag_id'],)).fetchone()
            if candidate is None:
                at, version = _now(), row['version'] + 1
                candidate_id = 'feedback-' + fingerprint(row['flag_id'])[:24]
                db.execute('INSERT INTO app_feedback_candidates VALUES(?,?,?,?,?,?,?,?,?)',
                           (candidate_id, row['flag_id'], row['run_id'], row['claim_id'], row['snapshot'],
                            'Unlabeled', None, user.actor_id, at))
                db.execute('UPDATE app_flags SET version=?,updated_at=? WHERE flag_id=?', (version, at, row['flag_id']))
                self._feedback_event(db, row['flag_id'], user, row['state'], row['state'], '', at, version, 'EVAL_CANDIDATE_QUEUED')
                self._audit(db, row['run_id'], 'FLAG_CANDIDATE_QUEUED', user,
                            {'flag_id': row['flag_id'], 'candidate_id': candidate_id, 'claim_ids': [row['claim_id']]})
                candidate = db.execute('SELECT * FROM app_feedback_candidates WHERE flag_id=?', (row['flag_id'],)).fetchone()
            candidate = dict(candidate)
            candidate['snapshot'] = json.loads(candidate['snapshot'])
            result = {'candidate': candidate, 'flag': self._feedback_view(db, user, self._feedback_row(db, user, row['flag_id']))}
            finish_operation(db, body['operation_key'], result)
            return result

    def preferences(self, user):
        require_role(user, 'finance', 'engineer')
        with self._tx() as db:
            db.execute('INSERT OR IGNORE INTO app_preferences VALUES(?,1,?,?)', (user.actor_id, '{}', _now()))
            row = db.execute('SELECT * FROM app_preferences WHERE actor_id=?', (user.actor_id,)).fetchone()
            return {'version': row['version'], 'value': json.loads(row['value'])}

    def save_preferences(self, user, body):
        require_role(user, 'finance', 'engineer')
        _body(body, {'expected_version', 'value', 'operation_key'})
        expected, encoded = _version(body['expected_version']), _preferences_value(body['value'])
        with self._tx() as db:
            replay = _reserve(db, user, body, 'APP_PREFERENCES', {'actor_id': user.actor_id})
            if replay is not None:
                return replay
            db.execute('INSERT OR IGNORE INTO app_preferences VALUES(?,1,?,?)', (user.actor_id, '{}', _now()))
            row = db.execute('SELECT version FROM app_preferences WHERE actor_id=?', (user.actor_id,)).fetchone()
            if row['version'] != expected:
                raise WorkflowError('STALE_PREFERENCES')
            db.execute('UPDATE app_preferences SET version=?,value=?,updated_at=? WHERE actor_id=?',
                       (expected + 1, encoded, _now(), user.actor_id))
            result = {'version': expected + 1, 'value': json.loads(encoded)}
            finish_operation(db, body['operation_key'], result)
            return result

    def draft(self, user, kind, scope):
        require_role(user, 'finance', 'engineer')
        _draft_scope(user, kind, scope)
        with self._tx() as db:
            db.execute('INSERT OR IGNORE INTO app_drafts VALUES(?,?,?,1,?,NULL,?)',
                       (user.actor_id, kind, scope, '{}', _now()))
            row = db.execute('SELECT * FROM app_drafts WHERE actor_id=? AND kind=? AND scope=?',
                             (user.actor_id, kind, scope)).fetchone()
            return {'version': row['version'], 'value': json.loads(row['value']), 'revision_token': row['revision_token']}

    def save_draft(self, user, body):
        require_role(user, 'finance', 'engineer')
        _body(body, {'kind', 'scope', 'expected_version', 'value', 'operation_key'}, {'revision_token'})
        kind, scope = body['kind'], body['scope']
        _draft_scope(user, kind, scope)
        expected, encoded = _version(body['expected_version']), _draft_value(kind, body['value'])
        if body.get('revision_token') is not None:
            text(body['revision_token'], maximum=256)
        with self._tx() as db:
            replay = _reserve(db, user, body, 'APP_DRAFT', {'actor_id': user.actor_id, 'kind': kind, 'scope': scope})
            if replay is not None:
                return replay
            db.execute('INSERT OR IGNORE INTO app_drafts VALUES(?,?,?,1,?,NULL,?)',
                       (user.actor_id, kind, scope, '{}', _now()))
            row = db.execute('SELECT * FROM app_drafts WHERE actor_id=? AND kind=? AND scope=?',
                             (user.actor_id, kind, scope)).fetchone()
            if row['version'] != expected:
                raise WorkflowError('STALE_DRAFT')
            token = body.get('revision_token', row['revision_token'])
            db.execute('UPDATE app_drafts SET version=?,value=?,revision_token=?,updated_at=? WHERE actor_id=? AND kind=? AND scope=?',
                       (expected + 1, encoded, token, _now(), user.actor_id, kind, scope))
            result = {'version': expected + 1, 'value': json.loads(encoded), 'revision_token': token}
            finish_operation(db, body['operation_key'], result)
            return result
