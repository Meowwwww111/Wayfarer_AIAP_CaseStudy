"""Authoritative state, human decisions and recovery using fictional sources."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from eval.fixtures.harness_example import trusted_pack_fixture
from poc.wayfarer_workflow.authority import PackAuthority
from poc.wayfarer_workflow.harness import FinanceHarness
from poc.wayfarer_workflow.identity import DemoSessions, Principal
from poc.wayfarer_workflow.runner import build_batch
from poc.wayfarer_workflow.store import WorkflowError


class HarnessServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.pack = trusted_pack_fixture()
        self.batch = build_batch(self.pack)
        self.run_id = self.batch['run_id']
        self.sessions = DemoSessions()
        self.finance = self.sessions.resolve(self.sessions.create('finance'))
        self.reviewer = self.sessions.resolve(self.sessions.create('reviewer'))
        self.auditor = self.sessions.resolve(self.sessions.create('auditor'))
        self.processor = self.sessions.resolve(self.sessions.create('processor'))
        self.harness = FinanceHarness(self.root / 'harness.sqlite', PackAuthority(self.pack))
        self.harness.import_batch(self.batch, self.finance, 'initial-import')

    def tearDown(self):
        self.temp.cleanup()

    def claim(self, claim_id='C-TEST-A'):
        return self.harness.claim_detail(self.run_id, claim_id, self.finance)

    def snapshot(self, claim_ids=('C-TEST-A',), key='create-batch'):
        expected = {cid: self.claim(cid)['revision_token'] for cid in claim_ids}
        return self.harness.create_batch(self.run_id, list(claim_ids), expected, self.finance, key)

    def approve(self, snapshot, key='approve-batch'):
        return self.harness.decide(snapshot['batch_id'], snapshot['digest'], 'approve', True,
                                   None, self.finance, key)

    def test_selected_snapshot_excludes_unverified_claim_and_requires_server_consent(self):
        other = self.claim('C-TEST-B')
        self.harness.correct(self.run_id, 'C-TEST-B', {'rooming_guests': None},
                             other['revision_token'], self.finance, 'hold-b', 'EVIDENCE_CORRECTION')
        snapshot = self.snapshot()
        self.assertEqual([c['claim_id'] for c in snapshot['members']], ['C-TEST-A'])
        self.assertEqual(snapshot['totals'], {'SGD': '350.00'})
        with self.assertRaisesRegex(WorkflowError, 'CONSENT_REQUIRED'):
            self.harness.decide(snapshot['batch_id'], snapshot['digest'], 'approve', False,
                                None, self.finance, 'missing-consent')
        with self.assertRaisesRegex(WorkflowError, 'PERMISSION_DENIED'):
            self.harness.decide(snapshot['batch_id'], snapshot['digest'], 'approve', True,
                                None, self.auditor, 'auditor-approval')
        approved = self.approve(snapshot)
        self.assertEqual(approved['state'], 'Approved')
        self.assertEqual(approved['approval']['actor_id'], self.finance.actor_id)
        path = self.harness.export(snapshot['batch_id'], snapshot['digest'], self.finance,
                                   'selected-export', self.root / 'exports')
        self.assertTrue(path.is_file())

    def test_correction_keeps_history_and_requires_revalidation_and_fresh_approval(self):
        snapshot = self.snapshot()
        self.approve(snapshot)
        old = self.claim()
        revised = self.harness.correct(self.run_id, 'C-TEST-A', {'rooming_guests': 31},
                                       old['revision_token'], self.finance, 'correct-guests', 'EVIDENCE_CORRECTION')
        self.assertEqual(revised['state'], 'ExtractedUnverified')
        self.assertIsNone(revised['calculation'])
        self.assertEqual(len(revised['revisions']), 2)
        with self.assertRaisesRegex(WorkflowError, 'STALE'):
            self.harness.export(snapshot['batch_id'], snapshot['digest'], self.finance,
                                'stale-export', self.root / 'exports')
        with self.assertRaisesRegex(WorkflowError, 'CLAIM_NOT_READY'):
            self.snapshot(key='premature-snapshot')
        validated = self.harness.validate_revision(self.run_id, 'C-TEST-A', revised['revision_token'],
                                                   self.finance, 'validate-guests')
        self.assertEqual(validated['calculation']['calculated_amount'], '450.00')
        self.assertEqual(validated['state'], 'ReviewReady')
        fresh = self.snapshot(key='fresh-snapshot')
        self.assertNotEqual(fresh['digest'], snapshot['digest'])
        self.assertIsNone(fresh['approval'])
        reverted = self.harness.correct(self.run_id, 'C-TEST-A', {'rooming_guests': 19},
                                        self.claim()['revision_token'], self.finance, 'revert-guests', 'EVIDENCE_CORRECTION')
        self.assertEqual(reverted['revision'], 3)
        self.assertEqual(self.harness.get_batch(snapshot['batch_id'], self.finance)['state'], 'Stale')

    def test_return_and_reject_are_human_decisions_without_export_authority(self):
        snapshot = self.snapshot()
        returned = self.harness.decide(snapshot['batch_id'], snapshot['digest'], 'return', False,
                                       'EVIDENCE_REQUIRED', self.finance, 'return-a')
        self.assertEqual(returned['state'], 'Returned')
        self.assertEqual(self.claim()['state'], 'NeedsInformation')
        current = self.claim()
        changed = self.harness.correct(self.run_id, 'C-TEST-A', {'rooming_guests': 19},
                                       current['revision_token'], self.finance, 'resubmit-a', 'EVIDENCE_CORRECTION')
        self.harness.validate_revision(self.run_id, 'C-TEST-A', changed['revision_token'], self.finance, 'revalidate-a')
        another = self.snapshot(key='new-review-a')
        rejected = self.harness.decide(another['batch_id'], another['digest'], 'reject', False,
                                       'DUPLICATE_CLAIM', self.finance, 'reject-a')
        self.assertEqual(rejected['state'], 'Rejected')
        self.assertEqual(self.claim()['state'], 'Rejected')
        with self.assertRaisesRegex(WorkflowError, 'APPROVAL_REQUIRED'):
            self.harness.export(another['batch_id'], another['digest'], self.finance, 'denied-export', self.root / 'exports')

    def test_operation_keys_bind_actor_kind_scope_and_payload(self):
        snapshot = self.snapshot()
        approved = self.approve(snapshot)
        repeated = self.approve(snapshot)
        self.assertEqual(repeated, approved)
        with self.assertRaisesRegex(WorkflowError, 'OPERATION_CONFLICT'):
            self.harness.decide(snapshot['batch_id'], snapshot['digest'], 'return', False,
                                'EVIDENCE_REQUIRED', self.finance, 'approve-batch')
        events = self.harness.audit(self.finance, self.run_id)
        self.assertEqual(sum(e['action'] == 'APPROVE' for e in events), 1)

    def test_concurrent_identical_snapshot_creation_has_one_outcome(self):
        expected = {'C-TEST-A': self.claim()['revision_token']}
        def create():
            other = FinanceHarness(self.root / 'harness.sqlite')
            return other.create_batch(self.run_id, ['C-TEST-A'], expected, self.finance, 'concurrent-create')
        with ThreadPoolExecutor(max_workers=2) as executor:
            snapshots = list(executor.map(lambda _: create(), range(2)))
        self.assertEqual(snapshots[0]['batch_id'], snapshots[1]['batch_id'])
        self.assertEqual(len(self.harness.queue(self.finance, self.run_id)['batches']), 1)

    def test_policy_hr_changes_append_unverified_revisions_and_block_old_snapshots(self):
        snapshot = self.snapshot()
        self.approve(snapshot)
        self.harness.update_context(self.run_id, {'policy_version': 'example-v2', 'policy_approved': False,
                                                  'hr_version': 'hr-v2'}, self.finance, 'new-context')
        claim = self.claim()
        self.assertEqual(claim['revision'], 2)
        self.assertEqual(claim['state'], 'ExtractedUnverified')
        result = self.harness.validate_revision(self.run_id, 'C-TEST-A', claim['revision_token'], self.finance, 'blocked-policy')
        self.assertEqual(result['state'], 'PolicyBlocked')
        self.assertIsNone(result['calculation']['calculated_amount'])
        with self.assertRaisesRegex(WorkflowError, 'STALE'):
            self.harness.export(snapshot['batch_id'], snapshot['digest'], self.finance, 'old-policy-export', self.root / 'exports')

    def test_export_crash_is_recovered_from_committed_intent_without_a_second_file(self):
        snapshot = self.snapshot()
        self.approve(snapshot)
        with patch.object(self.harness, '_finalize_export', side_effect=OSError('PRIVATE FAILURE DETAIL')):
            with self.assertRaisesRegex(WorkflowError, 'EXPORT_OUTCOME_UNKNOWN'):
                self.harness.export(snapshot['batch_id'], snapshot['digest'], self.finance,
                                    'interrupted-export', self.root / 'exports')
        operation = self.harness.operation('interrupted-export', self.finance)
        self.assertEqual(operation['status'], 'OutcomeUnknown')
        resumed = FinanceHarness(self.root / 'harness.sqlite')
        recovered = resumed.recover_export('interrupted-export', self.finance, self.root / 'exports')
        self.assertEqual(recovered['status'], 'Complete')
        self.assertEqual(len(list((self.root / 'exports').glob('*.xlsx'))), 1)
        self.assertNotIn('PRIVATE FAILURE DETAIL', str(resumed.audit(self.finance, self.run_id)))

    def test_downstream_states_require_separate_human_evidence(self):
        snapshot = self.snapshot()
        self.approve(snapshot)
        self.harness.export(snapshot['batch_id'], snapshot['digest'], self.finance, 'export', self.root / 'exports')
        exported = self.harness.get_batch(snapshot['batch_id'], self.finance)
        self.assertEqual(exported['state'], 'Exported')
        unknown = self.harness.record_downstream(snapshot['batch_id'], 'IMPORT_OUTCOME_UNKNOWN', 'case-unknown',
                                                 snapshot['digest'], self.finance, 'unknown-import')
        self.assertEqual(unknown['state'], 'OutcomeUnknown')
        with self.assertRaisesRegex(WorkflowError, 'OUTCOME_UNKNOWN'):
            self.harness.export(snapshot['batch_id'], snapshot['digest'], self.finance, 'no-resend', self.root / 'exports')
        self.harness.record_downstream(snapshot['batch_id'], 'NOT_IMPORTED_CONFIRMED', 'accounting-check-1',
                                       snapshot['digest'], self.finance, 'not-imported')
        imported = self.harness.record_downstream(snapshot['batch_id'], 'IMPORT_CONFIRMED', 'import-evidence-1',
                                                  snapshot['digest'], self.finance, 'import-confirmed')
        self.assertEqual(imported['state'], 'ImportConfirmed')
        with self.assertRaisesRegex(WorkflowError, 'EVIDENCE_REUSED'):
            self.harness.record_downstream(snapshot['batch_id'], 'PAYMENT_RELEASE_CONFIRMED', 'import-evidence-1',
                                           snapshot['digest'], self.finance, 'same-evidence')
        released = self.harness.record_downstream(snapshot['batch_id'], 'PAYMENT_RELEASE_CONFIRMED', 'release-evidence-1',
                                                  snapshot['digest'], self.finance, 'release-confirmed')
        self.assertEqual(released['state'], 'PaymentReleaseConfirmed')

    def test_changed_exported_claim_requires_downstream_reconciliation(self):
        snapshot = self.snapshot()
        self.approve(snapshot)
        self.harness.export(snapshot['batch_id'], snapshot['digest'], self.finance, 'export-old', self.root / 'exports')
        revised = self.harness.correct(self.run_id, 'C-TEST-A', {'rooming_guests': 31}, self.claim()['revision_token'],
                                       self.finance, 'change-exported', 'EVIDENCE_CORRECTION')
        self.harness.validate_revision(self.run_id, 'C-TEST-A', revised['revision_token'], self.finance, 'validate-new')
        with self.assertRaisesRegex(WorkflowError, 'RECONCILIATION_REQUIRED'):
            self.snapshot(key='cannot-resend-correction')
        self.harness.record_downstream(snapshot['batch_id'], 'CORRECTION_RECONCILED', 'accounting-adjustment-ref',
                                       snapshot['digest'], self.finance, 'reconcile-old')
        self.assertEqual(self.snapshot(key='reconciled-new')['state'], 'AwaitingApproval')

    def test_claim_scope_is_enforced_for_reads_decisions_and_audit(self):
        limited = Principal('limited', 'Scoped auditor', {'read'},
                            run_ids={self.run_id}, claim_ids={'C-TEST-A'})
        visible = self.harness.queue(limited, self.run_id)
        self.assertEqual([c['claim_id'] for c in visible['claims']], ['C-TEST-A'])
        self.assertNotIn('hr_statuses', visible['context'])
        with self.assertRaisesRegex(WorkflowError, 'SCOPE_DENIED'):
            self.harness.claim_detail(self.run_id, 'C-TEST-B', limited)
        with self.assertRaisesRegex(WorkflowError, 'PERMISSION_DENIED'):
            self.snapshot_for_processor()

    def snapshot_for_processor(self):
        return self.harness.create_batch(self.run_id, ['C-TEST-A'],
                                         {'C-TEST-A': self.claim()['revision_token']}, self.processor, 'processor-batch')

    def test_tampered_calculation_is_rejected_before_authoritative_storage(self):
        batch = deepcopy(self.batch)
        batch['run_id'] = 'forged-run'
        batch['claims'][0]['calculated_amount'] = '999.00'
        with self.assertRaises(WorkflowError):
            self.harness.import_batch(batch, self.finance, 'forged-intake')
        self.assertEqual(self.harness.queue(self.finance)['run_id'], self.run_id)

    def test_validation_binds_the_exact_current_revision_input_fingerprint(self):
        current = self.claim()
        self.assertEqual(current['calculation']['input_fingerprint'], current['input']['input_fingerprint'])

    def test_hr_reference_change_updates_new_revision_supported_status(self):
        statuses = self.harness.authority.context()['hr_statuses']
        statuses['TL-TEST-A'] = 'freelancer'
        self.harness.update_context(self.run_id, {'hr_version': 'hr-v2', 'hr_statuses': statuses},
                                     self.finance, 'new-hr-reference')
        current = self.claim()
        self.assertEqual(current['input']['hr_status'], 'freelancer')
        status_sources = [c for c in current['input']['citations'] if c['field'] == 'hr_status']
        self.assertTrue(any('hr-v2' in c['quote'] and 'freelancer' in c['quote'] for c in status_sources))
        self.assertTrue(any('staff' in c['quote'] for c in current['revisions'][0]['input']['citations'] if c['field'] == 'hr_status'))
        validated = self.harness.validate_revision(self.run_id, 'C-TEST-A', current['revision_token'],
                                                   self.finance, 'validate-new-hr')
        self.assertEqual(validated['calculation']['calculated_amount'], '300.00')

    def test_incomplete_policy_is_policy_blocked_without_a_successful_amount(self):
        policy = deepcopy(self.batch['policy'])
        policy['daily_rates']['AS'].pop('staff')
        self.harness.update_context(self.run_id, {'policy': policy}, self.finance, 'incomplete-policy')
        current = self.claim()
        validated = self.harness.validate_revision(self.run_id, 'C-TEST-A', current['revision_token'],
                                                   self.finance, 'validate-incomplete-policy')
        self.assertEqual(validated['state'], 'PolicyBlocked')
        self.assertIsNone(validated['calculation']['calculated_amount'])

    def test_revalidation_keeps_authoritative_replacement_arrival_order(self):
        pack = trusted_pack_fixture()
        a, b = pack['claims']
        b['tour_code'] = a['tour_code']
        a['replaces_claim_id'] = b['claim_id']
        pack['claims'] = [b, a]
        batch = build_batch(pack)
        service = FinanceHarness(self.root / 'reverse.sqlite', PackAuthority(pack))
        service.import_batch(batch, self.finance, 'reverse-import')
        before = service.claim_detail(batch['run_id'], a['claim_id'], self.finance)
        changed = service.correct(batch['run_id'], a['claim_id'], {'rooming_guests': 19},
                                   before['revision_token'], self.finance, 'reverse-correction', 'EVIDENCE_CORRECTION')
        checked = service.validate_revision(batch['run_id'], a['claim_id'], changed['revision_token'],
                                             self.finance, 'reverse-validate')
        self.assertEqual(checked['state'], 'ReviewReady')
        self.assertEqual(checked['calculation']['calculated_amount'], '350.00')

    def test_uncertain_stale_export_can_be_manually_reconciled_without_reusing_approval(self):
        snapshot = self.snapshot()
        self.approve(snapshot)
        with patch.object(self.harness, '_finalize_export', side_effect=OSError('interruption')):
            with self.assertRaisesRegex(WorkflowError, 'EXPORT_OUTCOME_UNKNOWN'):
                self.harness.export(snapshot['batch_id'], snapshot['digest'], self.finance,
                                    'stale-unknown-export', self.root / 'exports')
        changed = self.harness.correct(self.run_id, 'C-TEST-A', {'rooming_guests': 31},
                                       self.claim()['revision_token'], self.finance, 'change-unknown', 'EVIDENCE_CORRECTION')
        self.harness.validate_revision(self.run_id, 'C-TEST-A', changed['revision_token'], self.finance, 'validate-unknown-change')
        self.harness.record_downstream(snapshot['batch_id'], 'CORRECTION_RECONCILED', 'manual-unknown-resolution',
                                       snapshot['digest'], self.finance, 'close-stale-export')
        outcome = self.harness.recover_export('stale-unknown-export', self.finance, self.root / 'exports')
        self.assertEqual(outcome['status'], 'Failed')
        self.assertEqual(self.snapshot(key='new-after-resolution')['state'], 'AwaitingApproval')
        with self.assertRaisesRegex(WorkflowError, 'STALE'):
            self.harness.export(snapshot['batch_id'], snapshot['digest'], self.finance,
                                'never-reuse-old', self.root / 'exports')
        self.assertEqual(len(list((self.root / 'exports').glob('*.xlsx'))), 1)

    def test_delayed_recovery_finalization_preserves_import_state_and_single_audit(self):
        snapshot = self.snapshot()
        self.approve(snapshot)
        self.harness.export(snapshot['batch_id'], snapshot['digest'], self.finance, 'finished-export', self.root / 'exports')
        self.harness.record_downstream(snapshot['batch_id'], 'IMPORT_CONFIRMED', 'confirmed-import',
                                       snapshot['digest'], self.finance, 'confirm-before-delayed-recovery')
        self.harness._finalize_export('finished-export', self.finance)
        self.assertEqual(self.harness.get_batch(snapshot['batch_id'], self.finance)['state'], 'ImportConfirmed')
        self.assertEqual(sum(e['action'] == 'EXPORT' for e in self.harness.audit(self.finance, self.run_id)), 1)

    def test_approval_reason_must_be_absent_or_a_safe_code(self):
        snapshot = self.snapshot()
        with self.assertRaisesRegex(WorkflowError, 'REASON_REQUIRED'):
            self.harness.decide(snapshot['batch_id'], snapshot['digest'], 'approve', True,
                                {'raw': 'PRIVATE DOCUMENT TEXT'}, self.finance, 'raw-approval-reason')
        self.assertNotIn('PRIVATE DOCUMENT TEXT', str(self.harness.audit(self.finance, self.run_id)))

    def test_another_extraction_run_cannot_admit_the_same_financial_claims_twice(self):
        other = deepcopy(self.batch)
        other['run_id'] = 'another-extraction-run'
        with self.assertRaisesRegex(WorkflowError, 'CLAIM_ALREADY_ADMITTED'):
            self.harness.import_batch(other, self.finance, 'duplicate-financial-intake')

    def test_recovery_records_unknown_when_crash_precedes_file_creation(self):
        snapshot = self.snapshot()
        self.approve(snapshot)
        with patch.object(Path, 'mkdir', side_effect=SystemExit('process interruption')):
            with self.assertRaises(SystemExit):
                self.harness.export(snapshot['batch_id'], snapshot['digest'], self.finance,
                                    'before-file-export', self.root / 'exports')
        self.assertEqual(self.harness.operation('before-file-export', self.finance)['status'], 'InProgress')
        recovery = self.harness.recover_export('before-file-export', self.finance, self.root / 'exports')
        self.assertEqual(recovery['status'], 'OutcomeUnknown')
        self.assertEqual(self.harness.operation('before-file-export', self.finance)['status'], 'OutcomeUnknown')
        self.assertFalse((self.root / 'exports').exists())

    def test_reference_update_rejects_unrecognized_policy_fields(self):
        policy = deepcopy(self.batch['policy'])
        policy['unrestricted_notes'] = 'PRIVATE DOCUMENT CONTENT'
        with self.assertRaisesRegex(WorkflowError, 'INVALID_CONTEXT_UPDATE'):
            self.harness.update_context(self.run_id, {'policy': policy}, self.finance, 'raw-context-field')


if __name__ == '__main__':
    unittest.main()
