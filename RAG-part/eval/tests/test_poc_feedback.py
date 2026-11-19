"""Feedback mutations exercise real SQLite and FinanceHarness transactions."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from eval.fixtures.harness_example import trusted_pack_fixture
from poc.wayfarer_poc.common import AppUser
from poc.wayfarer_workflow.authority import PackAuthority
from poc.wayfarer_workflow.harness import FinanceHarness
from poc.wayfarer_workflow.identity import Principal
from poc.wayfarer_workflow.runner import build_batch
from poc.wayfarer_workflow.store import WorkflowError, canonical, fingerprint

try:
    from poc.wayfarer_poc.feedback import FeedbackMixin
except ImportError:
    FeedbackMixin = object


class FeedbackApplication(FeedbackMixin):
    """Only the shared Application hooks; all feature/storage code stays real."""
    def __init__(self, path, *, initialize=True):
        self.path = path
        self.harness = FinanceHarness(path)
        if initialize:
            with self._tx() as db:
                self.initialize_feedback(db)
                db.execute('CREATE TABLE IF NOT EXISTS app_configurations(version TEXT PRIMARY KEY,payload TEXT NOT NULL)')
                db.execute("INSERT OR IGNORE INTO app_configurations VALUES('offline-candidate-v1','{}')")
                db.execute('CREATE TABLE IF NOT EXISTS app_jobs(job_id TEXT PRIMARY KEY,kind TEXT,state TEXT,payload TEXT,result TEXT,created_at TEXT,completed_at TEXT)')

    def _tx(self):
        return self.harness._transaction()

    def _claim(self, db, run_id, claim_id):
        return self.harness._claim(db, run_id, claim_id)

    def _audit(self, db, run_id, action, user, metadata):
        return self.harness._audit(db, run_id, action, user.principal, metadata)

    def _flag_snapshot(self, db, user, run_id, claim_id, expected_revision, document_id, locator):
        claim = self._claim(db, run_id, claim_id)
        self.harness._expected(claim, expected_revision)
        if document_id != 'document-claim' or locator not in ('', None, 'block-1'):
            raise WorkflowError('DOCUMENT_NOT_FOUND')
        locator = locator or 'block-1'
        return {'run_id': run_id, 'claim_id': claim_id, 'revision': claim['revision'],
                'revision_token': claim['revision_token'], 'material_fingerprint': claim['material_fingerprint'],
                'context_digest': 'context-fixture', 'source_digest': 'source-fixture',
                'configuration_version': 'offline-current-v1',
                'original_classification': claim['calculation']['status'] if claim['calculation'] else None,
                'workflow_state': claim['state'], 'claimed_amount': claim['input']['claimed_amount'],
                'calculated_amount': claim['calculation']['calculated_amount'] if claim['calculation'] else None,
                'document_id': document_id, 'document_digest': 'doc-fixture', 'locator': locator,
                'source_summary': 'Total claimed S$350.00', 'provenance': {'kind': 'fictional_fixture'}}

    def _return_in_transaction(self, db, user, run_id, claim_id, expected_revision, reason):
        current = self._claim(db, run_id, claim_id)
        self.harness._expected(current, expected_revision)
        if reason == 'REJECT_TEST_RETURN':
            raise WorkflowError('RETURN_DENIED')
        self.harness._invalidate(db, run_id, [claim_id])
        self.harness._state(db, run_id, claim_id, 'Returned')
        self._audit(db, run_id, 'RETURN', user, {'claim_ids': [claim_id], 'reason_code': reason})
        return self._claim(db, run_id, claim_id)

    def _verification_ok(self, db, flag, job_id):
        row = db.execute('SELECT * FROM app_jobs WHERE job_id=?', (job_id,)).fetchone()
        if not row or row['state'] != 'Completed':
            return False
        payload, result = json.loads(row['payload']), json.loads(row['result'])
        return (flag['root_cause'] == 'extraction' and result.get('passed') is True and flag['flag_id'] in payload.get('flag_ids', [])
                and payload.get('source_digest') == flag['snapshot']['source_digest']
                and payload.get('candidate_version') == flag['candidate_version'])


class PocFeedbackTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNot(FeedbackMixin, object, 'FeedbackMixin is not implemented')
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'workspace.sqlite'
        pack = trusted_pack_fixture()
        harness = FinanceHarness(self.path, PackAuthority(pack))
        batch = build_batch(pack)
        harness.import_batch(batch, Principal('fixture-import', 'Fixture importer', {'read', 'intake'}), 'fixture-import-key')
        self.run_id = batch['run_id']
        self.app = FeedbackApplication(self.path)
        self.fo = AppUser('fo-one', 'fo.one', 'Finance One', 'finance')
        self.other = AppUser('fo-two', 'fo.two', 'Finance Two', 'finance')
        self.engineer = AppUser('eng-one', 'eng.one', 'Engineer One', 'engineer')

    def claim(self):
        with self.app._tx() as db:
            return self.app._claim(db, self.run_id, 'C-TEST-A')

    def flag_body(self, **patch):
        return {'run_id': self.run_id, 'claim_id': 'C-TEST-A', 'expected_revision': self.claim()['revision_token'],
                'category': 'wrong_fact', 'note': 'Please verify this fictional amount against the source.',
                'document_id': 'document-claim', 'locator': 'block-1', 'operation_key': 'flag-create', **patch}

    def create_flag(self, **patch):
        return self.app.create_flag(self.fo, self.flag_body(**patch))['flag']

    def transition(self, flag, state, key, **patch):
        return self.app.transition_flag(self.engineer, {
            'flag_id': flag['flag_id'], 'expected_version': flag['version'], 'to_state': state,
            'note': 'Reviewed the fictional source context.', 'operation_key': key, **patch,
        })['flag']

    def confirmed(self):
        flag = self.create_flag()
        flag = self.transition(flag, 'Investigating', 'investigate')
        return self.transition(flag, 'Confirmed', 'confirm', root_cause='extraction')

    def test_flag_snapshot_is_server_owned_and_not_financial_workflow_classification(self):
        selected = self.claim()
        batch = self.app.harness.create_batch(self.run_id, ['C-TEST-A'], {'C-TEST-A': selected['revision_token']}, self.fo.principal, 'prepare-fixture')
        self.app.harness.decide(batch['batch_id'], batch['digest'], 'approve', True, None, self.fo.principal, 'approve-fixture')
        flag = self.create_flag()
        self.assertEqual(flag['snapshot']['original_classification'], 'ReviewReady')
        self.assertEqual(flag['snapshot']['workflow_state'], 'Approved')
        self.assertEqual(flag['snapshot']['calculated_amount'], '350.00')
        self.assertEqual(flag['version'], 1)
        self.assertEqual(self.claim()['state'], 'Approved')
        with self.assertRaisesRegex(WorkflowError, '^INVALID_REQUEST$'):
            self.app.create_flag(self.fo, self.flag_body(operation_key='forged', calculated_amount='999.00'))

    def test_flag_and_held_return_commit_together_and_replay_original_receipt_first(self):
        old = self.claim()
        self.app.harness.correct(self.run_id, 'C-TEST-A', {'rooming_guests': None}, old['revision_token'],
                                 Principal(self.fo.actor_id, self.fo.display_name, {'correct'}), 'make-held', 'EVIDENCE_CORRECTION')
        body = self.flag_body(return_reason='EVIDENCE_REQUIRED')
        result = self.app.create_flag(self.fo, body)
        self.assertTrue(result['returned'])
        self.assertEqual(result['claim']['state'], 'Returned')
        self.assertIsNone(result['flag']['snapshot']['calculated_amount'])
        progressed = self.transition(result['flag'], 'Investigating', 'after-return')
        self.assertEqual(progressed['version'], 2)
        self.assertEqual(self.app.create_flag(self.fo, body), result)
        self.assertEqual(len(self.app.list_flags(self.fo)), 1)

    def test_failed_return_rolls_back_flag_operation_and_finance_state(self):
        before = self.claim()
        with self.assertRaisesRegex(WorkflowError, '^RETURN_DENIED$'):
            self.app.create_flag(self.fo, self.flag_body(return_reason='REJECT_TEST_RETURN'))
        self.assertEqual(self.app.list_flags(self.fo), [])
        self.assertEqual(self.claim(), before)
        with self.app._tx() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM h_operations WHERE operation_key='flag-create'").fetchone()[0], 0)

    def test_duplicate_stale_and_cross_role_commands_are_rejected(self):
        flag = self.create_flag()
        with self.assertRaisesRegex(WorkflowError, '^DUPLICATE_FLAG$'):
            self.app.create_flag(self.fo, self.flag_body(operation_key='duplicate'))
        with self.assertRaisesRegex(WorkflowError, '^PERMISSION_DENIED$'):
            self.app.create_flag(self.engineer, self.flag_body(operation_key='engineer-create'))
        with self.assertRaisesRegex(WorkflowError, '^PERMISSION_DENIED$'):
            self.app.transition_flag(self.fo, {'flag_id': flag['flag_id'], 'expected_version': 1, 'to_state': 'Investigating', 'note': 'Review', 'operation_key': 'fo-triage'})
        next_flag = self.transition(flag, 'Investigating', 'triage')
        with self.assertRaisesRegex(WorkflowError, '^STALE_FLAG$'):
            self.transition(flag, 'Confirmed', 'stale-triage')
        self.assertEqual(self.app.flag_detail(self.engineer, flag['flag_id'])['version'], next_flag['version'])
        with self.assertRaisesRegex(WorkflowError, '^PERMISSION_DENIED$'):
            self.app.flag_detail(self.other, flag['flag_id'])
        self.assertEqual(self.app.list_flags(self.other), [])

    def test_blank_locator_uses_canonical_safe_block_and_deduplicates_explicit_locator(self):
        flag = self.create_flag(locator='')
        self.assertEqual(flag['snapshot']['locator'], 'block-1')
        self.assertEqual(flag['locator'], 'block-1')
        with self.assertRaisesRegex(WorkflowError, '^DUPLICATE_FLAG$'):
            self.app.create_flag(self.fo, self.flag_body(operation_key='same-explicit-block'))

    def test_lifecycle_notes_configuration_and_actual_verification_scope_are_required(self):
        flag = self.confirmed()
        for patch in ({'note': '', 'candidate_version': 'offline-candidate-v1'}, {'candidate_version': 'unknown-config'}):
            with self.subTest(patch=patch):
                with self.assertRaises(WorkflowError):
                    self.transition(flag, 'Fixing', 'invalid-fix', **patch)
        fixing = self.transition(flag, 'Fixing', 'fix', candidate_version='offline-candidate-v1')
        self.assertEqual(fixing['candidate_version'], 'offline-candidate-v1')
        self.assertEqual(len(self.app.list_flags(self.engineer, {'state': 'pending'})), 1)
        with self.assertRaisesRegex(WorkflowError, '^VERIFICATION_REQUIRED$'):
            self.transition(fixing, 'Verified', 'no-verification', verification_job_id='unknown-job')
        with self.app._tx() as db:
            for job_id, candidate, scoped in (('wrong-source', 'offline-candidate-v1', 'wrong-source'), ('wrong-config', 'other', 'source-fixture'), ('passing', 'offline-candidate-v1', 'source-fixture')):
                payload = {'flag_ids': [flag['flag_id']], 'candidate_version': candidate, 'source_digest': scoped}
                db.execute('INSERT INTO app_jobs VALUES(?,?,?,?,?,?,?)', (job_id, 'comparison', 'Completed', canonical(payload), '{"passed":true}', 'time', 'time'))
        for invalid in ('wrong-source', 'wrong-config'):
            with self.assertRaisesRegex(WorkflowError, '^VERIFICATION_REQUIRED$'):
                self.transition(fixing, 'Verified', invalid, verification_job_id=invalid)
        verified = self.transition(fixing, 'Verified', 'verify', verification_job_id='passing')
        self.assertEqual(verified['state'], 'Verified')
        self.assertEqual(len(self.app.list_flags(self.engineer, {'state': 'pending'})), 0)
        self.assertEqual([event['to_state'] for event in verified['history']], ['New', 'Investigating', 'Confirmed', 'Fixing', 'Verified'])

    def test_transition_replay_precedes_stale_checks_and_preserves_receipt(self):
        flag = self.create_flag()
        body = {'flag_id': flag['flag_id'], 'expected_version': 1, 'to_state': 'Investigating', 'note': 'Reviewing source.', 'operation_key': 'replayed-transition'}
        receipt = self.app.transition_flag(self.engineer, body)
        self.transition(receipt['flag'], 'Confirmed', 'later-confirm')
        self.assertEqual(self.app.transition_flag(self.engineer, body), receipt)
        with self.assertRaisesRegex(WorkflowError, '^OPERATION_CONFLICT$'):
            self.app.transition_flag(self.engineer, {**body, 'note': 'A different request.'})

    def test_verification_checks_the_requested_root_cause_against_evidence(self):
        flag = self.transition(self.confirmed(), 'Fixing', 'cause-fix', candidate_version='offline-candidate-v1')
        with self.app._tx() as db:
            payload = {'flag_ids': [flag['flag_id']], 'candidate_version': 'offline-candidate-v1', 'source_digest': 'source-fixture'}
            db.execute('INSERT INTO app_jobs VALUES(?,?,?,?,?,?,?)', ('cause-proof', 'comparison', 'Completed', canonical(payload), '{"passed":true}', 'time', 'time'))
        with self.assertRaisesRegex(WorkflowError, '^VERIFICATION_REQUIRED$'):
            self.transition(flag, 'Verified', 'change-cause', root_cause='policy', verification_job_id='cause-proof')
        current = self.app.flag_detail(self.engineer, flag['flag_id'])
        self.assertEqual(current['state'], 'Fixing')
        self.assertEqual(current['root_cause'], 'extraction')

    def test_confirmed_candidate_is_unlabeled_unique_and_receipt_replays_after_progress(self):
        flag = self.confirmed()
        body = {'flag_id': flag['flag_id'], 'expected_version': flag['version'], 'operation_key': 'candidate'}
        result = self.app.queue_flag_candidate(self.engineer, body)
        self.assertEqual(result['candidate']['state'], 'Unlabeled')
        self.assertIsNone(result['candidate']['label'])
        fixing = self.transition(result['flag'], 'Fixing', 'candidate-fix', candidate_version='offline-candidate-v1')
        self.assertEqual(self.app.queue_flag_candidate(self.engineer, body), result)
        second = self.app.queue_flag_candidate(self.engineer, {**body, 'expected_version': fixing['version'], 'operation_key': 'candidate-again'})
        self.assertEqual(second['candidate']['candidate_id'], result['candidate']['candidate_id'])
        with self.app._tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM app_feedback_candidates').fetchone()[0], 1)

    def test_notes_are_minimized_and_diagnostics_do_not_copy_free_text(self):
        flag = self.create_flag(note='Ask person@example.test about X12345678A and +65 8123 4567.')
        self.assertNotIn('person@example.test', flag['note'])
        self.assertNotIn('X12345678A', flag['note'])
        self.assertNotIn('8123', flag['note'])
        audit = self.app.harness.audit(self.fo.principal, self.run_id)
        self.assertNotIn('Ask person', canonical(audit))
        self.assertNotIn('source_summary', canonical(audit))

    def test_preferences_and_drafts_persist_actor_owned_versions_and_replay(self):
        initial = self.app.preferences(self.fo)
        self.assertEqual(initial, {'version': 1, 'value': {}})
        body = {'expected_version': 1, 'value': {'theme': 'dark', 'density': 'compact', 'documents': {'doc-one': {'page': 2, 'zoom': 1.25}}}, 'operation_key': 'preferences'}
        receipt = self.app.save_preferences(self.fo, body)
        self.assertEqual(receipt['version'], 2)
        self.assertEqual(self.app.save_preferences(self.fo, body), receipt)
        self.assertEqual(self.app.preferences(self.other), {'version': 1, 'value': {}})
        with self.assertRaisesRegex(WorkflowError, '^STALE_PREFERENCES$'):
            self.app.save_preferences(self.fo, {**body, 'operation_key': 'stale-prefs'})
        draft = self.app.draft(self.fo, 'flag', self.run_id + '/C-TEST-A')
        self.assertEqual(draft['version'], 1)
        saved = self.app.save_draft(self.fo, {'kind': 'flag', 'scope': self.run_id + '/C-TEST-A', 'expected_version': 1, 'value': {'category': 'wrong_fact', 'note': 'Draft asks a question.'}, 'revision_token': self.claim()['revision_token'], 'operation_key': 'draft'})
        restarted = FeedbackApplication(self.path)
        self.assertEqual(restarted.preferences(self.fo), receipt)
        self.assertEqual(restarted.draft(self.fo, 'flag', self.run_id + '/C-TEST-A'), saved)
        self.assertEqual(restarted.draft(self.other, 'flag', self.run_id + '/C-TEST-A')['value'], {})

    def test_preferences_and_drafts_reject_consent_secrets_and_unknown_payloads(self):
        for value in ({'consent': True}, {'theme': 'dark', 'documents': {'x': {'password': 'never-save'}}}, {'unknown': 'value'}):
            with self.assertRaisesRegex(WorkflowError, '^INVALID_PREFERENCES$'):
                self.app.save_preferences(self.fo, {'expected_version': 1, 'value': value, 'operation_key': 'bad-pref'})
        for value in ({'note': 'safe', 'consent': True}, {'password': 'secret'}, {'note': {'nested': 'value'}}):
            with self.assertRaisesRegex(WorkflowError, '^INVALID_DRAFT$'):
                self.app.save_draft(self.fo, {'kind': 'flag', 'scope': 'one', 'expected_version': 1, 'value': value, 'operation_key': 'bad-draft'})
        with self.assertRaisesRegex(WorkflowError, '^PERMISSION_DENIED$'):
            self.app.draft(self.fo, 'resolution', 'one')

    def test_malformed_draft_kinds_and_nonobject_queries_have_finite_errors(self):
        for kind in ([], {}, None):
            with self.subTest(kind=kind):
                with self.assertRaisesRegex(WorkflowError, '^INVALID_DRAFT$'):
                    self.app.draft(self.fo, kind, 'one')
        with self.assertRaisesRegex(WorkflowError, '^INVALID_REQUEST$'):
            self.app.list_flags(self.engineer, [])


if __name__ == '__main__':
    unittest.main()
