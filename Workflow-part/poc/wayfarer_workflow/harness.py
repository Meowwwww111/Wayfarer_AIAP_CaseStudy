"""Authoritative local Finance harness for the supplied fictional benchmark.

The host owns admission and identities. Models cannot choose roles, approve,
write financial state or execute payments. Import/release are manual evidence
records, not Accounting API calls. Claim revisions and batch contents are immutable.
"""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from .exports import SYNTHETIC_TEMPLATE, build_workbook, validate_workbook
from .identity import IDENTITY_MODE, authorize
from .operations import initialize_operations, reserve_operation, finish_operation, get_operation
from .rules import calculate_batch
from .families import reconcile_family
from .store import WorkflowError, canonical, fingerprint


REASONS = frozenset({'EVIDENCE_CORRECTION', 'EVIDENCE_REQUIRED', 'POLICY_REVIEW',
    'DUPLICATE_CLAIM', 'OTHER_REVIEW', 'REFERENCE_CHANGE', 'STATUS_RECONCILIATION', 'OPS_REVIEW'})
_PATCH_FIELDS = frozenset({'days', 'hr_status', 'scheduled_departure', 'rooming_guests',
                          'claimed_amount', 'ops_status', 'ops_daily_rate', 'ops_total'})
_DIGEST = re.compile(r'[a-f0-9]{64}\Z')
_REF = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}\Z')


def _now():
    return datetime.now(timezone.utc).isoformat()


def _reason(value):
    if not isinstance(value, str) or value not in REASONS:
        raise WorkflowError('REASON_REQUIRED')
    return value


def _references(context):
    fields = ('policy_version', 'policy_digest', 'policy_approved', 'hr_version', 'hr_digest',
              'evidence_version', 'currency', 'rounding', 'classification', 'applicability')
    return {**{key: context.get(key) for key in fields}, 'context_digest': fingerprint(context)}


def _checked_patch(patch):
    if type(patch) is not dict or not patch or set(patch) - _PATCH_FIELDS:
        raise WorkflowError('INVALID_CORRECTION')
    for key, value in patch.items():
        if value is None:
            continue
        if key in ('days', 'rooming_guests'):
            if type(value) is not int or not 0 <= value <= 10000 or key == 'days' and value == 0:
                raise WorkflowError('INVALID_CORRECTION')
        elif key in ('hr_status', 'ops_status'):
            if value not in ('staff', 'freelancer') or type(value) is not str:
                raise WorkflowError('INVALID_CORRECTION')
        elif key == 'scheduled_departure':
            if type(value) is not str or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', value):
                raise WorkflowError('INVALID_CORRECTION')
        elif type(value) is not str or not re.fullmatch(r'(?:0|[1-9][0-9]{0,8})\.[0-9]{2}', value):
            raise WorkflowError('INVALID_CORRECTION')
    return deepcopy(patch)


