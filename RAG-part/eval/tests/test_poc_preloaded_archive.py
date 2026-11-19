"""Removing preloads never deletes history or excludes real incoming claims."""
from pathlib import Path
import tempfile
import unittest

from eval.tests.test_poc_intake import arrival_pack, receipt
from poc.wayfarer_poc.application import Application
from poc.wayfarer_poc.common import AppUser
from poc.wayfarer_workflow.runner import build_batch
from poc.wayfarer_workflow.store import WorkflowError


class PreloadedArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.app = Application(self.path / 'history.sqlite')
        self.finance = AppUser('fo', 'finance', 'Finance', 'finance')
        self.engineer = AppUser('ai', 'engineer', 'Engineer', 'engineer')

    def snapshot(self):
        with self.app._tx() as db:
            return {table: [tuple(row) for row in db.execute('SELECT * FROM ' + table)]
                    for table in ('h_runs', 'h_claims', 'h_revisions', 'h_validations',
                                  'h_operations', 'h_audit', 'h_batches', 'h_exports')}

    def test_ten_archived_preloads_leave_twenty_without_modifying_financial_history(self):
        self.app.seed_demo(30)
        queue = self.app.queue_view(self.finance)
        ten = [c['claim_id'] for c in queue['claims'][:10]]
        before = self.snapshot()
        self.app.archive_preloaded_claims(queue['run_id'], ten)
        self.app.archive_preloaded_claims(queue['run_id'], ten)
        reopened = Application(self.app.path)
        remaining = reopened.queue_view(self.finance)
        self.assertEqual(len(remaining['claims']), 20)
        self.assertFalse(set(ten) & {c['claim_id'] for c in remaining['claims']})
        self.assertEqual(self.snapshot(), before)
        quality = reopened.engineering_panel(self.engineer, 'quality')
        self.assertFalse(set(ten) & {c['claim_id'] for c in quality['records']})

    def test_archive_rejects_unknown_claim_atomically(self):
        self.app.seed_demo(3)
        queue = self.app.queue_view(self.finance)
        with self.assertRaises(WorkflowError):
            self.app.archive_preloaded_claims(queue['run_id'], [queue['claims'][0]['claim_id'], 'C-UNKNOWN'])
        self.assertEqual(len(self.app.queue_view(self.finance)['claims']), 3)

    def test_same_claim_id_is_allowed_when_received_through_live_intake(self):
        pack = arrival_pack()
        predictions = build_batch(pack)
        old = self.app.admit_pack(pack, predictions=predictions)
        cid = pack['claims'][0]['claim_id']
        self.app.archive_preloaded_claims(old['run_id'], [cid])
        self.assertEqual(self.app.queue_view(self.finance)['claims'], [])
        live = Application(self.path / 'live.sqlite')
        live.configure_intake_session('live-demo', [cid])
        self.assertEqual(live.queue_view(self.finance)['claims'], [])
        result = live.admit_arrival(pack, predictions=predictions, receipt=receipt(pack))
        self.assertEqual([c['claim_id'] for c in live.queue_view(self.finance)['claims']], [cid])
        with self.assertRaisesRegex(WorkflowError, 'LIVE_ARRIVALS_CANNOT_BE_ARCHIVED'):
            live.archive_preloaded_claims(result['run_id'], [cid])
        self.assertEqual(len(live.queue_view(self.finance)['claims']), 1)


if __name__ == '__main__':
    unittest.main()
