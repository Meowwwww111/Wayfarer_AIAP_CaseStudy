"""Exercise approval, revision and spreadsheet boundaries with fictional data."""
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from poc.wayfarer_workflow.store import WorkflowStore, WorkflowError


def example_batch():
    return {
        'schema_version': 'wayfarer-workflow-v1', 'run_id': 'demo-run',
        'classification': 'fictional_benchmark', 'extractor': 'deterministic-pdf-v1',
        'source_sha256': 'a' * 64, 'expected_labels_used': False,
        'policy': {'version': 'example-v1', 'daily_rates': {'AS': {'staff': '70.00', 'freelancer': '60.00'}},
                   'midnight_amount': '60.00', 'large_group_amount': '100.00'},
        'inputs': [{'claim_id': 'C-TEST', 'tour_code': 'AS-TEST', 'tour_leader_id': 'TL-TEST',
                    'days': 5, 'region': 'AS', 'hr_status': 'staff', 'scheduled_departure': '09:00',
                    'rooming_guests': 19, 'claimed_amount': '350.00', 'ops_status': None,
                    'ops_daily_rate': None, 'ops_total': None, 'replaces_claim_id': None,
                    'issues': [], 'citations': [{'field': 'rooming_guests', 'document': 'claims/C-TEST/rooming.pdf',
                                                'page': 1, 'quote': 'Total 19 guests'}], 'input_fingerprint': 'b' * 64}],
        'claims': [{'claim_id': 'C-TEST', 'tour_code': 'AS-TEST', 'status': 'ReviewReady',
                    'claimed_amount': '350.00', 'calculated_amount': '350.00', 'delta': '0.00',
                    'line_items': [{'rule': 'DAILY', 'description': '5 days', 'amount': '350.00'}],
                    'reasons': [], 'citations': [], 'input_fingerprint': 'b' * 64}],
        'usage': {'external_calls': 0},
    }


class WorkflowStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.store = WorkflowStore(self.root / 'workflow.sqlite')
        self.run = self.store.ingest(example_batch())

    def tearDown(self):
        self.temporary.cleanup()

    def test_export_requires_an_explicit_demo_officer_approval(self):
        with self.assertRaisesRegex(WorkflowError, 'APPROVAL_REQUIRED'):
            self.store.export('demo-run', self.run['fingerprint'], self.root / 'exports')
        with self.assertRaisesRegex(WorkflowError, 'ACTOR_REQUIRED'):
            self.store.approve('demo-run', self.run['fingerprint'], '')
        self.store.approve('demo-run', self.run['fingerprint'], 'Demo Finance officer')
        exported = self.store.export('demo-run', self.run['fingerprint'], self.root / 'exports')
        with zipfile.ZipFile(exported) as workbook:
            sheet = workbook.read('xl/worksheets/sheet1.xml').decode()
        self.assertIn('350.00', sheet)
        self.assertIn('Fictional demonstration', sheet)
        self.assertNotIn('<f>', sheet)

    def test_material_correction_invalidates_approval_and_old_screen(self):
        approval = self.store.approve('demo-run', self.run['fingerprint'], 'Demo Finance officer')
        revised = self.store.correct('demo-run', 'C-TEST', {'rooming_guests': 31},
                                     self.run['fingerprint'], 'Demo reviewer', 'Verified hotel count')
        self.assertEqual(revised['batch']['claims'][0]['calculated_amount'], '450.00')
        self.assertIsNone(revised['approval'])
        with self.assertRaisesRegex(WorkflowError, 'STALE_VERSION'):
            self.store.export('demo-run', self.run['fingerprint'], self.root / 'exports')
        with self.assertRaisesRegex(WorkflowError, 'APPROVAL_REQUIRED'):
            self.store.export('demo-run', revised['fingerprint'], self.root / 'exports')
        self.assertEqual(self.store.history('demo-run')[1]['action'], 'APPROVE')
        self.assertTrue(approval['snapshot_id'])

    def test_repeated_import_and_export_have_one_recorded_outcome(self):
        self.assertEqual(self.store.ingest(example_batch())['fingerprint'], self.run['fingerprint'])
        self.assertEqual(len(self.store.history('demo-run')), 1)
        self.store.approve('demo-run', self.run['fingerprint'], 'Demo Finance officer')
        first = self.store.export('demo-run', self.run['fingerprint'], self.root / 'exports')
        second = self.store.export('demo-run', self.run['fingerprint'], self.root / 'exports')
        self.assertEqual(first, second)
        self.assertEqual(sum(e['action'] == 'EXPORT' for e in self.store.history('demo-run')), 1)
        first.write_bytes(b'changed artifact')
        with self.assertRaisesRegex(WorkflowError, 'EXPORT_INTEGRITY'):
            self.store.export('demo-run', self.run['fingerprint'], self.root / 'exports')

    def test_blocked_claim_and_untrusted_authority_fields_cannot_be_approved(self):
        blocked = example_batch()
        blocked['run_id'] = 'blocked-run'
        blocked['claims'][0].update(status='NeedsInformation', calculated_amount=None)
        current = self.store.ingest(blocked)
        with self.assertRaisesRegex(WorkflowError, 'CLAIMS_BLOCKED'):
            self.store.approve('blocked-run', current['fingerprint'], 'Demo officer')
        with self.assertRaisesRegex(WorkflowError, 'INVALID_CORRECTION'):
            self.store.correct('demo-run', 'C-TEST', {'calculated_amount': '999.00'},
                               self.run['fingerprint'], 'Demo officer', 'Override')

    def test_conflicting_import_and_nonfictional_inputs_are_rejected(self):
        conflict = example_batch()
        conflict['claims'][0]['calculated_amount'] = '999.00'
        with self.assertRaisesRegex(WorkflowError, 'RUN_CONFLICT'):
            self.store.ingest(conflict)
        conflict.update(run_id='real-run', classification='client')
        with self.assertRaisesRegex(WorkflowError, 'FICTIONAL_ONLY'):
            self.store.ingest(conflict)

    def test_evidenced_correction_resolves_its_missing_field_blocker(self):
        batch = example_batch()
        batch['run_id'] = 'missing-run'
        batch['inputs'][0].update(rooming_guests=None, issues=['MISSING_ROOMING_TOTAL'])
        batch['claims'][0].update(status='NeedsInformation', calculated_amount=None)
        current = self.store.ingest(batch)
        revised = self.store.correct('missing-run', 'C-TEST', {'rooming_guests': 31},
                                     current['fingerprint'], 'Demo reviewer', 'Verified hotel count')
        self.assertEqual(revised['batch']['claims'][0]['status'], 'ReviewReady')
        self.assertEqual(revised['batch']['claims'][0]['calculated_amount'], '450.00')

    def test_evidenced_corrections_resolve_field_specific_ai_absences(self):
        for field, code, value in [('rooming_guests', 'AI_MISSING_ROOMING_GUESTS', 31),
                                    ('scheduled_departure', 'AI_MISSING_SCHEDULED_DEPARTURE', '09:00'),
                                    ('claimed_amount', 'AI_MISSING_CLAIMED_AMOUNT', '350.00')]:
            with self.subTest(field=field):
                batch = example_batch()
                batch['run_id'] = 'missing-ai-' + field
                batch['inputs'][0].update({field: None, 'issues': [code]})
                batch['claims'][0].update(status='NeedsInformation', calculated_amount=None)
                current = self.store.ingest(batch)
                revised = self.store.correct(batch['run_id'], 'C-TEST', {field: value},
                                             current['fingerprint'], 'Demo reviewer', 'Verified source')
                self.assertEqual(revised['batch']['claims'][0]['status'], 'ReviewReady')
                self.assertNotIn(code, revised['batch']['inputs'][0]['issues'])


if __name__ == '__main__':
    unittest.main()
