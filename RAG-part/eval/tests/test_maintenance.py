"""Maintenance journeys operate on isolated demo state through public ports."""
from copy import deepcopy
from pathlib import Path
import tempfile
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from poc.wayfarer_poc.application import Application
from poc.wayfarer_poc.common import AppUser
from poc.wayfarer_workflow.store import WorkflowError


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'application.sqlite'
        self.app = Application(self.path)
        self.engineer = AppUser('maintenance-engineer', 'engineer', 'Engineer', 'engineer')
        self.finance = AppUser('maintenance-finance', 'finance', 'Finance', 'finance')

    def test_overview_uses_only_twenty_training_cases_and_real_recorded_baseline(self):
        view = self.app.maintenance_overview(self.engineer)
        self.assertEqual(view['dataset']['case_count'], 20)
        self.assertEqual(view['baseline']['metrics']['correct_amounts'], 17)
        self.assertEqual(view['baseline']['metrics']['amount_accuracy'], .85)
        self.assertIsNone(view['baseline']['usage'])
        self.assertEqual(view['flags'], [])
        self.assertFalse(view['live_available'])
        for user in (None, self.finance):
            with self.assertRaises(WorkflowError):
                self.app.maintenance_overview(user)

    def command(self, name, key, **body):
        return getattr(self.app, 'maintenance_' + name)(self.engineer, {**body, 'operation_key': key})

    def candidate(self, **patch):
        return self.command('candidate', 'publish', label='Improved extraction',
                            change_note='Handle compact midnight and explicit Ops amendments.', **patch)

    def replay(self, candidate=None):
        candidate = candidate or self.candidate()
        return self.command('evaluate', 'evaluate', candidate_id=candidate['candidate_id'], mode='replay')

    def wait_job(self, job_id):
        deadline = monotonic() + 5
        while monotonic() < deadline:
            job = next(j for j in self.app.maintenance_overview(self.engineer)['evaluations'] if j['job_id'] == job_id)
            if job['state'] != 'Running':
                return job
            sleep(.01)
        self.fail('Evaluation did not settle')

    def test_seed_investigate_publish_replay_compare_activate_rollback_and_restart(self):
        seeded = self.command('seed', 'seed')
        self.assertEqual({f['claim_id'] for f in seeded['flags']}, {'C-0911', 'C-0916', 'C-0927'})
        self.assertEqual(self.command('seed', 'seed'), seeded)
        self.assertEqual(len(self.command('seed', 'seed-again')['flags']), 3)
        flag = seeded['flags'][0]
        self.command('flag', 'investigate', flag_id=flag['flag_id'], state='Investigating', note='Inspect source.')
        updated = self.command('flag', 'investigate-note', flag_id=flag['flag_id'], state='Investigating', note='Updated source investigation.')
        self.assertEqual(updated['resolution_note'], 'Updated source investigation.')
        self.command('flag', 'fix', flag_id=flag['flag_id'], state='Fixing', note='Prepare extraction correction.')
        with self.assertRaisesRegex(WorkflowError, 'MAINTENANCE_EVALUATION_REQUIRED'):
            self.command('flag', 'too-early', flag_id=flag['flag_id'], state='Verified')
        candidate = self.candidate()
        self.assertEqual(self.candidate(), candidate)
        job = self.replay(candidate)
        self.assertEqual(job['state'], 'Completed')
        self.assertTrue(job['passed'])
        self.assertEqual(job['result']['metrics']['correct_amounts'], 20)
        self.assertEqual(job['result']['metrics']['field_recall'], 1)
        self.assertEqual(job['result']['metrics']['field_precision'], 1)
        self.assertIn('Recorded', job['result']['measurement_label'])
        self.assertIsNone(job['result']['usage'].get('billing_usd'))
        case = self.app.maintenance_case(self.engineer, 'C-0911', job['job_id'])
        self.assertIsNone(case['baseline_amount'])
        self.assertEqual(case['candidate_amount'], '780.00')
        departure = next(f for f in case['fields'] if f['field'] == 'scheduled_departure')
        self.assertEqual(departure['candidate'], '00:00')
        self.assertEqual(departure['expected'], '00:00')
        self.assertIsNotNone(departure['citation'])
        release = self.command('activate', 'activate', job_id=job['job_id'], expected_generation=0)
        self.assertEqual(release['active_version'], candidate['candidate_id'])
        self.assertEqual(self.app.maintenance_case(self.engineer, 'C-0911')['candidate_amount'], '780.00')
        self.command('flag', 'verified', flag_id=flag['flag_id'], state='Verified')
        restarted = Application(self.path)
        self.assertEqual(restarted.maintenance_overview(self.engineer)['release'], release)
        with self.assertRaisesRegex(WorkflowError, 'MAINTENANCE_RELEASE_CONFLICT'):
            self.command('rollback', 'stale-release', expected_generation=0)
        restored = self.command('rollback', 'rollback', expected_generation=1)
        self.assertEqual(restored['active_version'], 'historical-azure-v1')
        reset = self.command('reset', 'reset')
        self.assertEqual(reset['generation'], 3)
        overview = self.app.maintenance_overview(self.engineer)
        self.assertEqual(overview['flags'], [])
        self.assertEqual(len(overview['evaluations']), 1)

    def test_training_document_scope_and_roles_are_enforced(self):
        case = self.app.maintenance_case(self.engineer, 'C-0911')
        document = case['documents'][0]['document_id']
        self.assertTrue(self.app.maintenance_document(self.engineer, 'C-0911', document).startswith(b'%PDF'))
        for invalid in ('C-0902', '../C-0911', None):
            with self.assertRaises(WorkflowError):
                self.app.maintenance_case(self.engineer, invalid)
            with self.assertRaises(WorkflowError):
                self.app.maintenance_document(self.engineer, invalid, document)
        for invalid in ('../../.env', '/etc/passwd', 'claims/C-0916/claim.pdf'):
            with self.assertRaises(WorkflowError):
                self.app.maintenance_document(self.engineer, 'C-0911', invalid)
        for user in (None, self.finance):
            for method, args in ((self.app.maintenance_case, ('C-0911',)),
                                 (self.app.maintenance_document, ('C-0911', document)),
                                 (self.app.maintenance_seed, ({'operation_key': 'denied'},)),
                                 (self.app.maintenance_candidate, {'label': 'x', 'change_note': 'x', 'operation_key': 'denied'})):
                with self.assertRaises(WorkflowError):
                    method(user, *(args if isinstance(args, tuple) else (args,)))

    def test_edited_instructions_cannot_replay_and_disabled_live_cannot_send(self):
        candidate = self.candidate(prompt_addendum='Read compact departure times carefully.')
        with self.assertRaisesRegex(WorkflowError, 'MAINTENANCE_REPLAY_MISMATCH'):
            self.replay(candidate)
        with self.assertRaisesRegex(WorkflowError, 'MAINTENANCE_LIVE_DISABLED'):
            self.command('evaluate', 'live-disabled', candidate_id=candidate['candidate_id'], mode='live')
        self.assertEqual(self.app.maintenance_overview(self.engineer)['evaluations'], [])
        with self.assertRaisesRegex(WorkflowError, 'OPERATION_CONFLICT'):
            self.command('candidate', 'publish', label='Altered payload', change_note='Different.')

    def test_published_candidate_rejects_effective_prompt_drift(self):
        candidate = self.candidate()
        with patch('poc.wayfarer_workflow.azure.effective_prompt_digest', return_value='f' * 64):
            with self.assertRaisesRegex(WorkflowError, 'CONFIGURATION_CONFLICT'):
                self.replay(candidate)
        self.assertEqual(self.app.maintenance_overview(self.engineer)['evaluations'], [])

    def test_configured_cost_is_a_frozen_token_estimate_and_never_billing(self):
        # Deliberately fictional test rates, not current provider price claims.
        self.app.configure_maintenance_pricing('2', '4', 'Fictional test rate card')
        job = self.replay()
        usage = job['result']['usage']
        self.assertAlmostEqual(usage['estimated_cost_usd'], .050272)
        self.assertIsNone(usage['billing_usd'])
        self.assertEqual(usage['pricing']['reference'], 'Fictional test rate card')
        self.app.configure_maintenance_pricing('9', '9', 'Different fictional rates')
        retained = self.app.maintenance_overview(self.engineer)['evaluations'][0]
        self.assertEqual(retained['result']['usage'], usage)
        with self.assertRaises(WorkflowError):
            self.app.configure_maintenance_pricing('NaN', '1', 'Invalid')

    def test_new_candidate_after_pipeline_drift_cannot_claim_historical_replay(self):
        with patch('poc.wayfarer_workflow.azure.effective_prompt_digest', return_value='e' * 64):
            candidate = self.candidate()
            self.assertFalse(candidate['replay_compatible'])
            with self.assertRaisesRegex(WorkflowError, 'MAINTENANCE_REPLAY_MISMATCH'):
                self.replay(candidate)

    def test_live_job_receives_only_sources_persists_actual_failure_and_does_not_resend(self):
        from poc.wayfarer_poc.maintenance_data import load_demo_bundle
        bundle = load_demo_bundle()
        calls = []
        def runner(pack, candidate, on_attempt):
            self.assertNotIn('labels', pack)
            self.assertEqual([c['claim_id'] for c in pack['claims']], bundle['train_ids'])
            calls.append(candidate['candidate_id'])
            on_attempt('C-0911', 'Sending')
            batch = deepcopy(bundle['replay'])
            bad = next(c for c in batch['claims'] if c['claim_id'] == 'C-0911')
            bad.update(calculated_amount=None, status='NeedsInformation')
            on_attempt('C-0911', 'Recorded', observation={'claim_id': 'C-0911'}, usage={'external_calls': 1})
            return batch
        self.app.maintenance_live_runner = runner
        candidate = self.candidate()
        started = self.command('evaluate', 'live', candidate_id=candidate['candidate_id'], mode='live')
        job = self.wait_job(started['job_id'])
        self.assertEqual(job['state'], 'Completed')
        self.assertEqual(job['result']['metrics']['correct_amounts'], 19)
        self.assertFalse(job['passed'])
        self.assertEqual(job['attempts'][0]['phase'], 'Recorded')
        self.command('evaluate', 'live', candidate_id=candidate['candidate_id'], mode='live')
        self.assertEqual(len(calls), 1)
        with self.assertRaisesRegex(WorkflowError, 'MAINTENANCE_EVALUATION_REQUIRED'):
            self.command('activate', 'bad-activation', job_id=job['job_id'], expected_generation=0)

    def test_interrupted_send_is_unknown_and_never_replayed_automatically(self):
        sent = []
        def runner(pack, candidate, on_attempt):
            sent.append('send')
            on_attempt('C-0911', 'Sending')
            raise RuntimeError('private provider response must never escape')
        self.app.maintenance_live_runner = runner
        candidate = self.candidate()
        started = self.command('evaluate', 'unknown', candidate_id=candidate['candidate_id'], mode='live')
        job = self.wait_job(started['job_id'])
        self.assertEqual(job['state'], 'OutcomeUnknown')
        self.assertNotIn('private provider', str(job))
        self.command('evaluate', 'unknown', candidate_id=candidate['candidate_id'], mode='live')
        self.assertEqual(sent, ['send'])

    def test_replaying_live_receipt_after_restart_never_reschedules_finished_evaluation(self):
        from poc.wayfarer_poc.maintenance_data import load_demo_bundle
        calls = []
        def runner(pack, candidate, on_attempt):
            calls.append(candidate['candidate_id'])
            return deepcopy(load_demo_bundle()['replay'])
        self.app.maintenance_live_runner = runner
        candidate = self.candidate()
        started = self.command('evaluate', 'live-restart', candidate_id=candidate['candidate_id'], mode='live')
        completed = self.wait_job(started['job_id'])
        self.assertTrue(completed['passed'])
        self.app = Application(self.path)
        self.app.maintenance_live_runner = runner
        self.command('evaluate', 'live-restart', candidate_id=candidate['candidate_id'], mode='live')
        sleep(.05)
        self.assertEqual(calls, [candidate['candidate_id']])
        self.assertEqual(self.wait_job(started['job_id']), completed)

    def test_maintenance_never_changes_existing_finance_claims(self):
        from eval.fixtures.harness_example import trusted_pack_fixture
        run = self.app.admit_pack(trusted_pack_fixture())['run_id']
        before = self.app.queue_view(self.finance, run)
        self.command('seed', 'seed')
        job = self.replay()
        self.command('activate', 'activate', job_id=job['job_id'], expected_generation=0)
        self.command('reset', 'reset')
        self.assertEqual(self.app.queue_view(self.finance, run), before)
        self.assertEqual(self.app.list_flags(self.engineer, {}), [])
