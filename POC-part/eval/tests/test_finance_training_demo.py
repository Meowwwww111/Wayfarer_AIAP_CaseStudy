"""The Finance demo uses frozen training sources, with no decisions."""
from pathlib import Path
import tempfile
import unittest
from poc.wayfarer_poc.application import Application
from poc.wayfarer_poc.common import AppUser
from poc.wayfarer_poc.maintenance_data import TRAIN_IDS
from poc.wayfarer_poc.finance_training_demo import seed_training_claims

class FinanceTrainingDemoTests(unittest.TestCase):
    def test_training_queue_has_sources_and_no_finance_decisions(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Application(Path(directory) / 'demo.sqlite', payment_workflow=True)
            seed_training_claims(app)
            user = AppUser('finance', 'finance', 'Finance', 'finance')
            claims = app.queue_view(user)['claims']
            self.assertEqual({c['claim_id'] for c in claims}, set(TRAIN_IDS))
            self.assertEqual(len(claims), 20)
            accounts = app.payments_view(user)
            self.assertEqual(accounts['runs'], [])
            self.assertTrue(all(not a['approval_current'] and not a['instructions'] for a in accounts['accounts']))
            by_id = {c['claim_id']: c for c in claims}
            self.assertEqual(by_id['C-0911']['calculation']['delta'], '60.00')
            self.assertEqual(by_id['C-0905']['payment_status'], 'Superseded')
            self.assertFalse(by_id['C-0907']['payment_approved'])
            with app._tx() as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM app_original_documents').fetchone()[0], 80)
            with self.assertRaisesRegex(ValueError, 'EMPTY_CLAIM_QUEUE_REQUIRED'):
                seed_training_claims(app)
