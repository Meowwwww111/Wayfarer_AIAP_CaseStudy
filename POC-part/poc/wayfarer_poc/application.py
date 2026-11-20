"""Composition root. Financial authority remains in FinanceHarness."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from threading import RLock
from time import perf_counter

from poc.wayfarer_workflow.authority import PackAuthority
from poc.wayfarer_workflow.harness import FinanceHarness
from poc.wayfarer_workflow.identity import Principal
from poc.wayfarer_workflow.runner import build_batch
from poc.wayfarer_workflow.store import canonical, fingerprint, WorkflowError
from .common import require_role
from .feedback import FeedbackMixin
from .engineering import EngineeringMixin
from .review import ReviewMixin
from .benchmark import BenchmarkMixin
from .intake import IntakeMixin
from .originals import OriginalsMixin
from .maintenance import MaintenanceMixin
from .settlements import SettlementMixin


class Application(SettlementMixin, FeedbackMixin, EngineeringMixin, ReviewMixin, BenchmarkMixin, IntakeMixin, OriginalsMixin, MaintenanceMixin):
    def __init__(self, path, *, export_dir=None, payment_workflow=False):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.harness = FinanceHarness(self.path)
        self._admission_lock = RLock()
        self._maintenance_lock = RLock()
        self._maintenance_threads = {}
        os.chmod(self.path, 0o600)
        self.export_dir = Path(export_dir or self.path.parent / 'exports').resolve()
        self.export_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.export_dir, 0o700)
        with self._tx() as db:
            db.execute('CREATE TABLE IF NOT EXISTS app_sources(run_id TEXT,claim_id TEXT,revision INTEGER,source_json TEXT NOT NULL,PRIMARY KEY(run_id,claim_id,revision))')
            db.execute('CREATE TABLE IF NOT EXISTS app_revision_provenance(run_id TEXT,claim_id TEXT,revision INTEGER,payload TEXT NOT NULL,PRIMARY KEY(run_id,claim_id,revision))')
            db.execute('CREATE TABLE IF NOT EXISTS app_run_provenance(run_id TEXT PRIMARY KEY,payload TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS app_claim_metadata(run_id TEXT,claim_id TEXT,payload TEXT NOT NULL,PRIMARY KEY(run_id,claim_id))')
            db.execute('CREATE TABLE IF NOT EXISTS app_documents(document_id TEXT PRIMARY KEY,run_id TEXT,claim_id TEXT,revision INTEGER,name TEXT,kind TEXT,digest TEXT,state TEXT,payload TEXT)')
            self.initialize_originals(db)
            self.initialize_feedback(db)
            self.initialize_engineering(db)
            self.initialize_benchmark(db)
            self.initialize_intake(db)
            self.initialize_maintenance(db)
            self.initialize_settlements(db, payment_workflow)
            self.payment_workflow = bool(db.execute("SELECT enabled FROM pay_settings WHERE singleton=1").fetchone()[0])

    def _tx(self):
        return self.harness._transaction()

    def _claim(self, db, run_id, claim_id):
        return self.harness._claim(db, run_id, claim_id)

    def _audit(self, db, run_id, action, user, metadata):
        self.harness._audit(db, run_id, action, user.principal, metadata)

    def _source_pack(self, db, run_id):
        context = self.harness._context(db, run_id)
        claims = []
        for row in db.execute('SELECT claim_id,revision FROM h_claims WHERE run_id=? ORDER BY rowid', (run_id,)):
            source = db.execute('SELECT source_json FROM app_sources WHERE run_id=? AND claim_id=? AND revision=?', (run_id, row['claim_id'], row['revision'])).fetchone()
            if source is None:
                raise WorkflowError('SOURCE_NOT_FOUND')
            claims.append(json.loads(source['source_json']))
        return {'metadata': {'classification': context['classification'], 'labels_loaded': False,
                             'source_sha256': fingerprint(claims)}, 'policy': deepcopy(context['policy']), 'claims': claims}

    def _verification_ok(self, db, flag, job_id):
        return self.verification_ok(db, flag, job_id)

    def queue_view(self, user, run_id=None):
        require_role(user, 'finance')
        intake = self.intake_queue_view(user)
        if intake is not None:
            return intake
        return self.filter_preloaded_queue(super().queue_view(user, self.default_run_id() if run_id is None else run_id))

    def admit_pack(self, pack, *, metadata=None, predictions=None, offline_fixture=False):
        """Trusted host API only. Browser routes cannot admit/replace source data."""
        with self._admission_lock:
            return self._admit_pack(pack, metadata=metadata, predictions=predictions, offline_fixture=offline_fixture)

    def _admit_pack(self, pack, *, metadata=None, predictions=None, offline_fixture=False):
        started = perf_counter()
        authority = PackAuthority(pack)
        batch = deepcopy(predictions) if predictions is not None else build_batch(pack)
        if offline_fixture:
            from .local_runner import execute
            observed = execute(pack, 'offline-current-v1')
            batch.update(inputs=list(observed['inputs'].values()), claims=list(observed['calculations'].values()),
                         extractor='offline-current-v1', usage=observed['usage'])
        host = Principal('host-source-custodian', 'Local source custodian', {'intake'}, is_human=False)
        self.harness.authority = authority
        result = self.harness.import_batch(batch, host, 'poc-admit:' + batch['run_id'])
        with self._tx() as db:
            run = result['run_id']
            provenance = {key: batch.get(key) for key in ('extractor', 'source_sha256', 'code_sha256', 'provider_configuration_sha256', 'usage', 'measurement_kind')}
            provenance.update(configuration_version=batch.get('extractor', 'unavailable'), elapsed_ms=round((perf_counter() - started) * 1000, 3),
                              timing_scope='Admission and independent validation only; prior provider execution is excluded.',
                              tokens=None, provider_cost_usd=None, classification='fictional_benchmark')
            db.execute('INSERT OR IGNORE INTO app_run_provenance VALUES(?,?)', (run, canonical(provenance)))
            for source in pack['claims']:
                cid = source['claim_id']
                db.execute('INSERT OR IGNORE INTO app_sources VALUES(?,?,1,?)', (run, cid, canonical(source)))
                db.execute('INSERT OR IGNORE INTO app_revision_provenance VALUES(?,?,1,?)', (run, cid, canonical(provenance)))
                info = (metadata or {}).get(cid, {})
                db.execute('INSERT OR IGNORE INTO app_claim_metadata VALUES(?,?,?)', (run, cid, canonical(info)))
                self._store_documents(db, run, cid, 1, source)
        return result

    def seed_demo(self, count=400):
        with self._tx() as db:
            if db.execute('SELECT 1 FROM h_runs LIMIT 1').fetchone():
                return None
        from .seed import fictional_pack
        pack = fictional_pack(count)
        start = datetime.now(timezone.utc)
        names = ['Japan', 'South Korea', 'Europe', 'Taiwan', 'Thailand', 'Vietnam', 'Australia']
        metadata = {c['claim_id']: {'destination': names[i % len(names)], 'received_at': (start - timedelta(minutes=i * 8)).isoformat()}
                    for i, c in enumerate(pack['claims'])}
        return self.admit_pack(pack, metadata=metadata, offline_fixture=True)

    def operation_view(self, user, key):
        require_role(user, 'finance', 'engineer')
        value = self.harness.operation(key, user.principal)
        if value['actor_id'] != user.actor_id:
            raise WorkflowError('PERMISSION_DENIED')
        # A receipt is immutable; do not execute a command while inspecting it.
        return value
