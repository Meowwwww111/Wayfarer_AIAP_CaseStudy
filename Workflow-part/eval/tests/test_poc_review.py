"""Real application review commands keep Finance authority and durable receipts."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from eval.fixtures.harness_example import trusted_pack_fixture
from poc.wayfarer_poc.application import Application
from poc.wayfarer_poc.common import AppUser
from poc.wayfarer_workflow.exports import SYNTHETIC_TEMPLATE, validate_workbook
from poc.wayfarer_workflow.identity import Principal
from poc.wayfarer_workflow.store import WorkflowError


class PocReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'poc.sqlite'
        self.app = Application(self.path)
        self.run_id = self.app.admit_pack(trusted_pack_fixture())['run_id']
        self.fo = AppUser('finance-review', 'finance.review', 'Review Finance', 'finance')
        self.other = AppUser('finance-other', 'finance.other', 'Other Finance', 'finance')
        self.engineer = AppUser('engineer-review', 'engineer.review', 'Review Engineer', 'engineer')

    def claim(self, claim_id='C-TEST-A'):
        return self.app.claim_view(self.fo, self.run_id, claim_id)

    def prepare(self, key='prepare-one', claim_id='C-TEST-A'):
        return self.app.prepare_review(self.fo, {'run_id': self.run_id, 'claim_id': claim_id,
            'expected_revision': self.claim(claim_id)['revision_token'], 'operation_key': key})

    def decision_body(self, prepared, key='decision-one', **patches):
        batch = prepared['batch']
        return {'batch_id': batch['batch_id'], 'digest': batch['digest'], 'decision': 'approve',
                'consent': True, 'operation_key': key, **patches}

    def stage(self, claim_id='C-TEST-A', key='reprocess-one'):
        job = self.app.run_job(self.engineer, {'kind': 'reprocess', 'dataset_id': 'offline-development-v1',
            'baseline_version': 'offline-current-v1', 'candidate_version': 'offline-candidate-v1',
            'run_id': self.run_id, 'claim_ids': [claim_id], 'operation_key': key})
        self.assertEqual(job['state'], 'Completed')
        return job['result']['reprocess_candidates'][0]

    def finance_correction(self, claim_id, patch_value, key='manual-correction'):
        """Simulate a prior authorized correction while retaining original custody."""
        current = self.claim(claim_id)
        with self.app._tx() as db:
            source = db.execute('SELECT source_json FROM app_sources WHERE run_id=? AND claim_id=? AND revision=?',
                                (self.run_id, claim_id, current['revision'])).fetchone()[0]
        correcting = Principal(self.fo.actor_id, self.fo.display_name, {'correct'})
        changed = self.app.harness.correct(self.run_id, claim_id, patch_value, current['revision_token'],
                                           correcting, key, 'EVIDENCE_CORRECTION')
        with self.app._tx() as db:
            import json
            db.execute('INSERT INTO app_sources VALUES(?,?,?,?)', (self.run_id, claim_id, changed['revision'], source))
            self.app._store_documents(db, self.run_id, claim_id, changed['revision'], json.loads(source))
        return changed

    def export_selection(self, *ids):
        return {'claims': [{'run_id': self.run_id, 'claim_id': cid,
            'expected_revision': self.claim(cid)['revision_token'],
            'batch_id': self.claim(cid)['active_batch']['batch_id'],
            'digest': self.claim(cid)['active_batch']['digest']} for cid in ids]}

    def test_combined_export_uses_exact_approved_rows_totals_and_provenance(self):
        from io import BytesIO
        from zipfile import ZipFile
        from poc.wayfarer_workflow.exports import _read_sheet
        for cid in ('C-TEST-A', 'C-TEST-B'):
            self.app.review_decision(self.fo, self.decision_body(self.prepare('prepare-' + cid, cid), 'approve-' + cid))
        before = self.app.queue_view(self.fo)
        body = self.export_selection('C-TEST-A', 'C-TEST-B')
        data = self.app.export_selection(self.fo, body)
        self.assertEqual(self.app.export_selection(self.fo, body), data)
        with ZipFile(BytesIO(data)) as book:
            claims = _read_sheet(book.read('xl/worksheets/sheet1.xml'))
            self.assertEqual([[v for _, v in row] for row in claims], [
                ['claim_id', 'tour_code', 'claimed_sgd', 'approved_sgd'],
                ['C-TEST-A', 'AS-TEST-A', '350.00', '350.00'],
                ['C-TEST-B', 'AS-TEST-B', '420.00', '420.00']])
            self.assertEqual(claims[1][3][0], 'n')
            self.assertIn(('n', '770.00'), _read_sheet(book.read('xl/worksheets/sheet2.xml'))[1])
            refs = _read_sheet(book.read('xl/worksheets/sheet3.xml'))
            self.assertEqual(len(refs), 3)
            self.assertIn(('inlineStr', body['claims'][1]['batch_id']), refs[2])
        with ZipFile(BytesIO(self.app.export_selection(self.fo, self.export_selection('C-TEST-B')))) as book:
            self.assertEqual(len(_read_sheet(book.read('xl/worksheets/sheet1.xml'))), 2)
        self.assertEqual(self.app.queue_view(self.fo), before)
        with self.assertRaisesRegex(WorkflowError, 'PERMISSION_DENIED'):
            self.app.export_selection(self.engineer, body)
        with self.assertRaisesRegex(WorkflowError, 'INVALID_REQUEST'):
            self.app.export_selection(self.fo, {'claims': [body['claims'][0]] * 2})
        for field, value in (('digest', '0' * 64), ('run_id', 'wrong-run'), ('claim_id', 'C-TEST-B')):
            invalid = {'claims': [{**body['claims'][0], field: value}]}
            with self.assertRaisesRegex(WorkflowError, 'EXPORT_INTEGRITY'):
                self.app.export_selection(self.fo, invalid)
        for claims in ([], None, [None]):
            with self.assertRaisesRegex(WorkflowError, 'INVALID_REQUEST'):
                self.app.export_selection(self.fo, {'claims': claims})
        with self.app._tx() as db:
            artifact = Path(db.execute('SELECT path FROM h_exports LIMIT 1').fetchone()[0])
        artifact.write_bytes(b'tampered')
        with self.assertRaisesRegex(WorkflowError, 'EXPORT_INTEGRITY'):
            self.app.export_selection(self.fo, body)

    def test_combined_export_rejects_pending_unapproved_and_changed_revisions(self):
        prepared = self.prepare()
        body = self.export_selection('C-TEST-A')
        with self.assertRaisesRegex(WorkflowError, 'APPROVAL_REQUIRED'):
            self.app.export_selection(self.fo, body)
        with patch.object(self.app.harness, '_finalize_export', side_effect=WorkflowError('TEST_INTERRUPTION')):
            self.app.review_decision(self.fo, self.decision_body(prepared))
        with self.assertRaisesRegex(WorkflowError, 'EXPORT_OUTCOME_UNKNOWN'):
            self.app.export_selection(self.fo, self.export_selection('C-TEST-A'))
        self.app.recover_operation(self.fo, {'operation_key': 'decision-one'})
        body = self.export_selection('C-TEST-A')
        self.finance_correction('C-TEST-A', {'days': 6})
        with self.assertRaisesRegex(WorkflowError, 'STALE_REVISION|STALE_SNAPSHOT'):
            self.app.export_selection(self.fo, body)

    def test_actual_400_claim_queue_and_held_return_never_create_payable_batch(self):
        app = Application(Path(self.temp.name) / 'large.sqlite')
        app.seed_demo(400)
        queue = app.queue_view(self.fo)
        self.assertEqual(len(queue['claims']), 400)
        self.assertTrue(all(claim['calculation']['calculated_amount'] is None or isinstance(claim['calculation']['calculated_amount'], str) for claim in queue['claims']))
        held = next(claim for claim in queue['claims'] if claim['claim_id'] == 'C-DEMO-0003')
        self.assertEqual(held['assessment'], 'hold')
        self.assertIsNone(held['calculation']['calculated_amount'])
        body = {'run_id': queue['run_id'], 'claim_id': held['claim_id'], 'expected_revision': held['revision_token'],
                'reason_code': 'EVIDENCE_REQUIRED', 'operation_key': 'return-held'}
        receipt = app.return_review(self.fo, body)
        self.assertEqual(receipt['claim']['state'], 'Returned')
        self.assertEqual(app.return_review(self.fo, body), receipt)
        with app._tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM h_batches').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM h_exports').fetchone()[0], 0)
        self.assertTrue(any(claim['duplicates'] for claim in queue['claims']))

    def test_exact_personal_approval_checked_export_and_replay(self):
        prepared = self.prepare()
        with self.assertRaisesRegex(WorkflowError, '^CONSENT_REQUIRED$'):
            self.app.review_decision(self.fo, self.decision_body(prepared, consent=False))
        with self.assertRaisesRegex(WorkflowError, '^PERMISSION_DENIED$'):
            self.app.review_decision(self.engineer, self.decision_body(prepared))
        body = self.decision_body(prepared)
        receipt = self.app.review_decision(self.fo, body)
        self.assertEqual(receipt['handoff'], 'Exported')
        self.assertIsNone(receipt['export_error'])
        batch = receipt['batch']
        self.assertEqual(batch['approval']['actor_id'], self.fo.actor_id)
        self.assertEqual(batch['approval']['snapshot_digest'], batch['digest'])
        workbook = self.app.export_artifact(self.fo, batch['batch_id'], batch['digest'])
        validation = validate_workbook(workbook, batch, batch['approval'], SYNTHETIC_TEMPLATE)
        self.assertEqual(validation['member_ids'], ['C-TEST-A'])
        self.assertEqual(self.app.review_decision(self.fo, body), receipt)
        self.assertEqual(self.app.recover_operation(self.fo, {'operation_key': body['operation_key']}), receipt)
        with self.app._tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM h_exports').fetchone()[0], 1)
        with self.assertRaisesRegex(WorkflowError, '^PERMISSION_DENIED$'):
            self.app.export_artifact(self.engineer, batch['batch_id'], batch['digest'])
        with self.assertRaisesRegex(WorkflowError, '^PERMISSION_DENIED$'):
            self.app.operation_view(self.other, body['operation_key'])

    def test_stale_prepared_snapshot_rejects_decision_and_persists_failed_receipt(self):
        prepared = self.prepare()
        self.finance_correction('C-TEST-A', {'rooming_guests': 31})
        body = self.decision_body(prepared)
        with self.assertRaisesRegex(WorkflowError, '^STALE_SNAPSHOT$'):
            self.app.review_decision(self.fo, body)
        receipt = self.app.operation_view(self.fo, body['operation_key'])
        self.assertEqual(receipt['status'], 'Failed')
        with self.app._tx() as db:
            historical = self.app.harness._batch(db, prepared['batch']['batch_id'])
            self.assertIsNone(historical['approval'])
            self.assertEqual(historical['state'], 'Stale')
            self.assertEqual(db.execute('SELECT count(*) FROM h_exports').fetchone()[0], 0)

    def test_prepare_reuses_owned_fresh_batch_and_replays_original_before_current_token(self):
        claim = self.claim()
        body = {'run_id': self.run_id, 'claim_id': claim['claim_id'], 'expected_revision': claim['revision_token'], 'operation_key': 'prepare-original'}
        receipt = self.app.prepare_review(self.fo, body)
        current = self.claim()
        reused = self.app.prepare_review(self.fo, {**body, 'expected_revision': current['revision_token'], 'operation_key': 'prepare-again'})
        self.assertEqual(reused['batch']['batch_id'], receipt['batch']['batch_id'])
        self.assertEqual(self.app.prepare_review(self.fo, body), receipt)
        with self.app._tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM h_batches').fetchone()[0], 1)

    def test_document_reads_require_finance_matching_digest_and_current_revision(self):
        claim = self.claim()
        manifest = self.app.document_manifest(self.fo, self.run_id, claim['claim_id'], claim['revision_token'])
        doc = next(doc for doc in manifest['documents'] if doc['kind'] == 'claim')
        content = self.app.document_content(self.fo, doc['document_id'], doc['digest'])
        self.assertIn('original PDF layout is not reproduced', content['projection'])
        self.assertEqual(content['pages'][0]['blocks'][0]['fields'], ['claimed_amount'])
        self.assertNotIn('passport', str(content).lower())
        for user, digest, code in ((self.engineer, doc['digest'], 'PERMISSION_DENIED'), (self.fo, 'wrong-digest', 'STALE_DOCUMENT')):
            with self.assertRaisesRegex(WorkflowError, '^' + code + '$'):
                self.app.document_content(user, doc['document_id'], digest)
        self.finance_correction('C-TEST-A', {'days': 6})
        with self.assertRaisesRegex(WorkflowError, '^STALE_DOCUMENT$'):
            self.app.document_content(self.fo, doc['document_id'], doc['digest'])

    def test_actual_flag_snapshot_keeps_validation_classification_after_finance_approval(self):
        prepared = self.prepare()
        result = self.app.review_decision(self.fo, self.decision_body(prepared))
        claim = self.claim()
        doc = next(item for item in claim['documents'] if item['kind'] == 'claim')
        body = {'run_id': self.run_id, 'claim_id': claim['claim_id'], 'expected_revision': claim['revision_token'],
                'category': 'other', 'note': 'Please check the fictional explanation.',
                'document_id': doc['document_id'], 'locator': '', 'operation_key': 'flag-exported'}
        flag = self.app.create_flag(self.fo, body)['flag']
        self.assertEqual(flag['snapshot']['original_classification'], 'ReviewReady')
        self.assertEqual(flag['snapshot']['workflow_state'], 'Exported')
        self.assertEqual(flag['snapshot']['claimed_amount'], '350.00')
        self.assertEqual(flag['snapshot']['calculated_amount'], '350.00')
        self.assertEqual(self.claim()['state'], 'Exported')
        self.assertEqual(self.app.export_artifact(self.fo, result['batch']['batch_id'], result['batch']['digest'])[:2], b'PK')

    def test_flag_cannot_claim_a_source_locator_without_its_document(self):
        claim = self.claim()
        body = {'run_id': self.run_id, 'claim_id': claim['claim_id'], 'expected_revision': claim['revision_token'],
                'category': 'wrong_fact', 'note': 'Check the source locator.', 'document_id': None,
                'locator': 'invented-block', 'operation_key': 'unbound-source-locator'}
        with self.assertRaisesRegex(WorkflowError, '^DOCUMENT_NOT_FOUND$'):
            self.app.create_flag(self.fo, body)
        self.assertEqual(self.app.list_flags(self.fo), [])

    def test_flag_provenance_tracks_adopted_revision_without_rewriting_original_context(self):
        before = self.claim()
        body = {'run_id': self.run_id, 'claim_id': before['claim_id'], 'expected_revision': before['revision_token'],
                'category': 'other', 'note': 'Check this revision explanation.', 'document_id': None,
                'locator': None, 'operation_key': 'flag-old-configuration'}
        original = self.app.create_flag(self.fo, body)['flag']
        original_snapshot = deepcopy(original['snapshot'])
        candidate = self.stage()
        adopted = self.app.adopt_candidate(self.fo, {'candidate_id': candidate['candidate_id'],
            'expected_revision': before['revision_token'], 'operation_key': 'adopt-configuration'})['claim']
        updated = self.app.create_flag(self.fo, {**body, 'expected_revision': adopted['revision_token'],
            'operation_key': 'flag-candidate-configuration'})['flag']
        self.assertEqual(updated['snapshot']['configuration_version'], candidate['configuration_version'])
        self.assertEqual(updated['snapshot']['configuration_version'], 'offline-candidate-v1')
        self.assertEqual(updated['snapshot']['revision'], before['revision'] + 1)
        self.assertEqual(self.app.flag_detail(self.fo, original['flag_id'])['snapshot'], original_snapshot)

    def test_actual_held_flag_and_return_is_atomic_and_immutable_on_replay(self):
        app = Application(Path(self.temp.name) / 'held.sqlite')
        app.seed_demo(3)
        claim = app.claim_view(self.fo, app.queue_view(self.fo)['run_id'], 'C-DEMO-0003')
        body = {'run_id': claim['run_id'], 'claim_id': claim['claim_id'], 'expected_revision': claim['revision_token'],
                'category': 'missed_issue', 'note': 'Missing group evidence needs checking.', 'document_id': None,
                'locator': None, 'return_reason': 'EVIDENCE_REQUIRED', 'operation_key': 'held-flag-return'}
        receipt = app.create_flag(self.fo, body)
        self.assertTrue(receipt['returned'])
        self.assertEqual(receipt['claim']['state'], 'Returned')
        self.assertIsNone(receipt['flag']['snapshot']['calculated_amount'])
        self.assertEqual(receipt['flag']['snapshot']['workflow_state'], 'NeedsInformation')
        self.assertEqual(app.create_flag(self.fo, body), receipt)
        with app._tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM app_flags').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT count(*) FROM h_batches').fetchone()[0], 0)

    def test_unrelated_child_key_cannot_be_used_as_approval_or_recovery_evidence(self):
        prepared = self.prepare()
        self.app.save_preferences(self.fo, {'expected_version': 1, 'value': {'theme': 'dark'}, 'operation_key': 'decision-one:approve'})
        body = self.decision_body(prepared)
        with self.assertRaisesRegex(WorkflowError, '^OPERATION_CONFLICT$'):
            self.app.review_decision(self.fo, body)
        self.assertEqual(self.app.operation_view(self.fo, 'decision-one')['status'], 'Failed')
        with self.assertRaisesRegex(WorkflowError, '^REQUEST_REJECTED$'):
            self.app.recover_operation(self.fo, {'operation_key': 'decision-one'})
        with self.app._tx() as db:
            self.assertIsNone(self.app.harness._batch(db, prepared['batch']['batch_id'])['approval'])
            self.assertEqual(db.execute('SELECT count(*) FROM h_exports').fetchone()[0], 0)

    def test_interrupted_export_recovers_same_approval_and_artifact_after_restart(self):
        prepared = self.prepare()
        body = self.decision_body(prepared)
        with patch.object(self.app.harness, '_finalize_export', side_effect=WorkflowError('TEST_INTERRUPTION')):
            uncertain = self.app.review_decision(self.fo, body)
        self.assertEqual(uncertain['export_error'], 'EXPORT_OUTCOME_UNKNOWN')
        self.assertEqual(self.app.operation_view(self.fo, 'decision-one')['status'], 'OutcomeUnknown')
        self.assertEqual(len(list(self.app.export_dir.glob('*.xlsx'))), 1)
        self.app = Application(self.path)
        recovered = self.app.recover_operation(self.fo, {'operation_key': 'decision-one'})
        self.assertEqual(recovered['handoff'], 'Exported')
        self.assertEqual(recovered['batch']['approval'], uncertain['batch']['approval'])
        self.assertEqual(len(list(self.app.export_dir.glob('*.xlsx'))), 1)
        self.assertEqual(self.app.review_decision(self.fo, body), recovered)

    def test_stale_reprocess_candidate_cannot_replace_a_new_finance_revision(self):
        candidate = self.stage()
        self.finance_correction('C-TEST-A', {'days': 6})
        before = self.claim()
        body = {'candidate_id': candidate['candidate_id'], 'expected_revision': before['revision_token'], 'operation_key': 'adopt-stale'}
        with self.assertRaisesRegex(WorkflowError, '^CANDIDATE_STALE$'):
            self.app.adopt_candidate(self.fo, body)
        self.assertEqual(self.claim(), before)
        with self.assertRaisesRegex(WorkflowError, '^PERMISSION_DENIED$'):
            self.app.adopt_candidate(self.engineer, body)

    def test_reprocessing_preserves_manual_values_and_cleared_missing_source_issues(self):
        app = Application(Path(self.temp.name) / 'manual.sqlite')
        app.seed_demo(3)
        self.app = app
        self.run_id = app.queue_view(self.fo)['run_id']
        cid = 'C-DEMO-0003'
        changed = self.finance_correction(cid, {'rooming_guests': 24})
        app.validate_review(self.fo, {'run_id': self.run_id, 'claim_id': cid,
            'expected_revision': changed['revision_token'], 'operation_key': 'validate-manual'})
        before = self.claim(cid)
        self.assertEqual(before['calculation']['calculated_amount'], '760.00')
        candidate = self.stage(cid)
        body = {'candidate_id': candidate['candidate_id'], 'expected_revision': before['revision_token'], 'operation_key': 'adopt-preserve-manual'}
        receipt = app.adopt_candidate(self.fo, body)
        after = receipt['claim']
        self.assertEqual(after['input']['rooming_guests'], 24)
        self.assertIn('rooming_guests', after['manual_fields'])
        self.assertNotIn('MISSING_ROOMING_TOTAL', after['input']['issues'])
        self.assertEqual(after['calculation']['calculated_amount'], '760.00')
        self.assertEqual(after['revision'], before['revision'] + 1)
        self.assertEqual(app.adopt_candidate(self.fo, body), receipt)
        self.assertEqual(after['revisions'][0]['calculation']['calculated_amount'], None)
        self.assertEqual(after['revisions'][1]['calculation']['calculated_amount'], '760.00')

    def test_adopting_after_export_preserves_approval_and_requires_reconciliation(self):
        approved = self.app.review_decision(self.fo, self.decision_body(self.prepare()))
        original_approval = deepcopy(approved['batch']['approval'])
        candidate = self.stage()
        current = self.claim()
        after = self.app.adopt_candidate(self.fo, {'candidate_id': candidate['candidate_id'],
            'expected_revision': current['revision_token'], 'operation_key': 'adopt-after-export'})['claim']
        self.assertTrue(after['reconciliation_required'])
        self.assertEqual(after['assessment'], 'hold')
        with self.app._tx() as db:
            old_batch = self.app.harness._batch(db, approved['batch']['batch_id'])
            self.assertEqual(old_batch['approval'], original_approval)
            self.assertEqual(old_batch['state'], 'ReconciliationRequired')
        with self.assertRaisesRegex(WorkflowError, '^STALE_SNAPSHOT$'):
            self.app.export_artifact(self.fo, old_batch['batch_id'], old_batch['digest'])
        with self.assertRaisesRegex(WorkflowError, '^RECONCILIATION_REQUIRED$'):
            self.app.prepare_review(self.fo, {'run_id': self.run_id, 'claim_id': after['claim_id'],
                'expected_revision': after['revision_token'], 'operation_key': 'prepare-on-hold'})


if __name__ == '__main__':
    unittest.main()
