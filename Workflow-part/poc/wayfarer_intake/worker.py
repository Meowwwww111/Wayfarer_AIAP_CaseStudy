"""Persistent bounded intake. Google remains read-only; Finance owns approval."""
from datetime import datetime, timezone
import hashlib
import json
import threading
import time
import uuid

from poc.wayfarer_workflow.runner import build_batch
from poc.wayfarer_workflow.store import canonical, fingerprint
from .normalize import ArrivalError, identify_claim, project, unpack


def now():
    return datetime.now(timezone.utc).isoformat()


def _code(error):
    import re
    value = str(error)
    return value if re.fullmatch(r'[A-Z][A-Z0-9_]{1,79}', value) else 'INTAKE_PROCESSING_FAILED'


class IntakeWorker:
    def __init__(self, app, sources, references, extractor_factory, *, expected_ids=None, interval=30):
        self.app, self.sources, self.references = app, sources, references
        app.configure_payment_tour_dates(references.assignments, references.digest)
        self.extractor_factory = extractor_factory
        self.expected_ids = tuple(expected_ids) if expected_ids is not None else None
        self.interval = max(10, int(interval))
        self.owner = uuid.uuid4().hex
        self.stop_event, self.wake_event = threading.Event(), threading.Event()
        self.scan_lock = threading.Lock()
        self.thread = None
        self.last_poll_at = self.next_poll_at = self.last_error = None
        self.source_status = []
        with app._tx() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS intake_jobs(
                job_id TEXT PRIMARY KEY,source TEXT NOT NULL,external_hash TEXT NOT NULL,
                claim_id TEXT NOT NULL,version TEXT NOT NULL,state TEXT NOT NULL,error TEXT,
                received_at TEXT NOT NULL,updated_at TEXT NOT NULL,content_digest TEXT,
                pack TEXT,predictions TEXT,run_id TEXT,
                UNIQUE(source,external_hash,version))''')
            db.execute('CREATE TABLE IF NOT EXISTS intake_lease(singleton INTEGER PRIMARY KEY,owner TEXT,until REAL)')
            db.execute('''CREATE TABLE IF NOT EXISTS intake_original_documents(
                job_id TEXT NOT NULL,name TEXT NOT NULL,digest TEXT NOT NULL,
                content BLOB NOT NULL,PRIMARY KEY(job_id,name))''')
        app.intake_worker = self

    def _lease(self):
        with self.app._tx() as db:
            row = db.execute('SELECT * FROM intake_lease WHERE singleton=1').fetchone()
            if row and row['owner'] != self.owner and row['until'] > time.time():
                return False
            db.execute('INSERT OR REPLACE INTO intake_lease VALUES(1,?,?)', (self.owner, time.time() + 300))
        return True

    def _set(self, job_id, **fields):
        if not set(fields) <= {'state', 'error', 'content_digest', 'pack', 'predictions', 'run_id'}:
            raise ValueError('INVALID_INTAKE_STATE')
        fields['updated_at'] = now()
        with self.app._tx() as db:
            db.execute('UPDATE intake_jobs SET ' + ','.join(k + '=?' for k in fields) + ' WHERE job_id=?',
                       (*fields.values(), job_id))

    def _admit(self, row, pack, predictions):
        result = self.app.admit_arrival(pack, predictions=predictions, receipt={
            'arrival_id': row['job_id'], 'channel': row['source'], 'received_at': row['received_at'],
            'source_sha256': pack['metadata']['source_sha256']})
        with self.app._tx() as db:
            originals = [dict(original) for original in db.execute(
                'SELECT name,digest,content FROM intake_original_documents WHERE job_id=?', (row['job_id'],))]
        if originals:
            if any(hashlib.sha256(original['content']).hexdigest() != original['digest'] for original in originals):
                raise ArrivalError('DOCUMENT_INTEGRITY_FAILED')
            self.app.attach_originals(result['run_id'], row['claim_id'],
                                      {original['name']: bytes(original['content']) for original in originals})
        with self.app._tx() as db:
            current = self.app._claim(db, result['run_id'], row['claim_id'])
            held = current['reconciliation_required'] or current['state'] not in ('ReviewReady', 'Superseded')
        self._set(row['job_id'], state='held' if held else 'review', error=None, run_id=result['run_id'])
        self._refresh_family_states()

    def _refresh_family_states(self):
        with self.app._tx() as db:
            rows = db.execute("SELECT job_id,run_id,claim_id FROM intake_jobs WHERE state IN ('held','review') AND run_id IS NOT NULL").fetchall()
            for row in rows:
                claim = self.app._claim(db, row['run_id'], row['claim_id'])
                held = claim['reconciliation_required'] or claim['state'] not in ('ReviewReady', 'Superseded', 'AwaitingApproval', 'Approved', 'Exported')
                db.execute('UPDATE intake_jobs SET state=? WHERE job_id=?', ('held' if held else 'review', row['job_id']))

    def _recover(self):
        with self.app._tx() as db:
            pending = [dict(r) for r in db.execute("SELECT * FROM intake_jobs WHERE state IN ('processing','validated') OR (state='failed' AND error='INCOMPLETE_CLAIM_FAMILY' AND pack IS NOT NULL AND predictions IS NOT NULL)")]
        for row in pending:
            if row['predictions'] and row['pack']:
                try:
                    pack = json.loads(row['pack'])
                    self._admit(row, pack, json.loads(row['predictions']))
                except Exception as error:
                    self._set(row['job_id'], state='failed', error=_code(error))
            else:
                # A terminated send has unknown provider outcome. Never silently
                # repeat it or present previous evaluation answers as live work.
                self._set(row['job_id'], state='uncertain', error='INTERRUPTED_PROVIDER_OUTCOME')

    def _process(self, submission):
        external_hash = fingerprint(submission.external_id)
        jid = fingerprint([submission.source, external_hash, submission.version])
        with self.app._tx() as db:
            prior = db.execute('SELECT * FROM intake_jobs WHERE job_id=?', (jid,)).fetchone()
            if (prior and self.expected_ids is None and prior['state'] == 'failed'
                    and prior['error'] == 'CLAIM_OUTSIDE_DEMO_SET'
                    and prior['pack'] is None and prior['predictions'] is None):
                # Rejection occurred before download or any provider attempt.
                db.execute("UPDATE intake_jobs SET state='retry',error=NULL WHERE job_id=?", (jid,))
            elif prior and prior['state'] not in ('received', 'retry'):
                return
            if not prior:
                stamp = now()
                db.execute("UPDATE intake_jobs SET state='superseded',updated_at=? WHERE source=? AND external_hash=? AND state IN ('received','retry','waiting')", (stamp, submission.source, external_hash))
                db.execute('INSERT INTO intake_jobs(job_id,source,external_hash,claim_id,version,state,received_at,updated_at) VALUES(?,?,?,?,?,?,?,?)',
                           (jid, submission.source, external_hash, submission.claim_id, submission.version, 'received', stamp, stamp))
            row = dict(db.execute('SELECT * FROM intake_jobs WHERE job_id=?', (jid,)).fetchone())
        if self.expected_ids is not None and submission.claim_id not in self.expected_ids:
            self._set(jid, state='failed', error='CLAIM_OUTSIDE_DEMO_SET')
            return
        if submission.error:
            self._set(jid, state='failed', error=_code(ValueError(submission.error)))
            return
        try:
            files = self.sources.download(submission)
        except Exception as error:
            self._set(jid, state='retry', error=_code(error))
            return
        try:
            claim_id = submission.claim_id or identify_claim(files)
            if claim_id != row['claim_id']:
                with self.app._tx() as db:
                    db.execute('UPDATE intake_jobs SET claim_id=? WHERE job_id=?', (claim_id, jid))
                row['claim_id'] = claim_id
            pack = project(claim_id, files, self.references, expected_ids=self.expected_ids)
            originals = unpack(claim_id, files)
            digest = pack['metadata']['source_sha256']
            with self.app._tx() as db:
                same = db.execute("SELECT * FROM intake_jobs WHERE job_id!=? AND claim_id=? AND (state IN ('review','held','validated','processing','uncertain') OR pack IS NOT NULL) ORDER BY received_at LIMIT 1",
                                  (jid, claim_id)).fetchone()
            if same:
                identical = same['content_digest'] == digest
                published = same['state'] in ('review', 'held')
                self._set(jid, state='duplicate' if identical and published else 'failed', content_digest=digest,
                          run_id=same['run_id'] if identical and published else None,
                          error=None if identical and published else 'PRIOR_PROVIDER_ATTEMPT_REQUIRES_RECOVERY' if identical else 'SOURCE_CHANGE_REQUIRES_NEW_SESSION')
                return
            missing = [i for i in pack['claims'][0]['issues'] if i in (
                'MISSING_CLAIM_DOCUMENT', 'MISSING_MANIFEST', 'MISSING_ROOMING_LIST', 'MISSING_BOARDING_PASSES')]
            if missing:
                self._set(jid, state='waiting', error='INCOMPLETE_DOCUMENT_SET', content_digest=digest)
                return
            with self.app._tx() as db:
                lease = db.execute('SELECT * FROM intake_lease WHERE singleton=1').fetchone()
                if not lease or lease['owner'] != self.owner or lease['until'] <= time.time():
                    return
                changed = db.execute("UPDATE intake_jobs SET state='processing',error=NULL,content_digest=?,pack=?,updated_at=? WHERE job_id=? AND state IN ('received','retry')",
                                     (digest, canonical(pack), now(), jid)).rowcount
                if changed != 1:
                    return
                for name, content in originals.items():
                    db.execute('INSERT OR REPLACE INTO intake_original_documents VALUES(?,?,?,?)',
                               (jid, f'claims/{claim_id}/{name}', hashlib.sha256(content).hexdigest(), content))
                db.execute('UPDATE intake_lease SET until=? WHERE owner=?', (time.time() + 300, self.owner))
            extractor = self.extractor_factory()
            predictions = build_batch(pack, extractor=extractor)
            predictions['measurement_kind'] = 'Live fictional demo arrival; not an unseen accuracy evaluation'
            self._set(jid, state='validated', predictions=canonical(predictions))
            self._admit(row, pack, predictions)
        except Exception as error:
            self._set(jid, state='failed', error=_code(error))

    def poll_once(self):
        if not self.scan_lock.acquire(blocking=False):
            return False
        try:
            if not self._lease():
                self.last_error = 'INTAKE_WORKER_ALREADY_RUNNING'
                return False
            self._recover()
            self._refresh_family_states()
            self.last_poll_at, self.last_error = now(), None
            self.source_status = self.sources.status()
            submissions = self.sources.discover()
            for submission in submissions:
                if self.stop_event.is_set() or not self._lease():
                    break
                self._process(submission)
            errors = getattr(self.sources, 'errors', {})
            for source in self.source_status:
                if source['source'] in errors:
                    source.update(state='Error', error=errors[source['source']])
            return True
        except Exception as error:
            self.last_error = _code(error)
            return False
        finally:
            self.next_poll_at = datetime.fromtimestamp(time.time() + self.interval, timezone.utc).isoformat()
            with self.app._tx() as db:
                db.execute('DELETE FROM intake_lease WHERE owner=?', (self.owner,))
            self.scan_lock.release()

    def status(self):
        with self.app._tx() as db:
            rows = [dict(r) for r in db.execute('SELECT source,claim_id,state,error,received_at,run_id FROM intake_jobs ORDER BY received_at DESC LIMIT 200')]
            counts = {r['state']: r['n'] for r in db.execute('SELECT state,COUNT(*) n FROM intake_jobs GROUP BY state')}
        return {'enabled': True, 'session': 'live-demo', 'worker': {
            'running': bool(self.thread and self.thread.is_alive()), 'scanning': self.scan_lock.locked(),
            'last_poll_at': self.last_poll_at, 'next_poll_at': self.next_poll_at, 'last_error': self.last_error},
            'sources': self.source_status, 'counts': {'received': sum(counts.values()),
                'processing': counts.get('processing', 0) + counts.get('validated', 0),
                'review': counts.get('review', 0), 'held': counts.get('held', 0),
                'failed': counts.get('failed', 0) + counts.get('uncertain', 0),
                'waiting': counts.get('waiting', 0) + counts.get('retry', 0)}, 'submissions': rows}

    def request_poll(self):
        self.wake_event.set()
        return {'requested': True}

    def _run(self):
        while not self.stop_event.is_set():
            self.wake_event.clear()
            self.poll_once()
            self.wake_event.wait(self.interval)

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self._run, name='wayfarer-intake', daemon=True)
            self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.wake_event.set()
        if self.thread:
            self.thread.join(timeout=2)
