"""Trusted arrival admission for an isolated fictional demonstration session.

Each received claim has its own FinanceHarness run; related runs are reconciled. The
session is presentation membership only; approval still binds a real run and
revision. This module never retrieves files, invokes a model, or reads labels.
"""
from copy import deepcopy
from datetime import datetime
import json
import re

from poc.wayfarer_workflow.authority import PackAuthority
from poc.wayfarer_workflow.harness import _now
from poc.wayfarer_workflow.identity import authorize
from poc.wayfarer_workflow.store import WorkflowError, canonical, fingerprint
from .common import require_role


_IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z')
_CLAIM = re.compile(r'C-[A-Z0-9]+(?:-[A-Z0-9]+)*\Z')
_DIGEST = re.compile(r'[a-f0-9]{64}\Z')


def _receipt(value):
    fields = {'arrival_id', 'channel', 'received_at', 'source_sha256'}
    if (type(value) is not dict or not fields <= set(value)
            or set(value) - fields - {'source_ref'}
            or value.get('channel') not in ('gmail', 'drive')):
        raise WorkflowError('INVALID_INTAKE_RECEIPT')
    for field in ('arrival_id', 'source_sha256', 'source_ref'):
        if field in value and (type(value[field]) is not str or not _DIGEST.fullmatch(value[field])):
            raise WorkflowError('INVALID_INTAKE_RECEIPT')
    try:
        timestamp = value['received_at']
        if type(timestamp) is not str or len(timestamp) > 64:
            raise ValueError()
        if datetime.fromisoformat(timestamp.replace('Z', '+00:00')).tzinfo is None:
            raise ValueError()
    except (TypeError, ValueError):
        raise WorkflowError('INVALID_INTAKE_RECEIPT') from None
    return deepcopy(value)


