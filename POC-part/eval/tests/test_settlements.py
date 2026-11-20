"""Confirmed money, pending instructions and revised entitlement must not be conflated."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from eval.fixtures.harness_example import trusted_pack_fixture
from eval.tests.test_poc_intake import receipt
from poc.wayfarer_poc.application import Application
from poc.wayfarer_poc.common import AppUser
from poc.wayfarer_workflow.runner import build_batch
from poc.wayfarer_workflow.store import fingerprint, WorkflowError


class SettlementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.app = Application(Path(self.tmp.name) / 'state.sqlite', payment_workflow=True)
        self.app.configure_intake_session('payments')
        self.user = AppUser('finance', 'finance', 'Finance', 'finance')
        self.seq = 0
        self.prior = None

    def key(self):
        self.seq += 1
        return 'operation-' + str(self.seq)

    def arrive(self, amount, *, replace=True, tour_code=None):
        pack = trusted_pack_fixture()
        claim = deepcopy(pack['claims'][0])
        cid = 'C-PAY-' + str(self.seq + 1)
        self.key()
        for entry in claim['sections'] + claim['citations']:
            entry['document'] = entry['document'].replace(claim['claim_id'], cid)
        claim['claim_id'] = cid
        if tour_code:
            claim['tour_code'] = tour_code
        claim['ops_total'] = claim['claimed_amount'] = amount
        section = next(s for s in claim['sections'] if s['kind'] == 'claim')
        section['text'] = f'Total claimed S${amount}. Ops amended total S${amount}.'
        claim['citations'] = [c for c in claim['citations'] if c['field'] != 'claimed_amount']
        for field in ('ops_total', 'claimed_amount'):
            claim['citations'].append({'field': field, 'document': section['document'], 'page': 1, 'quote': section['text']})
        claim['replaces_claim_id'] = self.prior if replace else None
        claim['input_fingerprint'] = fingerprint(claim)
        pack['claims'] = [claim]
        pack['metadata']['source_sha256'] = fingerprint(claim)
        result = self.app.admit_arrival(pack, predictions=build_batch(pack), receipt=receipt(pack))
        self.prior = cid
        return result

    def account(self):
        return self.app.payments_view(self.user)['accounts'][0]

    def approve(self, account=None, key=None):
        a = account or self.account()
        return self.app.approve_settlement(self.user, {'family_id': a['family_id'], 'expected_token': a['token'],
            'consent': True, 'operation_key': key or self.key()})

    def confirm(self, iid, event, amount=None, **extra):
        i = next(i for i in self.account()['instructions'] if i['instruction_id'] == iid)
        return self.app.record_accounting(self.user, {'instruction_id': iid, 'expected_state': i['state'],
            'event': event, 'amount': amount, 'reference': self.key(), 'date': '2026-11-19', 'confirmed': True,
            'operation_key': self.key(), **extra})

    def export(self, iid, kind='payment'):
        run = self.app.create_payment_run(self.user, {'date': '2026-11-25', 'cutoff': '2026-11-24T17:00:00+08:00',
            'slot': 2, 'instruction_ids': [iid], 'operation_key': self.key()})
        blob = self.app.export_payment_run(self.user, {**run, 'kind': kind, 'operation_key': self.key()})
        self.assertTrue(blob.startswith(b'PK'))
        return run

    def test_claim_review_approval_is_bound_to_displayed_settlement(self):
        record = self.arrive('1000.00')
        claim = self.app.claim_view(self.user, record['run_id'], record['claim_id'])
        settlement = claim['payment_review']
        self.assertEqual(settlement['new_payment'], '1000.00')
        self.assertEqual(settlement['blockers'], [])
        request = {'family_id': claim['payment_family_id'], 'expected_token': settlement['token'],
                   'consent': True, 'operation_key': self.key()}
        self.arrive('900.00')
        with self.assertRaisesRegex(WorkflowError, 'STALE_SETTLEMENT'):
            self.app.approve_settlement(self.user, request)
        self.assertEqual(self.account()['instructions'], [])

    def test_direct_accounting_export_needs_no_payment_schedule(self):
        from io import BytesIO
        from zipfile import ZipFile
        self.arrive('1000.00')
        iid = self.approve()['instruction_ids'][0]
        request = {'purpose': 'accounting_handoff', 'instruction_ids': [iid], 'operation_key': self.key()}
        exported = self.app.create_payment_run(self.user, request)
        self.assertEqual(exported, self.app.create_payment_run(self.user, request))
        record = self.app.payments_view(self.user)['runs'][0]
        self.assertEqual(record['snapshot']['purpose'], 'accounting_handoff')
        self.assertNotIn('date', record['snapshot'])
        self.assertNotIn('slot', record['snapshot'])
        content = self.app.export_payment_run(self.user, {**exported, 'kind': 'payment', 'operation_key': self.key()})
        with ZipFile(BytesIO(content)) as book:
            xml = book.read('xl/worksheets/sheet1.xml').decode()
            self.assertIn('Export reference', xml)
            self.assertIn('1000.00', xml)
        self.assertEqual(self.account()['paid'], '0.00')
        self.assertEqual(self.account()['instructions'][0]['state'], 'Exported')
        with self.assertRaisesRegex(WorkflowError, 'INSTRUCTION_NOT_READY'):
            self.app.create_payment_run(self.user, {**request, 'operation_key': self.key()})

    def test_unpaid_correction_replaces_pending_amount(self):
        self.arrive('1000.00'); old = self.approve()['instruction_ids'][0]
        self.arrive('900.00')
        a = self.account()
        self.assertEqual(a['instructions'][0]['state'], 'Cancelled')
        self.assertEqual(a['new_payment'], '900.00')
        new = self.approve()['instruction_ids'][0]
        self.assertNotEqual(old, new)
        self.assertEqual(self.account()['pending_payment'], '900.00')

    def test_paid_overpayment_creates_only_recovery(self):
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]
        self.confirm(iid, 'PAYMENT', '1000.00')
        self.arrive('900.00')
        a = self.account(); self.assertEqual(a['new_payment'], '0.00'); self.assertEqual(a['new_recovery'], '100.00')
        recovery = self.approve()['instruction_ids'][0]
        self.export(recovery, 'recovery')
        self.assertEqual(self.account()['net_paid'], '1000.00')
        self.confirm(recovery, 'RECOVERY', '100.00')
        self.assertEqual(self.account()['net_paid'], '900.00')

    def test_paid_underpayment_and_equal_amounts(self):
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]
        self.confirm(iid, 'PAYMENT', '1000.00')
        self.arrive('1000.00'); self.assertEqual(self.approve()['instruction_ids'], [])
        self.arrive('1100.00'); self.assertEqual(self.account()['new_payment'], '100.00')
        self.approve(); self.assertEqual(self.account()['pending_payment'], '100.00')
        self.assertEqual(self.approve()['instruction_ids'], [])

    def test_exported_unpaid_requires_cancellation_ack(self):
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]; self.export(iid)
        self.arrive('900.00'); self.assertIn('ACCOUNTING_CONFIRMATION_REQUIRED', self.account()['blockers'])
        with self.assertRaisesRegex(WorkflowError, 'ACCOUNTING_CONFIRMATION_REQUIRED'): self.approve()
        self.confirm(iid, 'CANCELLED')
        self.assertEqual(self.account()['new_payment'], '900.00'); self.approve()

    def test_partial_and_late_payments_are_counted(self):
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]
        self.confirm(iid, 'PAYMENT', '600.00')
        self.arrive('900.00'); self.confirm(iid, 'CANCELLED')
        newer = self.approve()['instruction_ids'][0]
        self.assertEqual(self.account()['pending_payment'], '300.00')
        self.confirm(iid, 'PAYMENT', '400.00')  # Late settlement of cancelled old instruction.
        a = self.account(); self.assertEqual(a['new_recovery'], '100.00')
        self.assertEqual(next(i for i in a['instructions'] if i['instruction_id'] == newer)['state'], 'Cancelled')

    def test_unknown_outcome_blocks_adjustment(self):
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]
        self.confirm(iid, 'OUTCOME_UNKNOWN')
        self.arrive('1100.00')
        with self.assertRaisesRegex(WorkflowError, 'ACCOUNTING_CONFIRMATION_REQUIRED'): self.approve()

    def test_replay_and_stale_approval(self):
        self.arrive('1000.00'); a = self.account(); key = self.key()
        one = self.approve(a, key); self.assertEqual(self.approve(a, key), one)
        self.arrive('900.00')
        with self.assertRaisesRegex(WorkflowError, 'STALE_SETTLEMENT'): self.approve(a)

    def test_reversal_requires_original_and_does_not_erase_history(self):
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]
        event = self.confirm(iid, 'PAYMENT', '1000.00')
        self.confirm(iid, 'PAYMENT_REVERSAL', '100.00', reverses=event['event_id'])
        self.assertEqual(self.account()['net_paid'], '900.00')
        self.assertEqual(self.account()['new_payment'], '100.00')
        self.assertEqual(len(self.account()['events']), 2)
        with self.assertRaisesRegex(WorkflowError, 'INVALID_REVERSAL'):
            self.confirm(iid, 'PAYMENT_REVERSAL', '1000.00', reverses=event['event_id'])

    def test_evidence_reference_is_unique_across_operations(self):
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]
        self.confirm(iid, 'PAYMENT', '100.00', reference='BANK-123')
        with self.assertRaisesRegex(WorkflowError, 'EVIDENCE_REUSED'):
            self.confirm(iid, 'PAYMENT', '100.00', reference='bank-123')
        self.assertEqual(self.account()['paid'], '100.00')

    def test_recovered_cash_changes_later_topup(self):
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]
        self.confirm(iid, 'PAYMENT', '1000.00'); self.arrive('900.00')
        recovery = self.approve()['instruction_ids'][0]; self.confirm(recovery, 'RECOVERY', '100.00')
        self.arrive('1100.00'); self.assertEqual(self.account()['new_payment'], '200.00')

    def test_multiple_pending_corrections_replace_instead_of_accumulate(self):
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]
        self.confirm(iid, 'PAYMENT', '1000.00'); self.arrive('1100.00'); self.approve()
        self.arrive('1150.00'); self.approve()
        self.assertEqual(self.account()['pending_payment'], '150.00')

    def test_run_freezes_exact_money_cells_and_preserves_history(self):
        from io import BytesIO
        from zipfile import ZipFile
        from xml.etree import ElementTree as E
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]; run = self.export(iid)
        before = self.app.payment_run_file(self.user, run['run_id'], 'payment', run['digest'])
        with ZipFile(BytesIO(before)) as z:
            tree = E.fromstring(z.read('xl/worksheets/sheet1.xml')); ns = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
            self.assertIn('1000.00', [v.text for v in tree.findall('.//s:c[@t="n"]/s:v', ns)])
            self.assertEqual(tree.findall('.//s:f', ns), [])
        self.confirm(iid, 'PAYMENT', '1000.00')
        with self.assertRaisesRegex(WorkflowError, 'STALE_PAYMENT_RUN'):
            self.app.payment_run_file(self.user, run['run_id'], 'payment', run['digest'])
        self.assertEqual(before, self.app.payment_run_history(self.user, run['run_id'], 'payment', run['digest']))

    def test_legacy_exports_are_unknown_not_automatically_paid(self):
        record = self.arrive('1000.00')
        c = self.app.claim_view(self.user, record['run_id'], record['claim_id'])
        batch = self.app.prepare_review(self.user, {'run_id': record['run_id'], 'claim_id': record['claim_id'], 'expected_revision': c['revision_token'], 'operation_key': self.key()})['batch']
        self.app.review_decision(self.user, {'batch_id': batch['batch_id'], 'digest': batch['digest'], 'decision': 'approve', 'consent': True, 'operation_key': self.key()})
        a = self.account(); self.assertEqual(a['paid'], '0.00'); self.assertEqual(a['instructions'][0]['state'], 'LegacyUnconfirmed')
        self.arrive('900.00'); self.confirm(a['instructions'][0]['instruction_id'], 'CANCELLED')
        self.assertEqual(self.account()['new_payment'], '900.00')
        self.approve()

    def test_permission_and_consent_are_enforced(self):
        self.arrive('1000.00'); a = self.account()
        with self.assertRaisesRegex(WorkflowError, 'PERMISSION_DENIED'):
            self.app.payments_view(AppUser('eng', 'eng', 'Engineer', 'engineer'))
        with self.assertRaisesRegex(WorkflowError, 'CONSENT_REQUIRED'):
            self.app.approve_settlement(self.user, {'family_id': a['family_id'], 'expected_token': a['token'], 'operation_key': self.key()})

    def test_restart_retains_money_and_payment_workflow(self):
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]; self.confirm(iid, 'PAYMENT', '1000.00')
        self.app = Application(self.app.path)
        self.assertTrue(self.app.payment_workflow)
        self.assertEqual(self.account()['paid'], '1000.00')
        self.arrive('900.00'); self.assertEqual(self.account()['new_recovery'], '100.00')

    def test_trip_end_date_is_sourced_not_assumed_payment_date(self):
        self.arrive('1000.00')
        self.app.configure_payment_tour_dates({'AS-TEST-A': {'tour_leader_id': 'TL-TEST-A', 'start_date': '2026-08-01', 'end_date': '2026-08-09'}}, 'a' * 64)
        a = self.account()
        self.assertEqual(a['trip_end_date'], '2026-08-09')
        self.assertEqual(a['timing_source'], 'tour_assignments.csv:end_date')
        self.assertIsNone(a['latest_payment_date'])
        self.assertEqual(a['paid'], '0.00')

    def test_concurrent_approvals_issue_only_one_instruction(self):
        from concurrent.futures import ThreadPoolExecutor
        self.arrive('1000.00'); account = self.account()
        keys = [self.key(), self.key()]
        def approve(key):
            try: return self.approve(account, key)
            except WorkflowError as error: return str(error)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(approve, keys))
        self.assertEqual(sum(isinstance(r, dict) for r in results), 1)
        self.assertEqual(len(self.account()['instructions']), 1)

    def test_stale_workbook_cannot_be_downloaded_as_current(self):
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]; run = self.export(iid)
        self.arrive('900.00')
        with self.assertRaisesRegex(WorkflowError, 'STALE_PAYMENT_RUN'):
            self.app.payment_run_file(self.user, run['run_id'], 'payment', run['digest'])
        self.assertTrue(self.app.payment_run_history(self.user, run['run_id'], 'payment', run['digest']).startswith(b'PK'))

    def test_pending_recovery_must_be_cancelled_before_opposite_adjustment(self):
        self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]; self.confirm(iid, 'PAYMENT', '1000.00')
        self.arrive('900.00'); recovery = self.approve()['instruction_ids'][0]; self.export(recovery, 'recovery')
        self.arrive('1100.00')
        with self.assertRaisesRegex(WorkflowError, 'ACCOUNTING_CONFIRMATION_REQUIRED'): self.approve()
        self.confirm(recovery, 'CANCELLED'); self.assertEqual(self.account()['new_payment'], '100.00')

    def test_claim_status_separates_approved_from_paid(self):
        record = self.arrive('1000.00'); iid = self.approve()['instruction_ids'][0]
        claim = self.app.claim_view(self.user, record['run_id'], record['claim_id'])
        self.assertEqual(claim['payment_status'], 'Approved—awaiting payment')
        self.confirm(iid, 'PAYMENT', '1000.00')
        claim = self.app.claim_view(self.user, record['run_id'], record['claim_id'])
        self.assertEqual(claim['payment_status'], 'Settled')
