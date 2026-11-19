"""Persistent, provider-free engineering work stays outside financial authority."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from eval.fixtures.harness_example import trusted_pack_fixture
from poc.wayfarer_poc.common import AppUser
from poc.wayfarer_workflow.authority import PackAuthority
from poc.wayfarer_workflow.harness import FinanceHarness
from poc.wayfarer_workflow.identity import Principal
from poc.wayfarer_workflow.runner import build_batch
from poc.wayfarer_workflow.store import WorkflowError, canonical, fingerprint

try:
    from poc.wayfarer_poc.engineering import EngineeringMixin
except ModuleNotFoundError:
    EngineeringMixin = object


class EngineeringHost(EngineeringMixin):
    """Test composition supplies only the documented trusted application ports."""
    def __init__(self, path):
        self.path = Path(path)
        self.pack = trusted_pack_fixture()
        self.harness = FinanceHarness(self.path, PackAuthority(self.pack))
        self.run_id = build_batch(self.pack)['run_id']
        self.harness.import_batch(build_batch(self.pack), Principal('fixture-loader', 'Fixture loader', {'intake'}), 'fixture-import')
        with self._tx() as db:
            self.initialize_engineering(db)

    def _tx(self):
        return self.harness._transaction()

    def _claim(self, db, run_id, claim_id):
        return self.harness._claim(db, run_id, claim_id)

    def _source_pack(self, db, run_id):
        if run_id != self.run_id:
            raise WorkflowError('RUN_NOT_FOUND')
        value = deepcopy(self.pack)
        value['policy'] = json.loads(db.execute('SELECT context FROM h_runs WHERE run_id=?', (run_id,)).fetchone()[0])['policy']
        return value


def financial_rows(app):
    tables = ('h_runs', 'h_claims', 'h_revisions', 'h_validations', 'h_batches',
              'h_members', 'h_exports', 'h_downstream', 'h_audit')
    with app._tx() as db:
        return {table: [tuple(row) for row in db.execute('SELECT * FROM ' + table).fetchall()] for table in tables}


class PoCEngineeringTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'poc.sqlite'
        self.engineer = AppUser('engineer-a', 'engineer', 'Engineer A', 'engineer')
        self.finance = AppUser('finance-a', 'finance', 'Finance A', 'finance')

    def tearDown(self):
        self.temp.cleanup()

    def service(self):
        self.assertTrue(hasattr(EngineeringMixin, 'run_job'), 'Engineering execution has not been implemented')
        return EngineeringHost(self.path)

    def job(self, app, **patch):
        body = dict(kind='shadow', dataset_id='offline-development-v1',
                    baseline_version='offline-current-v1', candidate_version='offline-candidate-v1',
                    operation_key='shadow-one')
        body.update(patch)
        return app.run_job(self.engineer, body)

    def test_shadow_executes_real_fixed_cases_and_persists_without_financial_writes(self):
        app = self.service()
        before = financial_rows(app)
        job = self.job(app)
        self.assertEqual(job['state'], 'Completed')
        self.assertEqual(job['result']['candidate']['metrics']['total_cases'], 8)
        self.assertEqual(job['result']['candidate']['metrics']['correct_amounts'], 8)
        self.assertEqual(job['result']['baseline']['metrics']['correct_amounts'], 6)
        self.assertEqual(job['result']['baseline']['metrics']['false_positives'], 2)
        self.assertTrue(job['result']['passed'])
        self.assertGreaterEqual(job['result']['elapsed_ms'], 0)
        self.assertEqual(job['result']['usage']['external_calls'], 0)
        self.assertIsNone(job['result']['usage']['model_input_tokens'])
        self.assertIsNone(job['result']['usage']['billing_usd'])
        self.assertEqual(len(job['payload']['dataset_digest']), 64)
        self.assertEqual(len(job['payload']['source_digest']), 64)
        self.assertEqual(financial_rows(app), before)
        restarted = EngineeringHost(self.path)
        self.assertEqual(restarted.job_detail(self.engineer, job['job_id']), job)
        self.assertEqual(len(restarted.list_jobs(self.engineer)), 1)
        self.assertEqual(self.job(restarted), job)
        self.assertEqual(financial_rows(restarted), before)

    def test_every_engineering_entry_point_rejects_finance_or_anonymous(self):
        app = self.service()
        calls = [lambda u: app.engineering_overview(u),
                 lambda u: app.engineering_panel(u, 'cost', {}),
                 lambda u: app.list_jobs(u), lambda u: app.job_detail(u, 'missing'),
                 lambda u: app.run_job(u, {}), lambda u: app.register_dataset(u, {})]
        for call in calls:
            for user, code in ((self.finance, 'PERMISSION_DENIED'), (None, 'AUTHENTICATION_REQUIRED')):
                with self.subTest(user=user, call=call), self.assertRaisesRegex(WorkflowError, code):
                    call(user)

    def dataset(self, app, **patch):
        body = dict(label='Explicit fictional validation', purpose='validation',
                    classification='fictional_benchmark', operation_key='dataset-one',
                    cases=[dict(case_id='case-a', run_id=app.run_id, claim_id='C-TEST-A',
                                expected_amount='350.00', expected_issue=False)])
        body.update(patch)
        return app.register_dataset(self.engineer, body)

    def test_dataset_freezes_sources_labels_and_split_separation(self):
        app = self.service()
        dataset = self.dataset(app)
        self.assertEqual(self.dataset(app), dataset)
        with self.assertRaisesRegex(WorkflowError, 'DATASET_SPLIT_OVERLAP'):
            self.dataset(app, purpose='holdout', operation_key='holdout-one')
        # Trusted source and policy later change; the scored dataset stays frozen.
        app.pack['claims'][0]['claimed_amount'] = '999.00'
        with app._tx() as db:
            context = json.loads(db.execute('SELECT context FROM h_runs WHERE run_id=?', (app.run_id,)).fetchone()[0])
            context['policy']['daily_rates']['AS']['staff'] = '100.00'
            db.execute('UPDATE h_runs SET context=? WHERE run_id=?', (canonical(context), app.run_id))
        job = self.job(app, dataset_id=dataset['dataset_id'], operation_key='frozen-eval')
        self.assertEqual(job['result']['candidate']['cases'][0]['calculated_amount'], '350.00')
        self.assertTrue(job['result']['passed'])
        with self.assertRaisesRegex(WorkflowError, 'INVALID_DATASET'):
            self.dataset(app, operation_key='injected', cases=[dict(case_id='bad', run_id=app.run_id,
                         claim_id='C-TEST-A', expected_amount='350.00', expected_issue=False,
                         input={'claimed_amount': '0.00'})])

    def test_execution_failures_are_persisted_and_never_count_as_correct(self):
        app = self.service()
        with patch('poc.wayfarer_poc.local_runner.execute', side_effect=RuntimeError('private source detail')):
            job = self.job(app)
        self.assertEqual(job['state'], 'Failed')
        self.assertFalse(job['result']['passed'])
        self.assertEqual(job['result']['candidate']['metrics']['failed_cases'], 8)
        self.assertEqual(job['result']['candidate']['metrics']['correct_amounts'], 0)
        self.assertNotIn('private source detail', canonical(job))
        self.assertEqual(self.job(app), job)
        with self.assertRaisesRegex(WorkflowError, 'OPERATION_CONFLICT'):
            self.job(app, kind='comparison')
        other = AppUser('engineer-b', 'other', 'Other', 'engineer')
        with self.assertRaisesRegex(WorkflowError, 'OPERATION_CONFLICT'):
            app.run_job(other, dict(kind='shadow', dataset_id='offline-development-v1',
                baseline_version='offline-current-v1', candidate_version='offline-candidate-v1',
                operation_key='shadow-one'))

    def test_reprocess_execution_failure_records_failure_without_candidates(self):
        app = self.service()
        before = financial_rows(app)
        with patch('poc.wayfarer_poc.local_runner.execute', side_effect=RuntimeError('secret exception')):
            job = self.job(app, kind='reprocess', run_id=app.run_id, claim_ids=['C-TEST-A'])
        self.assertEqual(job['state'], 'Failed')
        self.assertEqual(job['result']['reprocess_candidates'], [])
        self.assertFalse(job['result']['passed'])
        self.assertNotIn('secret exception', canonical(job))
        self.assertEqual(financial_rows(app), before)

    def test_reprocess_stages_current_source_pins_and_context_change_blocks_adoption(self):
        from poc.wayfarer_poc.application import Application
        app = Application(self.path)
        run = app.admit_pack(trusted_pack_fixture())['run_id']
        before = financial_rows(app)
        job = self.job(app, kind='reprocess', run_id=run, claim_ids=['C-TEST-A'])
        self.assertEqual(financial_rows(app), before)
        candidate = job['result']['reprocess_candidates'][0]
        with app._tx() as db:
            row = db.execute('SELECT * FROM app_reprocess_candidates WHERE candidate_id=?', (candidate['candidate_id'],)).fetchone()
            current = app._claim(db, run, 'C-TEST-A')
            self.assertEqual(row['revision_token'], current['revision_token'])
            self.assertEqual(row['source_digest'], fingerprint(trusted_pack_fixture()['claims'][0]))
            self.assertEqual(json.loads(row['payload'])['input']['claimed_amount'], '350.00')
            context = app.harness._context(db, run)
            context['policy_approved'] = False
            db.execute('UPDATE h_runs SET context=? WHERE run_id=?', (canonical(context), run))
        with self.assertRaisesRegex(WorkflowError, 'CANDIDATE_STALE'):
            app.adopt_candidate(self.finance, dict(candidate_id=candidate['candidate_id'],
                expected_revision=current['revision_token'], operation_key='stale-adopt'))
        self.assertEqual(self.job(app, kind='reprocess', run_id=run, claim_ids=['C-TEST-A']), job)

    def test_unrelated_pass_does_not_verify_flag_but_pinned_source_execution_does(self):
        from poc.wayfarer_poc.application import Application
        app = Application(self.path)
        source = trusted_pack_fixture()
        source['claims'][0]['rooming_guests'] = 31
        source['claims'][0]['claimed_amount'] = '450.00'
        for section in source['claims'][0]['sections']:
            section['text'] = section['text'].replace('19 guests', '31 guests').replace('350.00', '450.00')
        for citation in source['claims'][0]['citations']:
            citation['quote'] = citation['quote'].replace('19 guests', '31 guests').replace('350.00', '450.00')
        source['metadata']['source_sha256'] = fingerprint(source['claims'])
        run = app.admit_pack(source, offline_fixture=True)['run_id']
        with app._tx() as db:
            claim = app._claim(db, run, 'C-TEST-A')
        flag = app.create_flag(self.finance, dict(run_id=run, claim_id='C-TEST-A',
            expected_revision=claim['revision_token'], category='wrong_fact', note='Fictional source check',
            document_id=None, locator=None, operation_key='flag-one'))['flag']
        for target in ('Investigating', 'Confirmed', 'Fixing'):
            body = dict(flag_id=flag['flag_id'], expected_version=flag['version'], to_state=target,
                        note='Checked the fictional source', operation_key='flag-' + target)
            if target == 'Fixing':
                body['candidate_version'] = 'offline-candidate-v1'
            if target == 'Confirmed':
                body['root_cause'] = 'extraction'
            flag = app.transition_flag(self.engineer, body)['flag']
        unrelated = self.job(app)
        with app._tx() as db:
            self.assertFalse(app.verification_ok(db, flag, unrelated['job_id']))
        linked = self.job(app, kind='evaluation', flag_ids=[flag['flag_id']], operation_key='linked-eval')
        self.assertTrue(linked['result']['passed'])
        self.assertEqual(linked['result']['flag_verifications'][0]['source_digest'], flag['snapshot']['source_digest'])
        with app._tx() as db:
            self.assertTrue(app.verification_ok(db, flag, linked['job_id']))
            changed = deepcopy(flag)
            changed['candidate_version'] = 'offline-current-v1'
            self.assertFalse(app.verification_ok(db, changed, linked['job_id']))
            changed = deepcopy(flag)
            changed['snapshot']['context_digest'] = '0' * 64
            self.assertFalse(app.verification_ok(db, changed, linked['job_id']))
            db.execute('UPDATE h_claims SET state_version=state_version+1 WHERE run_id=? AND claim_id=?', (run, 'C-TEST-A'))
            self.assertTrue(app.verification_ok(db, flag, linked['job_id']))
            context = app.harness._context(db, run)
            context['policy_approved'] = False
            db.execute('UPDATE h_runs SET context=? WHERE run_id=?', (canonical(context), run))
            self.assertFalse(app.verification_ok(db, flag, linked['job_id']))
        self.assertEqual(linked['result']['candidate']['metrics']['total_cases'], 8)

    def test_source_copy_alone_cannot_verify_unreproduced_or_nonextraction_reports(self):
        from poc.wayfarer_poc.application import Application
        app = Application(self.path)
        run = app.admit_pack(trusted_pack_fixture())['run_id']
        with app._tx() as db:
            claim = app._claim(db, run, 'C-TEST-A')
        flag = app.create_flag(self.finance, dict(run_id=run, claim_id='C-TEST-A',
            expected_revision=claim['revision_token'], category='wrong_fact', note='Fictional policy concern',
            document_id=None, locator=None, operation_key='policy-flag'))['flag']
        for target in ('Investigating', 'Confirmed', 'Fixing'):
            body = dict(flag_id=flag['flag_id'], expected_version=flag['version'], to_state=target,
                        note='Policy behavior requires separate verification', operation_key='policy-' + target)
            if target == 'Confirmed':
                body['root_cause'] = 'policy'
            if target == 'Fixing':
                body['candidate_version'] = 'offline-candidate-v1'
            flag = app.transition_flag(self.engineer, body)['flag']
        job = self.job(app, flag_ids=[flag['flag_id']], operation_key='policy-eval')
        proof = job['result']['flag_verifications'][0]
        self.assertFalse(proof['passed'])
        self.assertEqual(proof['reason'], 'PROOF_NOT_APPLICABLE')
        with app._tx() as db:
            self.assertFalse(app.verification_ok(db, flag, job['job_id']))

    def test_confirmed_and_fixing_badges_and_unlabeled_feedback_remain_outside_metrics(self):
        from poc.wayfarer_poc.application import Application
        app = Application(self.path)
        run = app.admit_pack(trusted_pack_fixture())['run_id']
        with app._tx() as db:
            claim = app._claim(db, run, 'C-TEST-A')
        flag = app.create_flag(self.finance, dict(run_id=run, claim_id='C-TEST-A',
            expected_revision=claim['revision_token'], category='other', note='Explicitly not a gold label',
            document_id=None, locator=None, operation_key='feedback-flag'))['flag']
        baseline_metrics = self.job(app)['result']['candidate']['metrics']
        for target in ('Investigating', 'Confirmed', 'Fixing'):
            self.assertEqual(app.engineering_overview(self.engineer)['counts']['flags'], 1)
            body = dict(flag_id=flag['flag_id'], expected_version=flag['version'], to_state=target,
                        note='An issue report is not an expected label', operation_key='feedback-' + target)
            if target == 'Fixing':
                body['candidate_version'] = 'offline-candidate-v1'
            flag = app.transition_flag(self.engineer, body)['flag']
        queued = app.queue_flag_candidate(self.engineer, dict(flag_id=flag['flag_id'],
            expected_version=flag['version'], operation_key='queue-feedback'))
        self.assertEqual(queued['candidate']['state'], 'Unlabeled')
        self.assertIsNone(queued['candidate']['label'])
        overview = app.engineering_overview(self.engineer)
        self.assertEqual(overview['counts']['flags'], 1)
        self.assertEqual(overview['counts']['datasets'], 1)
        self.assertEqual(overview['metrics']['latest_candidate_metrics'], baseline_metrics)
        panel = app.engineering_panel(self.engineer, 'datasets', {})
        self.assertFalse(panel['labeling_contract']['automatic_gold_labels'])
        self.assertIsNone(panel['feedback_candidates'][0]['label'])
        self.assertEqual(self.job(app, operation_key='after-feedback')['result']['candidate']['metrics'], baseline_metrics)
        technical = app.engineering_panel(self.engineer, 'flags', {'pending': True})
        self.assertNotIn('Explicitly not a gold label', canonical(technical))

    def test_registered_configuration_is_immutable_and_browser_money_and_large_scopes_rejected(self):
        app = self.service()
        with self.assertRaisesRegex(WorkflowError, 'INVALID_JOB'):
            self.job(app, input={'claimed_amount': '0.00'})
        with self.assertRaisesRegex(WorkflowError, 'JOB_LIMIT_EXCEEDED'):
            self.job(app, run_id=app.run_id, claim_ids=['C-X-' + str(i) for i in range(101)])
        self.assertEqual(app.list_jobs(self.engineer), [])
        with app._tx() as db:
            config = json.loads(db.execute('SELECT payload FROM app_configurations WHERE version=?',
                                          ('offline-candidate-v1',)).fetchone()[0])
            config['configuration_digest'] = '0' * 64
            db.execute('UPDATE app_configurations SET payload=? WHERE version=?',
                       (canonical(config), 'offline-candidate-v1'))
        with self.assertRaisesRegex(WorkflowError, 'CONFIGURATION_CONFLICT'):
            self.job(app)
        self.assertEqual(app.list_jobs(self.engineer), [])

    def queued_feedback(self, app, run, claim_id, key, category='wrong_fact'):
        with app._tx() as db:
            claim = app._claim(db, run, claim_id)
        flag = app.create_flag(self.finance, dict(run_id=run, claim_id=claim_id,
            expected_revision=claim['revision_token'], category=category, note='Fictional label review candidate',
            document_id=None, locator=None, operation_key=key + '-create'))['flag']
        for target in ('Investigating', 'Confirmed'):
            flag = app.transition_flag(self.engineer, dict(flag_id=flag['flag_id'],
                expected_version=flag['version'], to_state=target, note='Ready for explicit fictional labels',
                operation_key=key + '-' + target))['flag']
        return app.queue_flag_candidate(self.engineer, dict(flag_id=flag['flag_id'],
            expected_version=flag['version'], operation_key=key + '-queue'))['candidate']

    def test_explicit_registration_labels_matching_feedback_without_inference_or_replay_side_effects(self):
        from poc.wayfarer_poc.application import Application
        app = Application(self.path)
        app.run_id = app.admit_pack(trusted_pack_fixture())['run_id']
        first = self.queued_feedback(app, app.run_id, 'C-TEST-A', 'label-a')
        second = self.queued_feedback(app, app.run_id, 'C-TEST-A', 'label-a2', 'incorrect_warning')
        other = self.queued_feedback(app, app.run_id, 'C-TEST-B', 'label-b')
        measured = self.job(app)
        # A workflow-only return changes the token, not the frozen source facts.
        with app._tx() as db:
            claim = app._claim(db, app.run_id, 'C-TEST-A')
        app.return_review(self.finance, dict(run_id=app.run_id, claim_id='C-TEST-A',
            expected_revision=claim['revision_token'], reason_code='EVIDENCE_REQUIRED', operation_key='label-return'))
        before = financial_rows(app)
        # Deliberately different from model/source output: these are explicitly
        # authored fictional labels, not an inferred model answer or proven gold.
        cases = [dict(case_id='manual-a', run_id=app.run_id, claim_id='C-TEST-A',
                      expected_amount='347.00', expected_issue=True)]
        receipt = self.dataset(app, cases=cases)
        with app._tx() as db:
            labeled = [dict(db.execute('SELECT * FROM app_feedback_candidates WHERE candidate_id=?',
                                      (c['candidate_id'],)).fetchone()) for c in (first, second)]
            unchanged = dict(db.execute('SELECT * FROM app_feedback_candidates WHERE candidate_id=?',
                                       (other['candidate_id'],)).fetchone())
        for candidate in labeled:
            self.assertEqual(candidate['state'], 'Labeled')
            label = json.loads(candidate['label'])
            self.assertEqual(label['expected_amount'], '347.00')
            self.assertIs(label['expected_issue'], True)
            self.assertEqual(label['dataset_id'], receipt['dataset_id'])
            self.assertEqual(label['dataset_digest'], receipt['dataset_digest'])
            self.assertEqual(label['case_id'], 'manual-a')
            self.assertEqual(label['reviewed_by'], self.engineer.actor_id)
            self.assertTrue(label['reviewed_at'])
            self.assertEqual(label['label_kind'], 'developer_provided_fictional')
            self.assertEqual(label['independence'], 'not_established')
            snapshot = json.loads(candidate['snapshot'])
            for pin in ('run_id', 'claim_id', 'revision', 'source_digest', 'context_digest'):
                self.assertEqual(label[pin], snapshot[pin])
        self.assertEqual(receipt['labeled_feedback_count'], 2)
        self.assertEqual(unchanged['state'], 'Unlabeled')
        self.assertIsNone(unchanged['label'])
        self.assertEqual(app.engineering_overview(self.engineer)['counts']['datasets'], 1)
        self.assertEqual(app.job_detail(self.engineer, measured['job_id']), measured)
        self.assertEqual(financial_rows(app), before)
        later = self.queued_feedback(app, app.run_id, 'C-TEST-A', 'label-later', 'other')
        self.assertEqual(self.dataset(app, cases=cases), receipt)
        with self.assertRaisesRegex(WorkflowError, 'DATASET_SPLIT_OVERLAP'):
            self.dataset(app, cases=cases, purpose='holdout', operation_key='label-overlap')
        with app._tx() as db:
            self.assertIsNone(db.execute('SELECT label FROM app_feedback_candidates WHERE candidate_id=?',
                                        (later['candidate_id'],)).fetchone()[0])
            self.assertEqual(db.execute('SELECT label FROM app_feedback_candidates WHERE candidate_id=?',
                                        (first['candidate_id'],)).fetchone()[0], labeled[0]['label'])

    def test_registration_leaves_stale_source_context_and_revision_feedback_unlabeled(self):
        from poc.wayfarer_poc.application import Application
        for stale_pin in ('source', 'context', 'revision'):
            with self.subTest(pin=stale_pin):
                app = Application(Path(self.temp.name) / (stale_pin + '.sqlite'))
                app.run_id = app.admit_pack(trusted_pack_fixture())['run_id']
                candidate = self.queued_feedback(app, app.run_id, 'C-TEST-A', 'stale-' + stale_pin)
                if stale_pin == 'revision':
                    job = self.job(app, kind='reprocess', run_id=app.run_id, claim_ids=['C-TEST-A'])
                    staged = job['result']['reprocess_candidates'][0]
                    app.adopt_candidate(self.finance, dict(candidate_id=staged['candidate_id'],
                        expected_revision=staged['revision_token'], operation_key='stale-revision-adopt'))
                else:
                    with app._tx() as db:
                        if stale_pin == 'source':
                            source = json.loads(db.execute('SELECT source_json FROM app_sources WHERE run_id=? AND claim_id=? AND revision=1',
                                                           (app.run_id, 'C-TEST-A')).fetchone()[0])
                            source['sections'][0]['text'] += ' Revised fictional source.'
                            db.execute('UPDATE app_sources SET source_json=? WHERE run_id=? AND claim_id=? AND revision=1',
                                       (canonical(source), app.run_id, 'C-TEST-A'))
                        else:
                            context = app.harness._context(db, app.run_id)
                            context['policy']['version'] = 'revised-fictional-policy'
                            db.execute('UPDATE h_runs SET context=? WHERE run_id=?', (canonical(context), app.run_id))
                receipt = self.dataset(app)
                self.assertEqual(receipt['labeled_feedback_count'], 0)
                with app._tx() as db:
                    row = db.execute('SELECT state,label FROM app_feedback_candidates WHERE candidate_id=?',
                                     (candidate['candidate_id'],)).fetchone()
                    self.assertEqual(row['state'], 'Unlabeled')
                    self.assertIsNone(row['label'])
    def test_panels_report_actual_counts_and_unavailable_costs_without_seeded_metrics(self):
        app = self.service()
        overview = app.engineering_overview(self.engineer)
        self.assertEqual(overview['counts']['flags'], 0)
        self.assertEqual(overview['metrics']['jobs_completed'], 0)
        self.assertIsNone(overview['metrics']['billing_usd'])
        self.assertIsNone(overview['metrics']['model_input_tokens'])
        self.assertIsNone(overview['metrics']['latest_candidate_metrics'])
        for panel in ('flags', 'cost', 'evaluations', 'runs', 'quality', 'datasets', 'models', 'policies', 'privacy', 'activity'):
            self.assertIsInstance(app.engineering_panel(self.engineer, panel, {})['records'], list)
        job = self.job(app)
        overview = app.engineering_overview(self.engineer)
        self.assertEqual(overview['metrics']['jobs_completed'], 1)
        self.assertEqual(overview['metrics']['latest_candidate_metrics'], job['result']['candidate']['metrics'])
        self.assertEqual(len(app.engineering_panel(self.engineer, 'models', {})['records']), 2)


if __name__ == '__main__':
    unittest.main()
