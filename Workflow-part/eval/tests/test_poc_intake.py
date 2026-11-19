"""Arrival-only demo queues preserve source custody and personal approval."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from eval.fixtures.harness_example import trusted_pack_fixture
from poc.wayfarer_poc.application import Application
from poc.wayfarer_poc.auth import LocalAccounts
from poc.wayfarer_poc.common import AppUser
from poc.wayfarer_poc.http import POCServer
from poc.wayfarer_workflow.identity import Principal
from poc.wayfarer_workflow.runner import build_batch
from poc.wayfarer_workflow.store import WorkflowError, fingerprint


def arrival_pack(index=0):
    pack = trusted_pack_fixture()
    pack['claims'] = [pack['claims'][index]]
    pack['metadata']['source_sha256'] = fingerprint(pack['claims'])
    return pack


def receipt(pack, **changes):
    return {'arrival_id': fingerprint(['receipt', pack['metadata']['source_sha256']]),
            'channel': 'gmail', 'received_at': '2026-11-19T09:00:00+00:00',
            'source_sha256': pack['metadata']['source_sha256'], **changes}


class PocIntakeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'session.sqlite'
        self.app = Application(self.path)
        self.fo = AppUser('intake-finance', 'intake.finance', 'Intake Finance', 'finance')
        self.engineer = AppUser('intake-engineer', 'intake.engineer', 'Intake Engineer', 'engineer')

    def configure(self):
        return self.app.configure_intake_session('live-demo', ['C-TEST-A', 'C-TEST-B'])

    def admit(self, index=0, **changes):
        pack = arrival_pack(index)
        return self.app.admit_arrival(pack, predictions=build_batch(pack), receipt=receipt(pack, **changes))

    def test_empty_session_never_displays_preloaded_test_claims(self):
        self.assertTrue(hasattr(self.app, 'configure_intake_session'), 'Missing isolated intake session configuration')
        self.configure()
        queue = self.app.queue_view(self.fo)
        self.assertEqual(queue['claims'], [])
        self.assertEqual(queue['batches'], [])
        self.assertEqual(queue['intake']['expected_count'], 2)
        self.assertEqual(queue['intake']['arrived_count'], 0)
        self.assertEqual(queue['run_id'], 'live-demo')
        with self.assertRaisesRegex(WorkflowError, '^PERMISSION_DENIED$'):
            self.app.queue_view(self.engineer)

    def test_session_requires_empty_financial_database_and_immutable_configuration(self):
        self.assertTrue(hasattr(self.app, 'configure_intake_session'), 'Missing isolated intake session configuration')
        self.configure()
        self.assertEqual(self.configure()['session_id'], 'live-demo')
        with self.assertRaisesRegex(WorkflowError, '^INTAKE_SESSION_CONFLICT$'):
            self.app.configure_intake_session('other-demo', ['C-TEST-A'])
        historical = Application(Path(self.temp.name) / 'historical.sqlite')
        historical.admit_pack(trusted_pack_fixture())
        with self.assertRaisesRegex(WorkflowError, '^INTAKE_REQUIRES_EMPTY_STATE$'):
            historical.configure_intake_session('live-demo', ['C-TEST-A'])
        self.assertEqual(len(historical.queue_view(self.fo)['claims']), 2)

    def test_arrived_claims_aggregate_actual_runs_and_need_personal_approval(self):
        self.assertTrue(hasattr(self.app, 'configure_intake_session'), 'Missing isolated intake session configuration')
        self.configure()
        first, second = self.admit(), self.admit(1)
        queue = self.app.queue_view(self.fo)
        self.assertEqual([claim['claim_id'] for claim in queue['claims']], ['C-TEST-A', 'C-TEST-B'])
        self.assertEqual({claim['run_id'] for claim in queue['claims']}, {first['run_id'], second['run_id']})
        self.assertEqual(queue['intake']['pending_count'], 0)
        claim = queue['claims'][0]
        detail = self.app.claim_view(self.fo, claim['run_id'], claim['claim_id'])
        self.assertEqual(detail['calculation']['calculated_amount'], '350.00')
        with self.app._tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM h_batches').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM h_exports').fetchone()[0], 0)
        prepared = self.app.prepare_review(self.fo, {'run_id': claim['run_id'], 'claim_id': claim['claim_id'],
            'expected_revision': claim['revision_token'], 'operation_key': 'intake-prepare'})
        body = {'batch_id': prepared['batch']['batch_id'], 'digest': prepared['batch']['digest'],
                'decision': 'approve', 'consent': False, 'operation_key': 'intake-approve'}
        with self.assertRaisesRegex(WorkflowError, '^CONSENT_REQUIRED$'):
            self.app.review_decision(self.fo, body)

    def test_repeated_delivery_preserves_revisions_manual_changes_and_prepared_snapshot(self):
        self.assertTrue(hasattr(self.app, 'configure_intake_session'), 'Missing isolated intake session configuration')
        self.configure()
        first = self.admit()
        claim = self.app.claim_view(self.fo, first['run_id'], first['claim_id'])
        prepared = self.app.prepare_review(self.fo, {'run_id': first['run_id'], 'claim_id': first['claim_id'],
            'expected_revision': claim['revision_token'], 'operation_key': 'intake-replay-prepare'})
        self.assertEqual(self.admit(), first)
        self.assertEqual(self.admit(channel='drive', arrival_id='b' * 64), first)
        with self.app._tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM h_revisions').fetchone()[0], 1)
            snapshot = self.app.harness._batch(db, prepared['batch']['batch_id'])
            self.assertEqual(snapshot['state'], prepared['batch']['state'])
            self.assertEqual(db.execute('SELECT count(*) FROM app_intake_arrivals').fetchone()[0], 1)

    def test_source_changes_and_receipt_spoofing_never_replace_current_claim(self):
        self.assertTrue(hasattr(self.app, 'configure_intake_session'), 'Missing isolated intake session configuration')
        self.configure()
        self.admit()
        pack = arrival_pack()
        pack['claims'][0]['sections'][0]['text'] += '\nAdditional source text'
        pack['metadata']['source_sha256'] = fingerprint(pack['claims'])
        with self.assertRaisesRegex(WorkflowError, '^SOURCE_CHANGE_REQUIRES_NEW_SESSION$'):
            self.app.admit_arrival(pack, predictions=build_batch(pack), receipt=receipt(pack))
        pack = arrival_pack(1)
        with self.assertRaisesRegex(WorkflowError, '^SOURCE_MISMATCH$'):
            self.app.admit_arrival(pack, predictions=build_batch(pack), receipt=receipt(pack, source_sha256='a' * 64))
        with self.assertRaisesRegex(WorkflowError, '^INVALID_INTAKE_RECEIPT$'):
            self.app.admit_arrival(pack, predictions=build_batch(pack), receipt=receipt(pack, subject='Private claimant information'))
        self.assertEqual(len(self.app.queue_view(self.fo)['claims']), 1)

    def test_crash_after_financial_admission_replays_without_duplicate_or_old_evidence(self):
        self.assertTrue(hasattr(self.app, 'configure_intake_session'), 'Missing isolated intake session configuration')
        self.configure()
        pack = arrival_pack()
        batch = build_batch(pack)
        original = self.app.admit_pack

        def crash_after_admission(*args, **kwargs):
            original(*args, **kwargs)
            raise RuntimeError('simulated power interruption')

        with patch.object(self.app, 'admit_pack', side_effect=crash_after_admission):
            with self.assertRaisesRegex(RuntimeError, 'power interruption'):
                self.app.admit_arrival(pack, predictions=batch, receipt=receipt(pack))
        self.assertEqual(self.app.queue_view(self.fo)['claims'], [])
        reopened = Application(self.path)
        result = reopened.admit_arrival(pack, predictions=batch, receipt=receipt(pack))
        self.assertEqual(len(reopened.queue_view(self.fo)['claims']), 1)
        with reopened._tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM h_revisions').fetchone()[0], 1)
        self.assertEqual(result['claim_id'], 'C-TEST-A')

    def test_model_values_are_independently_checked_against_received_safe_source(self):
        self.assertTrue(hasattr(self.app, 'configure_intake_session'), 'Missing isolated intake session configuration')
        self.configure()
        pack = arrival_pack()
        batch = build_batch(pack)
        batch['inputs'][0]['claimed_amount'] = '999.00'
        with self.assertRaisesRegex(WorkflowError, '^UNSUPPORTED_VALUE$'):
            self.app.admit_arrival(pack, predictions=batch, receipt=receipt(pack))
        self.assertEqual(self.app.queue_view(self.fo)['claims'], [])

    def test_duplicate_delivery_keeps_finance_correction_and_exact_approved_export(self):
        self.configure()
        result = self.admit()
        run, cid = result['run_id'], result['claim_id']
        current = self.app.claim_view(self.fo, run, cid)
        with self.app._tx() as db:
            source = db.execute('SELECT source_json FROM app_sources WHERE run_id=? AND claim_id=?', (run, cid)).fetchone()[0]
        changed = self.app.harness.correct(run, cid, {'rooming_guests': 20}, current['revision_token'],
            Principal(self.fo.actor_id, self.fo.display_name, {'correct'}), 'intake-manual', 'EVIDENCE_CORRECTION')
        with self.app._tx() as db:
            db.execute('INSERT INTO app_sources VALUES(?,?,?,?)', (run, cid, changed['revision'], source))
            self.app._store_documents(db, run, cid, changed['revision'], json.loads(source))
        self.assertEqual(self.admit(), result)
        current = self.app.claim_view(self.fo, run, cid)
        self.assertEqual(current['input']['rooming_guests'], 20)
        self.assertIn('rooming_guests', current['manual_fields'])
        validated = self.app.validate_review(self.fo, {'run_id': run, 'claim_id': cid,
            'expected_revision': current['revision_token'], 'operation_key': 'intake-manual-validate'})['claim']
        prepared = self.app.prepare_review(self.fo, {'run_id': run, 'claim_id': cid,
            'expected_revision': validated['revision_token'], 'operation_key': 'intake-manual-prepare'})
        approved = self.app.review_decision(self.fo, {'batch_id': prepared['batch']['batch_id'],
            'digest': prepared['batch']['digest'], 'decision': 'approve', 'consent': True,
            'operation_key': 'intake-manual-approve'})
        self.assertEqual(approved['handoff'], 'Exported')
        self.admit(channel='drive', arrival_id='c' * 64)
        with self.app._tx() as db:
            batch = self.app.harness._batch(db, prepared['batch']['batch_id'])
            self.assertEqual(batch['approval'], approved['batch']['approval'])
            self.assertEqual(batch['state'], 'Exported')
            self.assertEqual(db.execute('SELECT count(*) FROM h_revisions').fetchone()[0], 2)
            self.assertEqual(db.execute('SELECT count(*) FROM h_exports').fetchone()[0], 1)

    def test_tour_peers_are_admitted_but_both_require_review(self):
        self.configure()
        first = self.admit()
        original = self.app.claim_view(self.fo, first['run_id'], first['claim_id'])
        prepared = self.app.prepare_review(self.fo, {'run_id': first['run_id'], 'claim_id': first['claim_id'],
            'expected_revision': original['revision_token'], 'operation_key': 'before-peer'})
        pack = arrival_pack(1)
        pack['claims'][0]['tour_code'] = arrival_pack()['claims'][0]['tour_code']
        pack['metadata']['source_sha256'] = fingerprint(pack['claims'])
        second = self.app.admit_arrival(pack, predictions=build_batch(pack), receipt=receipt(pack))
        self.assertEqual(len(self.app.queue_view(self.fo)['claims']), 2)
        with self.app._tx() as db:
            self.assertEqual(self.app.harness._batch(db, prepared['batch']['batch_id'])['state'], 'Stale')
        self.app = Application(self.path)

        for item in (first, second):
            claim = self.app.claim_view(self.fo, item['run_id'], item['claim_id'])
            self.assertTrue(claim['reconciliation_required'])
            self.assertEqual(claim['calculation']['status'], 'NeedsInformation')
            self.assertIn('DUPLICATE_TOUR_CLAIMS', claim['calculation']['reasons'])
            self.assertIsNone(claim['calculation']['calculated_amount'])
            with self.assertRaises(WorkflowError):
                self.app.prepare_review(self.fo, {'run_id': item['run_id'], 'claim_id': item['claim_id'],
                    'expected_revision': claim['revision_token'], 'operation_key': 'peer-' + item['claim_id']})
        self.assertEqual(self.app.admit_arrival(pack, predictions=build_batch(pack), receipt=receipt(pack)), second)

    def test_missing_replacement_is_retained_for_review(self):
        self.configure()
        pack = arrival_pack(1)
        pack['claims'][0]['replaces_claim_id'] = 'C-TEST-A'
        pack['metadata']['source_sha256'] = fingerprint(pack['claims'])
        result = self.app.admit_arrival(pack, predictions=build_batch(pack), receipt=receipt(pack))
        claim = self.app.claim_view(self.fo, result['run_id'], result['claim_id'])
        self.assertTrue(claim['reconciliation_required'])
        self.assertIn('INCOMPLETE_CLAIM_FAMILY', claim['calculation']['reasons'])

    def test_session_http_composition_reuses_separate_existing_account_store(self):
        self.configure()
        account_path = Path(self.temp.name) / 'existing-accounts.sqlite'
        accounts = LocalAccounts(account_path)
        token = accounts.ensure_bootstrap().read_text().strip()
        accounts.setup(token,
            {'username': 'finance.demo', 'display_name': 'Demo Finance', 'password': 'fictional-finance-password'},
            {'username': 'engineer.demo', 'display_name': 'Demo Engineer', 'password': 'fictional-engineer-password'})
        web = Path(self.temp.name) / 'web'
        web.mkdir()
        (web / 'index.html').write_text('<html><head></head><body>demo</body></html>')
        server = POCServer(('127.0.0.1', 0), self.app, accounts, web)
        self.addCleanup(server.server_close)
        self.assertEqual(server.accounts.path, account_path)
        token, user, csrf = server.accounts.login('finance.demo', 'fictional-finance-password')
        self.assertTrue(token and csrf)
        self.assertEqual(server.application.queue_view(user)['claims'], [])
        with self.app._tx() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='app_accounts'").fetchone())

    def test_empty_intake_engineering_panels_distinguish_live_provider_from_offline_jobs(self):
        self.configure()
        self.app.intake_worker = object()  # Host attached live worker; no network client.
        before = self.app.engineering_overview(self.engineer)
        self.assertEqual(before['counts']['quality'], 0)
        for panel in ('flags', 'cost', 'evaluations', 'runs', 'quality', 'datasets', 'models', 'policies', 'privacy', 'activity'):
            with self.subTest(panel=panel):
                value = self.app.engineering_panel(self.engineer, panel)
                self.assertEqual(value['panel'], panel)
        privacy = self.app.engineering_panel(self.engineer, 'privacy')
        provider = next(row for row in privacy['records'] if row['control'] == 'Provider execution')
        self.assertEqual(provider['state'], 'Enabled for live intake')
        self.assertEqual(provider['observed_external_calls'], 0)
        models = self.app.engineering_panel(self.engineer, 'models')
        self.assertNotIn('no provider or deployment is configured', models['availability'])

    def test_engineering_provider_usage_counts_saved_attempts_once_without_billing_claim(self):
        self.configure()
        self.app.intake_worker = object()
        pack = arrival_pack()
        batch = build_batch(pack)
        batch['usage'] = {'external_calls': 1, 'model_input_tokens': 123, 'model_output_tokens': 45, 'retries': 0}
        self.app.admit_arrival(pack, predictions=batch, receipt=receipt(pack))
        overview = self.app.engineering_overview(self.engineer)
        usage = overview['metrics']['intake_provider_usage']
        self.assertEqual(usage['external_calls'], 1)
        self.assertEqual(usage['model_input_tokens'], 123)
        self.assertEqual(usage['model_output_tokens'], 45)
        self.assertIsNone(usage['billing_usd'])
        with self.app._tx() as db:
            db.execute('CREATE TABLE intake_jobs(predictions TEXT)')
            db.execute('INSERT INTO intake_jobs VALUES(?)', (json.dumps(batch),))
        # Stored provider response and admitted run are the same attempt.
        usage = self.app.engineering_overview(self.engineer)['metrics']['intake_provider_usage']
        self.assertEqual(usage['external_calls'], 1)
        privacy = self.app.engineering_panel(self.engineer, 'privacy')
        provider = next(row for row in privacy['records'] if row['control'] == 'Provider execution')
        self.assertEqual(provider['observed_external_calls'], 1)


if __name__ == '__main__':
    unittest.main()