class FinanceHarness:
    def __init__(self, path, authority=None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.authority = authority
        with self._transaction() as db:
            db.execute('CREATE TABLE IF NOT EXISTS h_runs(run_id TEXT PRIMARY KEY,import_fp TEXT NOT NULL,context TEXT NOT NULL,created_at TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS h_revisions(run_id TEXT,claim_id TEXT,revision INTEGER,payload TEXT NOT NULL,material_fp TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(run_id,claim_id,revision))')
            db.execute('CREATE TABLE IF NOT EXISTS h_claims(run_id TEXT,claim_id TEXT,revision INTEGER,state TEXT NOT NULL,state_version INTEGER NOT NULL,hold INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(run_id,claim_id))')
            db.execute('CREATE TABLE IF NOT EXISTS h_validations(run_id TEXT,claim_id TEXT,revision INTEGER,context_digest TEXT,result TEXT NOT NULL,PRIMARY KEY(run_id,claim_id,revision,context_digest))')
            db.execute('CREATE TABLE IF NOT EXISTS h_batches(batch_id TEXT PRIMARY KEY,run_id TEXT NOT NULL,digest TEXT NOT NULL,snapshot TEXT NOT NULL,state TEXT NOT NULL,approval TEXT,decision TEXT,created_at TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS h_members(batch_id TEXT,run_id TEXT,claim_id TEXT,revision INTEGER,PRIMARY KEY(batch_id,claim_id))')
            db.execute('CREATE TABLE IF NOT EXISTS h_exports(batch_id TEXT PRIMARY KEY,operation_key TEXT UNIQUE,path TEXT NOT NULL,file_digest TEXT NOT NULL,status TEXT NOT NULL,validation TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS h_downstream(sequence INTEGER PRIMARY KEY AUTOINCREMENT,batch_id TEXT NOT NULL,event TEXT NOT NULL,evidence_ref TEXT NOT NULL,actor_id TEXT NOT NULL,recorded_at TEXT NOT NULL,UNIQUE(batch_id,evidence_ref))')
            db.execute('CREATE TABLE IF NOT EXISTS h_audit(sequence INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT NOT NULL,action TEXT NOT NULL,actor_id TEXT NOT NULL,at TEXT NOT NULL,metadata TEXT NOT NULL,previous_hash TEXT NOT NULL,event_hash TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS h_family_holds(run_id TEXT,claim_id TEXT,peer_id TEXT,PRIMARY KEY(run_id,claim_id,peer_id))')
            initialize_operations(db)

    @contextmanager
    def _transaction(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException as error:
            db.rollback()
            if isinstance(error, sqlite3.Error):
                raise WorkflowError('STATE_UNAVAILABLE') from None
            raise
        finally:
            db.close()

    @staticmethod
    def _context(db, run_id):
        row = db.execute('SELECT context FROM h_runs WHERE run_id=?', (run_id,)).fetchone()
        if row is None:
            raise WorkflowError('RUN_NOT_FOUND')
        return json.loads(row['context'])

    @staticmethod
    def _audit(db, run_id, action, principal, metadata):
        prior = db.execute('SELECT event_hash FROM h_audit ORDER BY sequence DESC LIMIT 1').fetchone()
        previous = prior['event_hash'] if prior else '0' * 64
        at = _now()
        record = {'run_id': run_id, 'action': action, 'actor_id': principal.actor_id, 'at': at,
                  'metadata': metadata, 'previous_hash': previous}
        db.execute('INSERT INTO h_audit(run_id,action,actor_id,at,metadata,previous_hash,event_hash) VALUES(?,?,?,?,?,?,?)',
                   (run_id, action, principal.actor_id, at, canonical(metadata), previous, fingerprint(record)))

    @staticmethod
    def _claim(db, run_id, claim_id, *, reconcile=True):
        row = db.execute('''SELECT c.*,r.payload,r.material_fp FROM h_claims c JOIN h_revisions r
            ON c.run_id=r.run_id AND c.claim_id=r.claim_id AND c.revision=r.revision
            WHERE c.run_id=? AND c.claim_id=?''', (run_id, claim_id)).fetchone()
        if row is None:
            raise WorkflowError('CLAIM_NOT_FOUND')
        payload = json.loads(row['payload'])
        context = FinanceHarness._context(db, run_id)
        validation = db.execute('SELECT result FROM h_validations WHERE run_id=? AND claim_id=? AND revision=? AND context_digest=?',
                                (run_id, claim_id, row['revision'], fingerprint(context))).fetchone()
        calculation = json.loads(validation['result']) if validation else None
        token_parts = [run_id, claim_id, row['revision'], row['material_fp'], row['state'], row['state_version']]
        result = {'claim_id': claim_id, 'tour_code': payload['input']['tour_code'], 'revision': row['revision'],
                  'revision_token': fingerprint(token_parts), 'material_fingerprint': row['material_fp'], 'state': row['state'],
                  'input': payload['input'], 'calculation': calculation,
                  'source_versions': payload['source_versions'], 'manual_fields': payload.get('manual_fields', []),
                  'reconciliation_required': bool(row['hold']), 'related_claim_ids': []}
        if not reconcile:
            return result
        peers = [r['peer_id'] for r in db.execute(
            'SELECT peer_id FROM h_family_holds WHERE run_id=? AND claim_id=? ORDER BY peer_id', (run_id, claim_id))]
        if not peers:
            return result
        family, contexts, missing = {claim_id: result}, {claim_id: context}, []
        for peer in peers:
            rows = db.execute('SELECT run_id FROM h_claims WHERE claim_id=?', (peer,)).fetchall()
            if len(rows) != 1:
                missing.append(peer)
                continue
            family[peer] = FinanceHarness._claim(db, rows[0]['run_id'], peer, reconcile=False)
            contexts[peer] = FinanceHarness._context(db, rows[0]['run_id'])
        family_digest = fingerprint({'members': {cid: [c['material_fingerprint'], contexts[cid],
                                      c['calculation'], c['reconciliation_required']] for cid, c in family.items()},
                                     'missing': missing})
        result['material_fingerprint'] = fingerprint([row['material_fp'], family_digest])
        result['revision_token'] = fingerprint(token_parts + [family_digest])
        result['related_claim_ids'] = peers
        if calculation is not None:
            complete = not missing and all(c['calculation'] is not None for c in family.values())
            consistent_policy = all(c['policy'] == context['policy'] and c.get('policy_approved') is True
                                    and c.get('currency') == 'SGD' and c.get('rounding') == 'exact_cents'
                                    and c.get('applicability') == 'pack_bound' for c in contexts.values())
            consistent_policy = consistent_policy and all(c['calculation'] and c['calculation']['status'] != 'PolicyBlocked' for c in family.values())
            if complete and consistent_policy:
                inputs = []
                for cid, entry in family.items():
                    value = deepcopy(entry['input'])
                    if 'hr_status' not in entry['manual_fields']:
                        value['hr_status'] = contexts[cid]['hr_statuses'].get(value['tour_leader_id'])
                    inputs.append(value)
                calculation = reconcile_family(inputs, context['policy'])[claim_id]
            else:
                calculation = deepcopy(calculation)
                calculation.update(status='NeedsInformation', calculated_amount=None, delta=None, line_items=[],
                                   reasons=sorted(set(calculation['reasons'] + ['INCOMPLETE_CLAIM_FAMILY'])))
            result['calculation'] = calculation
            preserve_state = row['state'] in ('ExtractedUnverified', 'Approved', 'Exported', 'Rejected', 'Returned')
            if row['state'] == 'AwaitingApproval':
                preserve_state = db.execute("SELECT 1 FROM h_members m JOIN h_batches b ON b.batch_id=m.batch_id WHERE m.run_id=? AND m.claim_id=? AND b.state='AwaitingApproval'", (run_id, claim_id)).fetchone() is not None
            if not preserve_state:
                result['state'] = calculation['status']
        result['reconciliation_required'] = (any(c['reconciliation_required'] for c in family.values())
            or not result['calculation'] or result['calculation']['status'] not in ('ReviewReady', 'Superseded'))
        return result

    @staticmethod
    def _expected(claim, expected):
        if not (type(expected) is int and expected == claim['revision']
                or type(expected) is str and expected == claim['revision_token']):
            raise WorkflowError('STALE_REVISION')

    @staticmethod
    def _state(db, run_id, claim_id, state):
        db.execute('UPDATE h_claims SET state=?,state_version=state_version+1 WHERE run_id=? AND claim_id=?', (state, run_id, claim_id))

    @staticmethod
    def _replay(operation):
        if operation['new']:
            return None
        if operation['status'] == 'Complete':
            return operation['result']
        raise WorkflowError('OUTCOME_UNKNOWN' if operation['status'] == 'OutcomeUnknown' else 'OPERATION_IN_PROGRESS')

    def _append_revision(self, db, run_id, claim_id, value, context, principal, reason, *, manual_fields=(), calculation=None):
        row = db.execute('SELECT revision FROM h_claims WHERE run_id=? AND claim_id=?', (run_id, claim_id)).fetchone()
        revision = row['revision'] + 1 if row else 1
        value = deepcopy(value)
        value['input_fingerprint'] = fingerprint({'input': {k: v for k, v in value.items() if k != 'input_fingerprint'},
                                                'revision': revision, 'context': fingerprint(context)})
        payload = {'input': value, 'source_versions': _references(context), 'actor_id': principal.actor_id,
                   'reason_code': reason, 'manual_fields': sorted(manual_fields)}
        state = calculation['status'] if calculation else 'ExtractedUnverified'
        db.execute('INSERT INTO h_revisions VALUES(?,?,?,?,?,?)', (run_id, claim_id, revision, canonical(payload), fingerprint(payload), _now()))
        if row:
            db.execute('UPDATE h_claims SET revision=?,state=?,state_version=state_version+1 WHERE run_id=? AND claim_id=?', (revision, state, run_id, claim_id))
        else:
            db.execute('INSERT INTO h_claims VALUES(?,?,?,?,?,0)', (run_id, claim_id, revision, state, 1))
        if calculation is not None:
            calculation = deepcopy(calculation)
            calculation['input_fingerprint'] = value['input_fingerprint']
            db.execute('INSERT INTO h_validations VALUES(?,?,?,?,?)', (run_id, claim_id, revision, fingerprint(context), canonical(calculation)))

    def import_batch(self, batch, principal, operation_key):
        authorize(principal, 'intake')
        if type(batch) is not dict or type(batch.get('inputs')) is not list or any(type(c) is not dict for c in batch['inputs']):
            raise WorkflowError('INVALID_BATCH')
        run_id = batch.get('run_id')
        claim_ids = [c.get('claim_id') for c in batch['inputs']]
        authorize(principal, 'intake', run_id, claim_ids)
        if self.authority is None:
            raise WorkflowError('ADMISSION_AUTHORITY_REQUIRED')
        admitted = self.authority.admit(batch)
        run_id = admitted['run_id']
        context = admitted['context']
        with self._transaction() as db:
            operation = reserve_operation(db, operation_key, 'IMPORT', principal.actor_id,
                                          {'run_id': run_id, 'claim_ids': claim_ids}, {'batch': fingerprint(admitted)})
            replay = self._replay(operation)
            if replay is not None:
                return replay
            current = db.execute('SELECT import_fp FROM h_runs WHERE run_id=?', (run_id,)).fetchone()
            if current:
                if current['import_fp'] != fingerprint(admitted):
                    raise WorkflowError('RUN_CONFLICT')
            else:
                if any(db.execute('SELECT 1 FROM h_claims WHERE claim_id=?', (claim_id,)).fetchone() for claim_id in claim_ids):
                    raise WorkflowError('CLAIM_ALREADY_ADMITTED')
                db.execute('INSERT INTO h_runs VALUES(?,?,?,?)', (run_id, fingerprint(admitted), canonical(context), _now()))
                results = {c['claim_id']: c for c in admitted['claims']}
                for value in admitted['inputs']:
                    self._append_revision(db, run_id, value['claim_id'], value, context, principal, 'ADMITTED', calculation=results[value['claim_id']])
                self._audit(db, run_id, 'IMPORT', principal, {'claim_ids': claim_ids, 'source_version': context['evidence_version']})
            result = {'run_id': run_id, 'claim_count': len(claim_ids), 'identity_mode': IDENTITY_MODE}
            finish_operation(db, operation_key, result)
            return result

    def _batch(self, db, batch_id):
        row = db.execute('SELECT * FROM h_batches WHERE batch_id=?', (batch_id,)).fetchone()
        if row is None:
            raise WorkflowError('BATCH_NOT_FOUND')
        result = json.loads(row['snapshot'])
        result.update(state=row['state'], approval=json.loads(row['approval']) if row['approval'] else None,
                      decision=json.loads(row['decision']) if row['decision'] else None)
        result['downstream'] = [dict(e) for e in db.execute('SELECT event,evidence_ref,actor_id,recorded_at FROM h_downstream WHERE batch_id=? ORDER BY sequence', (batch_id,))]
        return result

    @staticmethod
    def _batch_scope(principal, action, batch):
        return authorize(principal, action, batch['run_id'], [m['claim_id'] for m in batch['members']])

    def _fresh(self, db, batch):
        if batch['context']['context_digest'] != fingerprint(self._context(db, batch['run_id'])):
            raise WorkflowError('STALE_SNAPSHOT')
        for member in batch['members']:
            current = self._claim(db, batch['run_id'], member['claim_id'])
            if current['revision'] != member['revision'] or current['material_fingerprint'] != member['material_fingerprint']:
                raise WorkflowError('STALE_SNAPSHOT')
        if batch['state'] in ('Stale', 'ReconciliationRequired', 'Reconciled'):
            raise WorkflowError('STALE_SNAPSHOT')

    def queue(self, principal, run_id=None):
        authorize(principal, 'read', run_id)
        with self._transaction() as db:
            if run_id is None:
                rows = db.execute('SELECT run_id FROM h_runs ORDER BY created_at DESC').fetchall()
                visible = [r['run_id'] for r in rows if principal.run_ids is None or r['run_id'] in principal.run_ids]
                if not visible:
                    raise WorkflowError('RUN_NOT_FOUND')
                run_id = visible[0]
            context = self._context(db, run_id)
            claims = [self._claim(db, run_id, r['claim_id']) for r in db.execute('SELECT claim_id FROM h_claims WHERE run_id=? ORDER BY claim_id', (run_id,))
                      if principal.claim_ids is None or r['claim_id'] in principal.claim_ids]
            batches = []
            for row in db.execute('SELECT batch_id FROM h_batches WHERE run_id=? ORDER BY created_at DESC', (run_id,)).fetchall():
                batch = self._batch(db, row['batch_id'])
                if principal.claim_ids is None or all(m['claim_id'] in principal.claim_ids for m in batch['members']):
                    batches.append(batch)
            return {'run_id': run_id, 'context': _references(context), 'claims': claims, 'batches': batches,
                    'identity_mode': IDENTITY_MODE}

    def claim_detail(self, run_id, claim_id, principal):
        authorize(principal, 'read', run_id, [claim_id])
        with self._transaction() as db:
            current = self._claim(db, run_id, claim_id)
            current['revisions'] = [{**json.loads(r['payload']), 'revision': r['revision'], 'created_at': r['created_at']}
                                    for r in db.execute('SELECT * FROM h_revisions WHERE run_id=? AND claim_id=? ORDER BY revision', (run_id, claim_id))]
            return current

    def get_batch(self, batch_id, principal):
        with self._transaction() as db:
            batch = self._batch(db, batch_id)
            self._batch_scope(principal, 'read', batch)
            return batch

    def _invalidate(self, db, run_id, claim_ids):
        for claim_id in claim_ids:
            rows = db.execute('''SELECT DISTINCT b.batch_id,b.state FROM h_batches b JOIN h_members m ON b.batch_id=m.batch_id
                WHERE m.run_id=? AND m.claim_id=?''', (run_id, claim_id)).fetchall()
            for row in rows:
                if row['state'] in ('Returned', 'Rejected', 'Stale', 'Reconciled'):
                    continue
                exported = db.execute('SELECT 1 FROM h_exports WHERE batch_id=?', (row['batch_id'],)).fetchone()
                state = 'ReconciliationRequired' if exported else 'Stale'
                db.execute('UPDATE h_batches SET state=? WHERE batch_id=?', (state, row['batch_id']))
                if exported:
                    db.execute('UPDATE h_claims SET hold=1 WHERE run_id=? AND claim_id IN (SELECT claim_id FROM h_members WHERE batch_id=?)', (run_id, row['batch_id']))

    def correct(self, run_id, claim_id, patch, expected_revision, principal, operation_key, reason_code):
        authorize(principal, 'correct', run_id, [claim_id])
        reason = _reason(reason_code)
        patch = _checked_patch(patch)
        with self._transaction() as db:
            current = self._claim(db, run_id, claim_id)
            operation = reserve_operation(db, operation_key, 'CORRECT', principal.actor_id,
                {'run_id': run_id, 'claim_ids': [claim_id]}, {'patch': patch, 'expected_revision': expected_revision, 'reason_code': reason})
            replay = self._replay(operation)
            if replay is not None:
                return replay
            self._expected(current, expected_revision)
            self._invalidate(db, run_id, [claim_id])
            value = deepcopy(current['input'])
            value.update(patch)
            resolved = {'rooming_guests': {'MISSING_ROOMING_TOTAL', 'CONFLICTING_ROOMING_TOTALS', 'AI_MISSING_ROOMING_GUESTS'},
                        'scheduled_departure': {'MISSING_SCHEDULED_DEPARTURE', 'CONFLICTING_SCHEDULED_DEPARTURE', 'AI_MISSING_SCHEDULED_DEPARTURE'},
                        'claimed_amount': {'MISSING_CLAIMED_AMOUNT', 'CONFLICTING_CLAIMED_AMOUNTS', 'AI_MISSING_CLAIMED_AMOUNT'},
                        'days': {'MISSING_TOUR_DAYS'}, 'hr_status': {'MISSING_HR_STATUS'}}
            cleared = set().union(*(resolved.get(field, set()) for field in patch))
            value['issues'] = [code for code in value.get('issues', []) if code not in cleared]
            self._append_revision(db, run_id, claim_id, value, self._context(db, run_id), principal, reason,
                                  manual_fields=set(current['manual_fields']) | set(patch))
            self._audit(db, run_id, 'CORRECT', principal, {'claim_ids': [claim_id], 'fields': sorted(patch), 'reason_code': reason})
            result = self._claim(db, run_id, claim_id)
            result['revisions'] = [dict(r) for r in db.execute('SELECT revision,created_at FROM h_revisions WHERE run_id=? AND claim_id=? ORDER BY revision', (run_id, claim_id))]
            finish_operation(db, operation_key, result)
            return result

    def validate_revision(self, run_id, claim_id, expected_revision, principal, operation_key):
        authorize(principal, 'validate', run_id, [claim_id])
        with self._transaction() as db:
            current = self._claim(db, run_id, claim_id)
            operation = reserve_operation(db, operation_key, 'VALIDATE', principal.actor_id,
                {'run_id': run_id, 'claim_ids': [claim_id]}, {'expected_revision': expected_revision})
            replay = self._replay(operation)
            if replay is not None:
                return replay
            self._expected(current, expected_revision)
            if current['state'] != 'ExtractedUnverified':
                raise WorkflowError('REVALIDATION_REQUIRES_UNVERIFIED_REVISION')
            context = self._context(db, run_id)
            inputs = []
            for row in db.execute('SELECT claim_id FROM h_claims WHERE run_id=? ORDER BY rowid', (run_id,)):
                entry = self._claim(db, run_id, row['claim_id'])
                value = deepcopy(entry['input'])
                if 'hr_status' not in entry['manual_fields']:
                    value['hr_status'] = context['hr_statuses'].get(value['tour_leader_id'])
                inputs.append(value)
            result = next(c for c in calculate_batch(inputs, context['policy']) if c['claim_id'] == claim_id)
            policy_errors = {'MISSING_DAILY_RATE', 'MISSING_POLICY_VERSION', 'INVALID_POLICY_MIDNIGHT_AMOUNT', 'INVALID_POLICY_LARGE_GROUP_AMOUNT'}
            if (context.get('policy_approved') is not True or context.get('currency') != 'SGD'
                    or context.get('rounding') != 'exact_cents' or context.get('applicability') != 'pack_bound'):
                result.update(status='PolicyBlocked', calculated_amount=None, delta=None, line_items=[], reasons=['POLICY_AUTHORITY_REQUIRED'])
            elif policy_errors.intersection(result['reasons']):
                result.update(status='PolicyBlocked', calculated_amount=None, delta=None, line_items=[])
            db.execute('INSERT INTO h_validations VALUES(?,?,?,?,?)', (run_id, claim_id, current['revision'], fingerprint(context), canonical(result)))
            self._state(db, run_id, claim_id, result['status'])
            self._audit(db, run_id, 'VALIDATE', principal, {'claim_ids': [claim_id], 'revision': current['revision'], 'state': result['status'], 'context_digest': fingerprint(context)})
            current = self._claim(db, run_id, claim_id)
            finish_operation(db, operation_key, current)
            return current

    def create_batch(self, run_id, claim_ids, expected_revisions, principal, operation_key):
        if type(claim_ids) is not list or not claim_ids or len(claim_ids) > 1000 or any(type(c) is not str for c in claim_ids) or len(set(claim_ids)) != len(claim_ids):
            raise WorkflowError('INVALID_BATCH_MEMBERS')
        authorize(principal, 'batch_create', run_id, claim_ids)
        if type(expected_revisions) is not dict or set(expected_revisions) != set(claim_ids):
            raise WorkflowError('STALE_REVISION')
        with self._transaction() as db:
            context = self._context(db, run_id)
            operation = reserve_operation(db, operation_key, 'CREATE_BATCH', principal.actor_id,
                {'run_id': run_id, 'claim_ids': claim_ids}, {'claim_ids': claim_ids, 'expected_revisions': expected_revisions})
            replay = self._replay(operation)
            if replay is not None:
                self._fresh(db, replay)
                return replay
            members = []
            with localcontext() as precision:
                precision.prec = 64
                total = Decimal('0.00')
                for claim_id in claim_ids:
                    current = self._claim(db, run_id, claim_id)
                    self._expected(current, expected_revisions[claim_id])
                    if current['reconciliation_required']:
                        raise WorkflowError('RECONCILIATION_REQUIRED')
                    if current['state'] not in ('ReviewReady', 'Superseded') or current['calculation'] is None or current['calculation']['calculated_amount'] is None:
                        raise WorkflowError('CLAIM_NOT_READY')
                    if db.execute('''SELECT 1 FROM h_members m JOIN h_batches b ON m.batch_id=b.batch_id
                        WHERE m.run_id=? AND m.claim_id=? AND m.revision=? AND b.state NOT IN ('Returned','Rejected','Stale','Reconciled')''',
                                  (run_id, claim_id, current['revision'])).fetchone():
                        raise WorkflowError('CLAIM_ALREADY_BATCHED')
                    calc = current['calculation']
                    total += Decimal(calc['calculated_amount'])
                    members.append({'claim_id': claim_id, 'tour_code': current['tour_code'], 'revision': current['revision'],
                                    'material_fingerprint': current['material_fingerprint'], 'claimed_amount': calc['claimed_amount'],
                                    'calculated_amount': calc['calculated_amount'], 'currency': context['currency']})
            batch_id = 'batch-' + fingerprint([operation_key, principal.actor_id, run_id, members])[:24]
            snapshot = {'batch_id': batch_id, 'run_id': run_id, 'members': members, 'totals': {'SGD': format(total, '.2f')},
                        'context': _references(context), 'template_version': SYNTHETIC_TEMPLATE['version'],
                        'created_by': principal.actor_id, 'created_at': _now()}
            snapshot['digest'] = fingerprint(snapshot)
            db.execute('INSERT INTO h_batches VALUES(?,?,?,?,?,?,?,?)', (batch_id, run_id, snapshot['digest'], canonical(snapshot), 'AwaitingApproval', None, None, snapshot['created_at']))
            for member in members:
                db.execute('INSERT INTO h_members VALUES(?,?,?,?)', (batch_id, run_id, member['claim_id'], member['revision']))
                self._state(db, run_id, member['claim_id'], 'AwaitingApproval')
            self._audit(db, run_id, 'CREATE_BATCH', principal, {'batch_id': batch_id, 'claim_ids': claim_ids, 'snapshot_digest': snapshot['digest']})
            result = self._batch(db, batch_id)
            finish_operation(db, operation_key, result)
            return result

    def decide(self, batch_id, digest, decision, consent, reason_code, principal, operation_key):
        if decision not in ('approve', 'return', 'reject'):
            raise WorkflowError('INVALID_DECISION')
        if decision == 'approve' and consent is not True:
            raise WorkflowError('CONSENT_REQUIRED')
        if decision != 'approve' or reason_code is not None:
            _reason(reason_code)
        with self._transaction() as db:
            batch = self._batch(db, batch_id)
            self._batch_scope(principal, decision, batch)
            if digest != batch['digest']:
                raise WorkflowError('STALE_SNAPSHOT')
            operation = reserve_operation(db, operation_key, 'DECIDE', principal.actor_id,
                {'run_id': batch['run_id'], 'claim_ids': [m['claim_id'] for m in batch['members']]},
                {'batch_id': batch_id, 'digest': digest, 'decision': decision, 'consent': consent, 'reason_code': reason_code})
            self._fresh(db, batch)
            replay = self._replay(operation)
            if replay is not None:
                return replay
            if batch['state'] != 'AwaitingApproval':
                raise WorkflowError('BATCH_NOT_AWAITING_APPROVAL')
            state = {'approve': 'Approved', 'return': 'Returned', 'reject': 'Rejected'}[decision]
            record = {'actor_id': principal.actor_id, 'display_name': principal.display_name, 'decision': decision,
                      'reason_code': reason_code, 'recorded_at': _now(), 'snapshot_digest': digest}
            approval = {'actor_id': principal.actor_id, 'display_name': principal.display_name,
                        'approved_at': record['recorded_at'], 'snapshot_digest': digest} if decision == 'approve' else None
            db.execute('UPDATE h_batches SET state=?,approval=?,decision=? WHERE batch_id=?',
                       (state, canonical(approval) if approval else None, canonical(record), batch_id))
            claim_state = {'approve': 'Approved', 'return': 'NeedsInformation', 'reject': 'Rejected'}[decision]
            for member in batch['members']:
                self._state(db, batch['run_id'], member['claim_id'], claim_state)
            self._audit(db, batch['run_id'], decision.upper(), principal,
                        {'batch_id': batch_id, 'claim_ids': [m['claim_id'] for m in batch['members']], 'reason_code': reason_code, 'snapshot_digest': digest})
            result = self._batch(db, batch_id)
            finish_operation(db, operation_key, result)
            return result

    def export(self, batch_id, digest, principal, operation_key, output_dir):
        with self._transaction() as db:
            batch = self._batch(db, batch_id)
            self._batch_scope(principal, 'export', batch)
            self._fresh(db, batch)
            if digest != batch['digest']:
                raise WorkflowError('STALE_SNAPSHOT')
            if batch['state'] == 'OutcomeUnknown':
                raise WorkflowError('OUTCOME_UNKNOWN')
            if batch['state'] not in ('Approved', 'Exported') or batch['approval'] is None:
                raise WorkflowError('APPROVAL_REQUIRED')
            operation = reserve_operation(db, operation_key, 'EXPORT', principal.actor_id,
                {'run_id': batch['run_id'], 'claim_ids': [m['claim_id'] for m in batch['members']]},
                {'batch_id': batch_id, 'digest': digest, 'template_version': batch['template_version']})
            prior = db.execute('SELECT * FROM h_exports WHERE batch_id=?', (batch_id,)).fetchone()
            if prior:
                if prior['status'] != 'Complete':
                    raise WorkflowError('EXPORT_OUTCOME_UNKNOWN')
                path = Path(prior['path'])
                if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != prior['file_digest']:
                    raise WorkflowError('EXPORT_INTEGRITY')
                validate_workbook(path.read_bytes(), batch, batch['approval'], SYNTHETIC_TEMPLATE)
                result = {'path': str(path), 'batch_id': batch_id, 'file_digest': prior['file_digest']}
                if operation['new']:
                    finish_operation(db, operation_key, result)
                elif operation['status'] != 'Complete':
                    raise WorkflowError('EXPORT_OUTCOME_UNKNOWN')
                return path
            self._replay(operation)
            data = build_workbook(batch, batch['approval'], SYNTHETIC_TEMPLATE)
            validation = validate_workbook(data, batch, batch['approval'], SYNTHETIC_TEMPLATE)
            output_dir = Path(output_dir).resolve()
            path = output_dir / (batch_id + '.xlsx')
            db.execute('INSERT INTO h_exports VALUES(?,?,?,?,?,?)',
                       (batch_id, operation_key, str(path), validation['file_digest'], 'Prepared', canonical(validation)))
            self._audit(db, batch['run_id'], 'EXPORT_PREPARED', principal,
                        {'batch_id': batch_id, 'claim_ids': [m['claim_id'] for m in batch['members']], 'operation_key': operation_key})
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            if path.exists():
                if path.read_bytes() != data:
                    raise WorkflowError('EXPORT_INTEGRITY')
            else:
                temporary = path.with_suffix('.xlsx.tmp')
                with temporary.open('xb') as stream:
                    stream.write(data)
                    stream.flush()
                    import os
                    os.fsync(stream.fileno())
                temporary.replace(path)
            return self._finalize_export(operation_key, principal)
        except Exception:
            with self._transaction() as db:
                db.execute("UPDATE h_exports SET status='OutcomeUnknown' WHERE operation_key=? AND status!='Complete'", (operation_key,))
                finish_operation(db, operation_key, {'reason_code': 'EXPORT_OUTCOME_UNKNOWN'}, 'OutcomeUnknown')
            raise WorkflowError('EXPORT_OUTCOME_UNKNOWN') from None

    def _finalize_export(self, operation_key, principal):
        with self._transaction() as db:
            row = db.execute('SELECT * FROM h_exports WHERE operation_key=?', (operation_key,)).fetchone()
            if row is None:
                raise WorkflowError('OPERATION_NOT_FOUND')
            batch = self._batch(db, row['batch_id'])
            self._batch_scope(principal, 'export', batch)
            self._fresh(db, batch)
            path = Path(row['path'])
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row['file_digest']:
                raise WorkflowError('EXPORT_INTEGRITY')
            validate_workbook(path.read_bytes(), batch, batch['approval'], SYNTHETIC_TEMPLATE)
            # Recovery calls can overlap. A completed export is immutable and
            # must not roll a later import/release state back to Exported.
            if row['status'] == 'Complete':
                return path
            if row['status'] == 'ReconciledStale':
                raise WorkflowError('STALE_SNAPSHOT')
            db.execute("UPDATE h_exports SET status='Complete' WHERE operation_key=?", (operation_key,))
            db.execute("UPDATE h_batches SET state='Exported' WHERE batch_id=?", (batch['batch_id'],))
            for member in batch['members']:
                self._state(db, batch['run_id'], member['claim_id'], 'Exported')
            result = {'path': str(path), 'batch_id': batch['batch_id'], 'file_digest': row['file_digest']}
            finish_operation(db, operation_key, result)
            self._audit(db, batch['run_id'], 'EXPORT', principal,
                        {'batch_id': batch['batch_id'], 'claim_ids': [m['claim_id'] for m in batch['members']], 'file_digest': row['file_digest']})
            return path

    def recover_export(self, operation_key, principal, output_dir):
        with self._transaction() as db:
            operation = get_operation(db, operation_key)
            scope = operation['scope']
            authorize(principal, 'export', scope.get('run_id'), scope.get('claim_ids', []))
            if operation['kind'] != 'EXPORT' or operation['actor_id'] != principal.actor_id:
                raise WorkflowError('PERMISSION_DENIED')
            row = db.execute('SELECT * FROM h_exports WHERE operation_key=?', (operation_key,)).fetchone()
            if row is None:
                raise WorkflowError('OPERATION_NOT_FOUND')
            if operation['status'] == 'Failed':
                return {'status': 'Failed', **(operation['result'] or {})}
            batch = self._batch(db, row['batch_id'])
            self._fresh(db, batch)
            path = Path(row['path'])
            if path.parent != Path(output_dir).resolve():
                raise WorkflowError('EXPORT_SCOPE_MISMATCH')
            if operation['status'] == 'Complete':
                if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row['file_digest']:
                    raise WorkflowError('EXPORT_INTEGRITY')
                return {'status': 'Complete', **operation['result']}
            if not path.is_file():
                result = {'reason_code': 'ARTIFACT_NOT_CONFIRMED'}
                db.execute("UPDATE h_exports SET status='OutcomeUnknown' WHERE operation_key=?", (operation_key,))
                finish_operation(db, operation_key, result, 'OutcomeUnknown')
                return {'status': 'OutcomeUnknown', **result}
        path = self._finalize_export(operation_key, principal)
        return {'status': 'Complete', 'path': str(path), 'batch_id': batch['batch_id']}

    def record_downstream(self, batch_id, event, evidence_ref, expected_digest, principal, operation_key):
        if (event not in ('IMPORT_CONFIRMED', 'IMPORT_OUTCOME_UNKNOWN', 'PAYMENT_RELEASE_CONFIRMED', 'NOT_IMPORTED_CONFIRMED', 'CORRECTION_RECONCILED')
                or type(evidence_ref) is not str or not _REF.fullmatch(evidence_ref)):
            raise WorkflowError('INVALID_DOWNSTREAM_EVIDENCE')
        with self._transaction() as db:
            batch = self._batch(db, batch_id)
            self._batch_scope(principal, 'reconcile', batch)
            if expected_digest != batch['digest']:
                raise WorkflowError('STALE_SNAPSHOT')
            operation = reserve_operation(db, operation_key, 'DOWNSTREAM', principal.actor_id,
                {'run_id': batch['run_id'], 'claim_ids': [m['claim_id'] for m in batch['members']]},
                {'batch_id': batch_id, 'event': event, 'evidence_ref': evidence_ref, 'digest': expected_digest})
            replay = self._replay(operation)
            if replay is not None:
                return replay
            if db.execute('SELECT 1 FROM h_downstream WHERE batch_id=? AND evidence_ref=?', (batch_id, evidence_ref)).fetchone():
                raise WorkflowError('EVIDENCE_REUSED')
            transitions = {('Exported', 'IMPORT_CONFIRMED'): 'ImportConfirmed', ('OutcomeUnknown', 'IMPORT_CONFIRMED'): 'ImportConfirmed',
                ('Exported', 'IMPORT_OUTCOME_UNKNOWN'): 'OutcomeUnknown', ('OutcomeUnknown', 'NOT_IMPORTED_CONFIRMED'): 'Exported',
                ('ImportConfirmed', 'PAYMENT_RELEASE_CONFIRMED'): 'PaymentReleaseConfirmed',
                ('ReconciliationRequired', 'CORRECTION_RECONCILED'): 'Reconciled'}
            state = transitions.get((batch['state'], event))
            if state is None:
                raise WorkflowError('DOWNSTREAM_TRANSITION_DENIED')
            exported = db.execute('SELECT * FROM h_exports WHERE batch_id=?', (batch_id,)).fetchone()
            if exported is None or event != 'CORRECTION_RECONCILED' and exported['status'] != 'Complete':
                raise WorkflowError('EXPORT_CONFIRMATION_REQUIRED')
            db.execute('INSERT INTO h_downstream(batch_id,event,evidence_ref,actor_id,recorded_at) VALUES(?,?,?,?,?)', (batch_id, event, evidence_ref, principal.actor_id, _now()))
            db.execute('UPDATE h_batches SET state=? WHERE batch_id=?', (state, batch_id))
            if event == 'CORRECTION_RECONCILED':
                if exported['status'] != 'Complete':
                    # An authorized human can close an uncertain historical
                    # intent after external reconciliation. It is never marked
                    # successful and its stale artifact cannot be downloaded.
                    db.execute("UPDATE h_exports SET status='ReconciledStale' WHERE batch_id=?", (batch_id,))
                    finish_operation(db, exported['operation_key'],
                                     {'batch_id': batch_id, 'reason_code': 'STALE_EXPORT_RECONCILED'}, 'Failed')
                for member in batch['members']:
                    unresolved = db.execute('''SELECT 1 FROM h_members m JOIN h_batches b ON b.batch_id=m.batch_id
                        WHERE m.run_id=? AND m.claim_id=? AND b.state='ReconciliationRequired' ''', (batch['run_id'], member['claim_id'])).fetchone()
                    if not unresolved:
                        db.execute('UPDATE h_claims SET hold=0 WHERE run_id=? AND claim_id=?', (batch['run_id'], member['claim_id']))
            self._audit(db, batch['run_id'], event, principal, {'batch_id': batch_id, 'claim_ids': [m['claim_id'] for m in batch['members']], 'evidence_ref': evidence_ref})
            result = self._batch(db, batch_id)
            finish_operation(db, operation_key, result)
            return result

    def update_context(self, run_id, patch, principal, operation_key):
        authorize(principal, 'admin_context', run_id)
        allowed = {'policy_version', 'hr_version', 'evidence_version', 'policy_approved', 'policy', 'hr_statuses', 'currency', 'rounding'}
        if type(patch) is not dict or not patch or set(patch) - allowed:
            raise WorkflowError('INVALID_CONTEXT_UPDATE')
        for key, value in patch.items():
            if key == 'policy_approved' and type(value) is not bool:
                raise WorkflowError('INVALID_CONTEXT_UPDATE')
            if key in ('policy_version', 'hr_version', 'evidence_version', 'currency', 'rounding') and (type(value) is not str or not _REF.fullmatch(value)):
                raise WorkflowError('INVALID_CONTEXT_UPDATE')
            if key in ('policy', 'hr_statuses') and type(value) is not dict:
                raise WorkflowError('INVALID_CONTEXT_UPDATE')
        if 'policy' in patch:
            policy = patch['policy']
            if set(policy) - {'version', 'daily_rates', 'midnight_amount', 'large_group_amount'}:
                raise WorkflowError('INVALID_CONTEXT_UPDATE')
            if 'version' in policy and (type(policy['version']) is not str or not _REF.fullmatch(policy['version'])):
                raise WorkflowError('INVALID_CONTEXT_UPDATE')
            rates = policy.get('daily_rates', {})
            if type(rates) is not dict or set(rates) - {'AS', 'AU', 'EU'}:
                raise WorkflowError('INVALID_CONTEXT_UPDATE')
            amounts = [policy.get('midnight_amount'), policy.get('large_group_amount')]
            for region in rates.values():
                if type(region) is not dict or set(region) - {'staff', 'freelancer'}:
                    raise WorkflowError('INVALID_CONTEXT_UPDATE')
                amounts.extend(region.values())
            if any(value is not None and (type(value) is not str or not re.fullmatch(r'(?:0|[1-9][0-9]{0,8})\.[0-9]{2}', value)) for value in amounts):
                raise WorkflowError('INVALID_CONTEXT_UPDATE')
        with self._transaction() as db:
            context = self._context(db, run_id)
            claim_ids = [r['claim_id'] for r in db.execute('SELECT claim_id FROM h_claims WHERE run_id=?', (run_id,))]
            authorize(principal, 'admin_context', run_id, claim_ids)
            operation = reserve_operation(db, operation_key, 'CONTEXT', principal.actor_id,
                                          {'run_id': run_id, 'claim_ids': claim_ids}, {'patch': patch})
            replay = self._replay(operation)
            if replay is not None:
                return replay
            current = [self._claim(db, run_id, cid) for cid in claim_ids]
            if 'hr_statuses' in patch and set(patch['hr_statuses']) != set(context['hr_statuses']):
                raise WorkflowError('INVALID_CONTEXT_UPDATE')
            context.update(deepcopy(patch))
            if 'policy_version' in patch:
                context['policy']['version'] = patch['policy_version']
            elif 'policy' in patch:
                context['policy_version'] = context['policy'].get('version')
            if any(v not in ('staff', 'freelancer', None) for v in context['hr_statuses'].values()):
                raise WorkflowError('INVALID_CONTEXT_UPDATE')
            context['policy_digest'] = fingerprint(context['policy'])
            context['hr_digest'] = fingerprint(context['hr_statuses'])
            self._invalidate(db, run_id, claim_ids)
            db.execute('UPDATE h_runs SET context=? WHERE run_id=?', (canonical(context), run_id))
            for entry in current:
                value = deepcopy(entry['input'])
                manual_fields = set(entry['manual_fields'])
                if 'hr_statuses' in patch or 'hr_version' in patch:
                    value['hr_status'] = context['hr_statuses'].get(value['tour_leader_id'])
                    manual_fields.discard('hr_status')
                    # This is the server's explicitly revised synthetic HR
                    # registry, not a claim that the old CSV contains new data.
                    value['citations'] = [c for c in value['citations'] if c['field'] != 'hr_status']
                    value['citations'].append({'field': 'hr_status',
                        'document': 'demo-references/hr-' + fingerprint(context['hr_version'])[:16] + '.csv',
                        'page': None, 'quote': context['hr_version'] + ': ' + value['tour_leader_id'] + ',' + str(value['hr_status'])})
                self._append_revision(db, run_id, entry['claim_id'], value, context, principal, 'REFERENCE_CHANGE', manual_fields=manual_fields)
            self._audit(db, run_id, 'CONTEXT_CHANGE', principal, {'claim_ids': claim_ids, 'fields': sorted(patch), 'context_digest': fingerprint(context)})
            result = {'run_id': run_id, 'context': _references(context), 'revalidation_required': len(claim_ids)}
            finish_operation(db, operation_key, result)
            return result

    def operation(self, key, principal):
        with self._transaction() as db:
            value = get_operation(db, key)
            scope = value['scope']
            authorize(principal, 'read', scope.get('run_id'), scope.get('claim_ids', []))
            return value

    def audit(self, principal, run_id=None):
        authorize(principal, 'read', run_id)
        with self._transaction() as db:
            previous = '0' * 64
            result = []
            for row in db.execute('SELECT * FROM h_audit ORDER BY sequence'):
                record = {k: row[k] for k in ('run_id', 'action', 'actor_id', 'at', 'previous_hash')}
                record['metadata'] = json.loads(row['metadata'])
                if row['previous_hash'] != previous or fingerprint(record) != row['event_hash']:
                    raise WorkflowError('AUDIT_INTEGRITY')
                previous = row['event_hash']
                if run_id is not None and row['run_id'] != run_id:
                    continue
                if principal.run_ids is not None and row['run_id'] not in principal.run_ids:
                    continue
                if principal.claim_ids is not None and any(cid not in principal.claim_ids for cid in record['metadata'].get('claim_ids', [])):
                    continue
                result.append({**record, 'sequence': row['sequence'], 'event_hash': row['event_hash']})
            return result