class IntakeMixin:
    @staticmethod
    def initialize_intake(db):
        db.execute('''CREATE TABLE IF NOT EXISTS app_intake_session(
            singleton INTEGER PRIMARY KEY CHECK(singleton=1),session_id TEXT NOT NULL,
            expected_claim_ids TEXT NOT NULL,created_at TEXT NOT NULL)''')
        db.execute('''CREATE TABLE IF NOT EXISTS app_intake_arrivals(
            claim_id TEXT PRIMARY KEY,arrival_id TEXT NOT NULL UNIQUE,run_id TEXT NOT NULL UNIQUE,
            source_sha256 TEXT NOT NULL,pack_fingerprint TEXT NOT NULL,
            receipt TEXT NOT NULL,result TEXT NOT NULL,admitted_at TEXT NOT NULL)''')
        db.execute('''CREATE TABLE IF NOT EXISTS app_preloaded_claim_archive(
            run_id TEXT NOT NULL,claim_id TEXT NOT NULL,archived_at TEXT NOT NULL,
            PRIMARY KEY(run_id,claim_id))''')

    def archive_preloaded_claims(self, run_id, claim_ids):
        """Host-only presentation cleanup; preserve every financial record.

        Scope to the old admitted run. Never block the same IDs from a real
        external receipt, and never treat this as deletion of benchmark history.
        """
        if (type(run_id) is not str or type(claim_ids) is not list or not claim_ids
                or len(claim_ids) > 1000
                or any(type(cid) is not str or not _CLAIM.fullmatch(cid) for cid in claim_ids)
                or len(set(claim_ids)) != len(claim_ids)):
            raise WorkflowError('INVALID_PRELOADED_ARCHIVE')
        with self._admission_lock, self._tx() as db:
            if self._intake_session(db) is not None:
                raise WorkflowError('LIVE_ARRIVALS_CANNOT_BE_ARCHIVED')
            for cid in claim_ids:
                self._claim(db, run_id, cid)
            db.executemany('INSERT OR IGNORE INTO app_preloaded_claim_archive VALUES(?,?,?)',
                           [(run_id, cid, _now()) for cid in claim_ids])
        return {'run_id': run_id, 'archived_claim_ids': sorted(claim_ids)}

    @staticmethod
    def _archived_preloads(db):
        return {(row['run_id'], row['claim_id']) for row in db.execute(
            'SELECT run_id,claim_id FROM app_preloaded_claim_archive')}

    def filter_preloaded_queue(self, queue):
        with self._tx() as db:
            archived = self._archived_preloads(db)
        queue['claims'] = [claim for claim in queue['claims']
                           if (claim['run_id'], claim['claim_id']) not in archived]
        return queue

    @staticmethod
    def _intake_session(db):
        row = db.execute('SELECT * FROM app_intake_session WHERE singleton=1').fetchone()
        if row is None:
            return None
        return {'session_id': row['session_id'], 'expected_claim_ids': json.loads(row['expected_claim_ids']),
                'created_at': row['created_at']}

    def configure_intake_session(self, session_id, expected_claim_ids=None):
        """Initialize isolated intake; None allows new IDs and widens an existing session."""
        if (type(session_id) is not str or not _IDENTIFIER.fullmatch(session_id)
                or (expected_claim_ids is not None and (type(expected_claim_ids) is not list or not 1 <= len(expected_claim_ids) <= 1000
                or any(type(cid) is not str or len(cid) > 128 or not _CLAIM.fullmatch(cid) for cid in expected_claim_ids)
                or len(set(expected_claim_ids)) != len(expected_claim_ids)))):
            raise WorkflowError('INVALID_INTAKE_SESSION')
        expected_claim_ids = sorted(expected_claim_ids) if expected_claim_ids is not None else None
        with self._admission_lock, self._tx() as db:
            current = self._intake_session(db)
            if current:
                # Widen membership without rewriting existing financial records.
                if current['session_id'] == session_id and expected_claim_ids is None:
                    db.execute("UPDATE app_intake_session SET expected_claim_ids='null' WHERE singleton=1")
                    return self._intake_session(db)
                if current['session_id'] != session_id or current['expected_claim_ids'] != expected_claim_ids:
                    raise WorkflowError('INTAKE_SESSION_CONFLICT')
                return current
            if db.execute('SELECT 1 FROM h_runs LIMIT 1').fetchone():
                raise WorkflowError('INTAKE_REQUIRES_EMPTY_STATE')
            db.execute('INSERT INTO app_intake_session VALUES(1,?,?,?)',
                       (session_id, canonical(expected_claim_ids), _now()))
            return self._intake_session(db)

    @staticmethod
    def _intake_status(db, session):
        arrived = {row['claim_id'] for row in db.execute('SELECT claim_id FROM app_intake_arrivals')}
        return {**session, 'expected_count': len(session['expected_claim_ids']) if session['expected_claim_ids'] is not None else None,
                'arrived_count': len(arrived), 'pending_count': len(set(session['expected_claim_ids']) - arrived) if session['expected_claim_ids'] is not None else None,
                'measurement_notice': 'Live fictional document intake; no checked answers or accuracy score are used.'}

    def intake_status(self, user):
        require_role(user, 'finance', 'engineer')
        with self._tx() as db:
            session = self._intake_session(db)
            return self._intake_status(db, session) if session else None

    def admit_arrival(self, pack, *, predictions, receipt, metadata=None):
        """Admit actual received safe source and fresh, independently checked output.

        Repeated delivery never changes an existing revision or approval. A
        changed source for an already admitted ID requires a new isolated demo
        session; unattended intake cannot overwrite Finance's work.
        """
        receipt = _receipt(receipt)
        if (type(pack) is not dict or type(pack.get('claims')) is not list
                or len(pack['claims']) != 1 or type(predictions) is not dict):
            raise WorkflowError('INVALID_INTAKE_PACK')
        admitted = PackAuthority(pack).admit(predictions)
        cid, run = admitted['inputs'][0]['claim_id'], admitted['run_id']
        source_digest = pack['metadata']['source_sha256']
        if receipt['source_sha256'] != source_digest:
            raise WorkflowError('SOURCE_MISMATCH')
        pack_digest = fingerprint(pack)
        with self._admission_lock:
            with self._tx() as db:
                session = self._intake_session(db)
                if session is None:
                    raise WorkflowError('INTAKE_SESSION_REQUIRED')
                if session['expected_claim_ids'] is not None and cid not in session['expected_claim_ids']:
                    raise WorkflowError('UNEXPECTED_INTAKE_CLAIM')
                by_arrival = db.execute('SELECT claim_id,source_sha256 FROM app_intake_arrivals WHERE arrival_id=?',
                                        (receipt['arrival_id'],)).fetchone()
                if by_arrival and (by_arrival['claim_id'] != cid or by_arrival['source_sha256'] != source_digest):
                    raise WorkflowError('INTAKE_RECEIPT_CONFLICT')
                current = db.execute('SELECT * FROM app_intake_arrivals WHERE claim_id=?', (cid,)).fetchone()
                if current:
                    if current['source_sha256'] != source_digest or current['pack_fingerprint'] != pack_digest:
                        raise WorkflowError('SOURCE_CHANGE_REQUIRES_NEW_SESSION')
                    return json.loads(current['result'])
                existing = db.execute('SELECT run_id FROM h_claims WHERE claim_id=?', (cid,)).fetchone()
                if existing and existing['run_id'] != run:
                    raise WorkflowError('SOURCE_CHANGE_REQUIRES_NEW_SESSION')
                # Register tour peers before admission so no standalone approval can race it.
                # A missing predecessor remains held until its actual receipt.
                value = admitted['inputs'][0]
                if value.get('replaces_claim_id') is not None:
                    db.execute('INSERT OR IGNORE INTO h_family_holds VALUES(?,?,?)',
                               (run, cid, value['replaces_claim_id']))
                for row in db.execute('SELECT run_id,claim_id FROM app_intake_arrivals'):
                    other = self._claim(db, row['run_id'], row['claim_id'])
                    if value.get('tour_code') and other['tour_code'] == value['tour_code']:
                        for held_run, held_id, peer_id in ((run, cid, row['claim_id']),
                                                          (row['run_id'], row['claim_id'], cid)):
                            db.execute('INSERT OR IGNORE INTO h_family_holds VALUES(?,?,?)',
                                       (held_run, held_id, peer_id))
                            self.harness._invalidate(db, held_run, [held_id])
            info = deepcopy(metadata or {})
            info.update(received_at=receipt['received_at'], intake_channel=receipt['channel'])
            # Existing admission has durable operation replay. If interrupted
            # after its commit, rerunning the same saved prediction repairs the
            # source projection and publishes membership without another model call.
            result = self.admit_pack(pack, predictions=predictions, metadata={cid: info})
            result = {**result, 'claim_id': cid, 'session_id': session['session_id'],
                      'arrival_id': receipt['arrival_id'], 'source_sha256': source_digest}
            with self._tx() as db:
                db.execute('INSERT INTO app_intake_arrivals VALUES(?,?,?,?,?,?,?,?)',
                    (cid, receipt['arrival_id'], run, source_digest, pack_digest, canonical(receipt), canonical(result), _now()))
            return result

    def intake_queue_view(self, user):
        require_role(user, 'finance')
        with self._tx() as db:
            session = self._intake_session(db)
            if session is None:
                return None
            claims, batches = [], []
            for row in db.execute('SELECT claim_id,run_id FROM app_intake_arrivals ORDER BY admitted_at,claim_id'):
                authorize(user.principal, 'read', row['run_id'], [row['claim_id']])
                claims.append(self._enrich(db, row['run_id'], self._claim(db, row['run_id'], row['claim_id'])))
                batches.extend(self.harness._batch(db, batch['batch_id']) for batch in
                    db.execute('SELECT batch_id FROM h_batches WHERE run_id=? ORDER BY created_at DESC', (row['run_id'],)))
            return {'run_id': session['session_id'], 'claims': claims, 'batches': batches,
                    'context': {'session_id': session['session_id'], 'classification': 'fictional_benchmark',
                                'scope': 'received_claims_only', 'expected_labels_used': False},
                    'intake': self._intake_status(db, session), 'identity_mode': 'local password account'}
