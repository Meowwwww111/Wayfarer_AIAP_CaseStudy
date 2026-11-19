"""Trusted frozen-evaluation admission cannot change Finance authority."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from eval.workflow import score_amounts
from poc.wayfarer_poc.application import Application
from poc.wayfarer_poc.common import AppUser
from poc.wayfarer_poc.seed import fictional_pack
from poc.wayfarer_workflow.runner import build_batch
from poc.wayfarer_workflow.store import canonical, fingerprint, WorkflowError


def unit_pack():
    # These are generated test facts, never the original C-09xx source files.
    raw = json.dumps(fictional_pack(30))
    for number in range(1, 31):
        raw = raw.replace(f'C-DEMO-{number:04d}', f'C-UNIT-{number:04d}')
    pack = json.loads(raw)
    pack['metadata']['source_sha256'] = fingerprint(pack['claims'])
    return pack


class PocBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = Application(Path(self.temp.name) / 'poc.sqlite')
        self.fo = AppUser('benchmark-fo', 'benchmark.fo', 'Benchmark Finance', 'finance')
        self.engineer = AppUser('benchmark-ai', 'benchmark.ai', 'Benchmark Engineer', 'engineer')
        pack = unit_pack()
        batch = build_batch(pack)
        batch['extractor'] = 'test-frozen-extractor-v1'
        batch['provider_configuration_sha256'] = 'a' * 64
        self.run = self.app.admit_pack(pack, predictions=batch)['run_id']
        test_numbers = {2, 3, 4, 10, 13, 14, 15, 23, 25, 26}
        self.partition = {'partition_id': 'unit-20-10', 'classification': 'fictional_benchmark',
            'train_ids': [f'C-UNIT-{i:04d}' for i in range(1, 31) if i not in test_numbers],
            'test_ids': [f'C-UNIT-{i:04d}' for i in sorted(test_numbers)],
            'prior_exposure': True, 'independent_holdout': False, 'target': '0.99'}
        reports = []
        for key, split in [('train_ids', 'training'), ('test_ids', 'retrospective_test')]:
            predictions = [row for row in batch['claims'] if row['claim_id'] in self.partition[key]]
            expected = {row['claim_id']: row['calculated_amount'] or '0.00' for row in predictions}
            report = score_amounts(predictions, expected)
            report['dataset'].update(split=split, prior_exposure=True, independentHoldout=False)
            reports.append(report)
        self.train, self.test = reports
        self.freeze = {'partition': self.partition, 'partition_sha256': fingerprint(self.partition),
            'code_sha256': batch['code_sha256'], 'configuration_sha256': 'a' * 64,
            'training_predictions_sha256': self.train['fingerprints']['predictionsSha256'], 'pipeline_sha256': 'c' * 64,
            'source_sha256': batch['source_sha256']}
        for report in (self.train, self.test):
            report['fingerprints'].update(partitionSha256=self.freeze['partition_sha256'],
                codeSha256=self.freeze['code_sha256'], configurationSha256=self.freeze['configuration_sha256'],
                pipelineSha256=self.freeze['pipeline_sha256'])
        self.test['freeze'] = {key: self.freeze[key] for key in ('code_sha256', 'configuration_sha256',
            'partition_sha256', 'training_predictions_sha256')}
        self.usage = {'external_calls': 0, 'model_input_tokens': None, 'model_output_tokens': None,
                      'external_provider_spend_usd': None, 'retries': 0}

    def financial_state(self):
        with self.app._tx() as db:
            return {name: [tuple(row) for row in db.execute(f'SELECT * FROM {name} ORDER BY rowid')]
                    for name in ('h_runs', 'h_claims', 'h_revisions', 'h_validations', 'h_batches', 'h_members', 'h_exports', 'h_audit')}

    def publish(self, **overrides):
        args = dict(run_id=self.run, train_report=self.train, test_report=self.test,
                    freeze=self.freeze, provider_usage=self.usage)
        args.update(overrides)
        return self.app.import_split_results(**args)

    def test_import_is_immutable_measured_metadata_without_financial_writes(self):
        before = self.financial_state()
        result = self.publish()
        self.assertEqual(result['test']['dataset']['split'], 'retrospective_test')
        self.assertFalse(result['test']['dataset']['independentHoldout'])
        self.assertTrue(result['test']['dataset']['prior_exposure'])
        self.assertEqual(result['training']['metrics']['totalExpected'], 20)
        self.assertEqual(result['test']['metrics']['totalExpected'], 10)
        self.assertEqual(self.publish(), result)
        self.assertEqual(before, self.financial_state())
        self.assertNotIn('expected_amount', canonical(result))
        with self.app._tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM app_jobs').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM app_benchmark_evaluations').fetchone()[0], 1)
        panel = self.app.engineering_panel(self.engineer, 'evaluations', {'pending': True})
        self.assertEqual(panel['benchmark_evaluations'][0]['evaluation_id'], result['evaluation_id'])

    def test_scope_config_prior_exposure_and_metrics_mismatches_are_rejected(self):
        mutations = []
        bad = deepcopy(self.freeze); bad['code_sha256'] = 'd' * 64; mutations.append({'freeze': bad})
        bad = deepcopy(self.freeze); bad['configuration_sha256'] = 'd' * 64; mutations.append({'freeze': bad})
        bad = deepcopy(self.freeze); bad['partition_sha256'] = 'd' * 64; mutations.append({'freeze': bad})
        bad = deepcopy(self.freeze); bad['source_sha256'] = 'd' * 64; mutations.append({'freeze': bad})
        bad = deepcopy(self.test); bad['dataset']['independentHoldout'] = True; mutations.append({'test_report': bad})
        bad = deepcopy(self.test); bad['cases'][0]['claim_id'] = self.partition['train_ids'][0]; mutations.append({'test_report': bad})
        bad = deepcopy(self.test); bad['metrics']['accuracy'] = .123; mutations.append({'test_report': bad})
        bad = deepcopy(self.test); bad['cases'][0]['calculated_amount'] = '999999.00'; mutations.append({'test_report': bad})
        for change in mutations:
            with self.subTest(change=next(iter(change))):
                with self.assertRaises(WorkflowError):
                    self.publish(**change)
        with self.app._tx() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM app_benchmark_evaluations').fetchone()[0], 0)

    def test_a_changed_request_cannot_replace_published_measurement(self):
        original = self.publish()
        changed = dict(self.usage, external_calls=1)
        with self.assertRaisesRegex(WorkflowError, '^BENCHMARK_CONFLICT$'):
            self.publish(provider_usage=changed)
        self.assertEqual(self.publish(), original)

    def test_default_switch_preserves_old_financial_and_workspace_records(self):
        legacy = self.app.admit_pack(fictional_pack(3))['run_id']
        held = self.app.claim_view(self.fo, legacy, 'C-DEMO-0003')
        self.app.return_review(self.fo, {'run_id': legacy, 'claim_id': held['claim_id'],
            'expected_revision': held['revision_token'], 'reason_code': 'EVIDENCE_REQUIRED', 'operation_key': 'legacy-return'})
        value = {'theme': 'dark', 'density': 'compact', 'queue': {'run_id': legacy,
            'selected_claim_id': 'C-DEMO-0003', 'operations': [{'key': 'legacy-return', 'state': 'Complete'}],
            'search': 'C-DEMO', 'page': 2, 'list': 'reviewed'}, 'panel_context': {'panel': 'flags'}}
        self.app.save_preferences(self.fo, {'expected_version': 1, 'value': value, 'operation_key': 'old-preferences'})
        self.app.save_draft(self.fo, {'kind': 'review_note', 'scope': 'old-claim', 'expected_version': 1,
            'value': {'note': 'Private original draft'}, 'operation_key': 'old-draft'})
        before = self.financial_state()
        result = self.app.set_default_run(self.run)
        self.assertEqual(result['updated_preferences'], 1)
        saved = self.app.preferences(self.fo)['value']
        self.assertEqual(saved['queue']['run_id'], self.run)
        self.assertEqual(saved['queue']['selected_claim_id'], '')
        self.assertEqual(saved['queue']['operations'], value['queue']['operations'])
        self.assertEqual(saved['theme'], 'dark')
        self.assertEqual(saved['panel_context'], value['panel_context'])
        self.assertEqual(self.app.draft(self.fo, 'review_note', 'old-claim')['value']['note'], 'Private original draft')
        self.assertEqual(before, self.financial_state())
        self.assertEqual(self.app.queue_view(self.fo)['run_id'], self.run)
        self.assertEqual(self.app.queue_view(self.fo, legacy)['run_id'], legacy)
        self.assertEqual(self.app.set_default_run(self.run)['updated_preferences'], 0)

    def test_default_switch_and_read_projections_have_no_browser_write_endpoint(self):
        with self.assertRaisesRegex(WorkflowError, '^RUN_NOT_FOUND$'):
            self.app.set_default_run('not-admitted')
        with self.assertRaisesRegex(WorkflowError, '^PERMISSION_DENIED$'):
            self.app.engineering_panel(self.fo, 'evaluations')
        with self.assertRaisesRegex(WorkflowError, '^PERMISSION_DENIED$'):
            self.app.queue_view(self.engineer)
        source = (Path(__file__).resolve().parents[2] / 'poc/wayfarer_poc/http.py').read_text()
        self.assertNotIn('import_split_results', source)
        self.assertNotIn('set_default_run', source)

    def test_actual_split_report_prior_exposure_schema_is_accepted(self):
        training, testing = deepcopy(self.train), deepcopy(self.test)
        for report in (training, testing):
            report['dataset']['prior_exposure'] = True
        result = self.publish(train_report=training, test_report=testing)
        self.assertTrue(result['training']['dataset']['prior_exposure'])
        self.assertTrue(result['test']['dataset']['prior_exposure'])

    def test_report_hashes_must_match_the_frozen_configuration(self):
        train, test = deepcopy(self.train), deepcopy(self.test)
        for report in (train, test):
            report['fingerprints'].update(partitionSha256=self.freeze['partition_sha256'],
                codeSha256=self.freeze['code_sha256'], configurationSha256=self.freeze['configuration_sha256'],
                pipelineSha256=self.freeze['pipeline_sha256'])
        train['fingerprints']['predictionsSha256'] = self.freeze['training_predictions_sha256']
        test['freeze'] = {key: self.freeze[key] for key in ('code_sha256', 'configuration_sha256',
            'partition_sha256', 'training_predictions_sha256')}
        for key in ('partitionSha256', 'codeSha256', 'configurationSha256', 'pipelineSha256'):
            changed = deepcopy(test)
            changed['fingerprints'][key] = 'e' * 64
            with self.subTest(key=key):
                with self.assertRaises(WorkflowError):
                    self.publish(train_report=train, test_report=changed)

    def test_default_quality_scope_does_not_mix_preserved_load_fixtures(self):
        legacy = self.app.admit_pack(fictional_pack(3))['run_id']
        self.app.set_default_run(self.run)
        panel = self.app.engineering_panel(self.engineer, 'quality')
        self.assertTrue(panel['records'])
        self.assertTrue(all(record['run_id'] == self.run for record in panel['records']))
        self.assertEqual(panel['context']['default_run_id'], self.run)
        runs = {row['run_id']: row for row in panel['context']['runs']}
        self.assertTrue(runs[self.run]['is_default'])
        self.assertFalse(runs[legacy]['is_default'])
        self.assertTrue(runs[legacy]['load_fixture'])
        policies = self.app.engineering_panel(self.engineer, 'policies')['records']
        self.assertEqual([record['run_id'] for record in policies], [self.run])
        self.assertEqual(len(self.app.queue_view(self.fo, legacy)['claims']), 3)

    def test_observed_timing_is_preserved_and_nonfinite_timing_is_rejected(self):
        training, testing = deepcopy(self.train), deepcopy(self.test)
        training['execution'] = {'elapsed_ms': 125.5, 'usage': self.usage}
        testing['execution'] = {'elapsed_ms': 55, 'usage': self.usage}
        result = self.publish(train_report=training, test_report=testing)
        self.assertEqual(result['training']['execution']['elapsed_ms'], 125.5)
        self.assertEqual(result['test']['execution']['elapsed_ms'], 55)
        self.assertIsNone(result['provider_usage']['external_provider_spend_usd'])
        changed = deepcopy(testing)
        changed['execution']['elapsed_ms'] = float('nan')
        with self.assertRaises(WorkflowError):
            self.publish(train_report=training, test_report=changed)

    def test_absent_or_changed_test_gate_and_training_hash_are_rejected(self):
        testing = deepcopy(self.test)
        del testing['freeze']
        with self.assertRaises(WorkflowError):
            self.publish(test_report=testing)
        testing = deepcopy(self.test)
        testing['freeze']['configuration_sha256'] = 'e' * 64
        with self.assertRaises(WorkflowError):
            self.publish(test_report=testing)
        training = deepcopy(self.train)
        training['fingerprints']['predictionsSha256'] = 'e' * 64
        with self.assertRaises(WorkflowError):
            self.publish(train_report=training)
