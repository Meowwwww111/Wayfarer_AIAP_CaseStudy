"""Disposable orchestration checks; no source bundle, provider or real labels."""
from copy import deepcopy
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from eval import workflow_split as runner
from eval.claim_partition import load_partition, partition_fingerprint
from poc.wayfarer_workflow.store import fingerprint


class WorkflowSplitTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.output = self.directory / 'run'
        self.source = self.directory / 'source.zip'
        self.source.write_bytes(b'Unopened synthetic source-container fixture')
        self.source_digest = hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.partition = load_partition(runner.PARTITION)
        self.partition.update(partition_id='synthetic-orchestration-20-10',
                              train_ids=[f'C-{i:04d}' for i in range(1001, 1021)],
                              test_ids=[f'C-{i:04d}' for i in range(1021, 1031)])
        self.partition_path = self.directory / 'partition.json'
        self.partition_path.write_text(json.dumps(self.partition))
        self.pack = self._pack()
        self.code = runner.code_state()
        for attribute, value in [('PARTITION', self.partition_path),
                                 ('code_state', None),
                                 ('AUDITED_LABEL_FREE_SOURCE_SHA256', self.pack['metadata']['source_sha256'])]:
            if attribute == 'code_state':
                change = patch.object(runner, attribute, return_value=deepcopy(self.code))
            else:
                change = patch.object(runner, attribute, value, create=True)
            change.start(); self.addCleanup(change.stop)
        self.allowlist = patch.object(runner, 'AUDITED_SOURCE_SHA256', frozenset({self.source_digest}), create=True)
        self.allowlist.start(); self.addCleanup(self.allowlist.stop)

    def _pack(self):
        claims = []
        for cid in self.partition['train_ids'] + self.partition['test_ids']:
            sections = [{'document': f'claims/{cid}/claim.pdf', 'page': 1, 'kind': 'claim', 'text': 'Total claimed S$350.00'},
                        {'document': f'claims/{cid}/manifest.pdf', 'page': 1, 'kind': 'manifest', 'text': 'Scheduled departure: 09:00'},
                        {'document': f'claims/{cid}/rooming.pdf', 'page': 1, 'kind': 'rooming', 'text': 'Total 19 guests'}]
            citations = [{'field': field, 'document': section['document'], 'page': 1, 'quote': section['text']}
                         for field, section in zip(('claimed_amount', 'scheduled_departure', 'rooming_guests'), sections)]
            citations += [{'field': 'days', 'document': 'tour_assignments.csv', 'page': None, 'quote': '5D4N synthetic tour'},
                          {'field': 'hr_status', 'document': 'hr_tour_leaders.csv', 'page': None, 'quote': f'TL-{cid},staff'}]
            value = dict(claim_id=cid, tour_code='AS-SYNTH-' + cid, tour_leader_id='TL-' + cid,
                         days=5, region='AS', hr_status='staff', scheduled_departure='09:00', rooming_guests=19,
                         claimed_amount='350.00', ops_status=None, ops_daily_rate=None, ops_total=None,
                         replaces_claim_id=None, issues=[], citations=citations, sections=sections)
            value['input_fingerprint'] = fingerprint(value)
            claims.append(value)
        return {'metadata': {'classification': 'fictional_benchmark', 'labels_loaded': False,
                             'source_sha256': fingerprint(claims)},
                'policy': {'version': 'synthetic-policy-v1', 'daily_rates': {'AS': {'staff': '70.00', 'freelancer': '60.00'}},
                           'midnight_amount': '60.00', 'large_group_amount': '100.00'}, 'claims': claims}

    def _prepare(self, *, wrong_training_label=False):
        expected = {claim['claim_id']: '350.00' for claim in self.pack['claims']}
        if wrong_training_label:
            expected[self.partition['train_ids'][0]] = '351.00'
        with patch('eval.claim_partition.load_expected_amounts', return_value=expected):
            return runner.prepare_run(self.output, self.source, self.partition_path)

    def _load(self, path, *, claim_ids=None):
        self.assertEqual(Path(path).resolve(), self.source.resolve())
        result = deepcopy(self.pack)
        if claim_ids is not None:
            result['claims'] = [claim for claim in result['claims'] if claim['claim_id'] in set(claim_ids)]
            result['metadata']['source_sha256'] = fingerprint(result['claims'])
        return result

    def _infer(self, split):
        with patch.object(runner, 'load_pack', side_effect=self._load) as loader, redirect_stdout(io.StringIO()):
            result = runner.infer(self.output, split, kind='deterministic')
        self.assertEqual(loader.call_args.kwargs['claim_ids'], self.partition[split + '_ids'])
        return result

    def _frozen(self):
        self._prepare(); self._infer('train'); runner.score(self.output, 'train')
        return runner.freeze(self.output)

    def _edit(self, relative, change):
        path = self.output / relative
        value = json.loads(path.read_text()); change(value); path.write_text(json.dumps(value))

    def test_prepare_rejects_unaudited_source_before_opening_any_labels(self):
        with patch.object(runner, 'AUDITED_SOURCE_SHA256', frozenset()), \
                patch.object(runner, 'prepare_labels', side_effect=AssertionError('unaudited source reached the label reader')) as label_reader:
            with self.assertRaises(ValueError):
                runner.prepare_run(self.output, self.source, self.partition_path)
            label_reader.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_training_inference_loads_only_training_source_and_never_reads_gold(self):
        self._prepare()
        with patch('eval.claim_partition.load_expected_amounts', side_effect=AssertionError('inference opened labels')):
            result = self._infer('train')
        self.assertEqual((result['claims'], result['usage']['external_calls']), (20, 0))
        predictions = json.loads((self.output / 'train/predictions.json').read_text())
        self.assertEqual({c['claim_id'] for c in predictions['inputs']}, set(self.partition['train_ids']))
        self.assertFalse((self.output / 'test').exists())
        scored = runner.score(self.output, 'train')
        self.assertEqual((scored['correctCount'], scored['totalExpected']), (20, 20))

    def test_test_inference_without_freeze_never_opens_test_source_or_labels(self):
        self._prepare()
        with patch.object(runner, 'load_pack', side_effect=AssertionError('test source opened before freeze')) as source, \
                patch('eval.claim_partition.load_expected_amounts', side_effect=AssertionError('test labels opened before freeze')) as labels:
            with self.assertRaises((OSError, ValueError)):
                runner.infer(self.output, 'test', kind='deterministic')
            source.assert_not_called(); labels.assert_not_called()
        self.assertFalse((self.output / 'test/started.json').exists())

    def test_training_target_miss_keeps_freeze_and_test_closed(self):
        self._prepare(wrong_training_label=True); self._infer('train')
        scored = runner.score(self.output, 'train')
        self.assertEqual(scored['correctCount'], 19)
        with self.assertRaises(ValueError):
            runner.freeze(self.output)
        self.assertFalse((self.output / 'freeze.json').exists())

    def test_changed_training_predictions_cannot_be_frozen_as_the_scored_version(self):
        self._prepare(); self._infer('train'); runner.score(self.output, 'train')
        self._edit('train/predictions.json', lambda value: value['claims'][0].update(calculated_amount='999.00'))
        with self.assertRaises(ValueError):
            runner.freeze(self.output)
        self.assertFalse((self.output / 'freeze.json').exists())

    def test_fabricated_successful_training_metrics_cannot_open_test_gate(self):
        self._prepare(wrong_training_label=True); self._infer('train'); runner.score(self.output, 'train')
        self._edit('reports/train.json', lambda value: value['metrics'].update(observedTargetMet=True, correctCount=20, accuracy=1.0))
        with self.assertRaises(ValueError):
            runner.freeze(self.output)
        self.assertFalse((self.output / 'freeze.json').exists())

    def test_embedded_freeze_partition_and_file_manifest_are_integrity_checked(self):
        self._frozen()
        self._edit('freeze.json', lambda value: value['partition']['train_ids'].reverse())
        with self.assertRaises(ValueError):
            runner.validate_freeze(self.output)

    def test_code_change_invalidates_gate_before_any_test_source_read(self):
        self._frozen()
        changed = {**self.code, 'pipeline_sha256': 'f' * 64}
        with patch.object(runner, 'code_state', return_value=changed), \
                patch.object(runner, 'load_pack', side_effect=AssertionError('changed pipeline read test source')) as loader:
            with self.assertRaises(ValueError):
                runner.infer(self.output, 'test', kind='deterministic')
            loader.assert_not_called()
        self.assertFalse((self.output / 'test/started.json').exists())

    def test_modified_test_predictions_are_rejected_before_scoring_labels(self):
        self._frozen(); self._infer('test')
        self._edit('test/predictions.json', lambda value: value['claims'][0].update(calculated_amount='999.00'))
        with patch('eval.claim_partition.load_expected_amounts', side_effect=AssertionError('tampered predictions reached test labels')) as labels:
            with self.assertRaises(ValueError):
                runner.score(self.output, 'test')
            labels.assert_not_called()

    def test_test_runtime_configuration_must_match_frozen_configuration(self):
        self._frozen(); self._infer('test')
        self._edit('test/runtime.json', lambda value: value.update(configuration_sha256='f' * 64))
        with patch('eval.claim_partition.load_expected_amounts', side_effect=AssertionError('changed configuration reached test labels')) as labels:
            with self.assertRaises(ValueError):
                runner.score(self.output, 'test')
            labels.assert_not_called()

    def test_changed_training_runtime_configuration_is_rejected_before_labels(self):
        self._prepare(); self._infer('train')
        self._edit('train/runtime.json', lambda value: value.update(configuration_sha256='f' * 64))
        with patch('eval.claim_partition.load_expected_amounts', side_effect=AssertionError('unbound training config reached labels')) as labels:
            with self.assertRaises(ValueError):
                runner.score(self.output, 'train')
            labels.assert_not_called()

    def test_changed_training_runtime_and_start_marker_still_require_actual_configuration(self):
        self._prepare(); self._infer('train')
        for relative in ('train/runtime.json', 'train/started.json'):
            self._edit(relative, lambda value: value.update(configuration_sha256='f' * 64))
        with patch('eval.claim_partition.load_expected_amounts', side_effect=AssertionError('fabricated config reached labels')) as labels:
            with self.assertRaises(ValueError):
                runner.score(self.output, 'train')
            labels.assert_not_called()

    def test_recorded_extractor_path_commits_every_training_observation_without_provider_access(self):
        self._prepare()
        class OfflineExtractor:
            version = 'synthetic-observation-fixture-v1'
            configuration_fingerprint = fingerprint({'fixture': 'no-provider'})
            usage = {'external_calls': 0, 'model_input_tokens': None, 'model_output_tokens': None}
            def __init__(self):
                self.calls = []
            def extract(self, claim):
                self.calls.append(claim['claim_id'])
                return deepcopy(claim)
        extractor = OfflineExtractor()
        with patch.object(runner, '_extractor', return_value=extractor), \
                patch.object(runner, 'load_pack', side_effect=self._load), redirect_stdout(io.StringIO()):
            result = runner.infer(self.output, 'train', kind='azure', allow_external=True, allow_unpriced=True)
        self.assertEqual(extractor.calls, self.partition['train_ids'])
        self.assertEqual(result['usage']['external_calls'], 0)
        observations = sorted((self.output / 'train/observations').glob('*.json'))
        self.assertEqual(len(observations), 20)
        for path in observations:
            record = json.loads(path.read_text())
            self.assertEqual(record['configuration_sha256'], extractor.configuration_fingerprint)
            self.assertEqual(record['timing']['external_calls'], 0)
        score = runner.score(self.output, 'train')
        self.assertEqual(score['correctCount'], 20)

    def test_prepared_run_source_must_still_be_audited_before_inference(self):
        self._prepare()
        with patch.object(runner, 'AUDITED_SOURCE_SHA256', frozenset()), \
                patch.object(runner, 'load_pack', side_effect=AssertionError('unaudited prepared run opened source')) as loader:
            with self.assertRaises(ValueError):
                runner.infer(self.output, 'train', kind='deterministic')
            loader.assert_not_called()

    def test_freeze_per_file_manifest_cannot_be_rewritten_independently(self):
        self._frozen()
        self._edit('freeze.json', lambda value: value['files'].update({next(iter(value['files'])): 'f' * 64}))
        with self.assertRaises(ValueError):
            runner.validate_freeze(self.output)

    def test_successful_test_is_retrospective_and_cannot_be_repeated(self):
        self._frozen(); self._infer('test'); scored = runner.score(self.output, 'test')
        self.assertEqual((scored['correctCount'], scored['totalExpected']), (10, 10))
        report = json.loads((self.output / 'reports/test.json').read_text())
        self.assertEqual(report['dataset']['split'], 'retrospective_test')
        self.assertIs(report['dataset']['independentHoldout'], False)
        with patch.object(runner, 'load_pack', side_effect=AssertionError('repeated test source read')) as loader:
            with self.assertRaises(ValueError):
                runner.infer(self.output, 'test', kind='deterministic')
            loader.assert_not_called()

    def test_consistently_rewritten_local_partition_cannot_replace_user_manifest(self):
        self._prepare()
        changed = deepcopy(self.partition)
        changed['train_ids'][0], changed['test_ids'][0] = changed['test_ids'][0], changed['train_ids'][0]
        (self.output / 'partition.json').write_text(json.dumps(changed))
        self._edit('preparation.json', lambda value: value.update(partition_sha256=partition_fingerprint(changed)))
        with patch.object(runner, 'load_pack', side_effect=AssertionError('altered partition read source')) as loader:
            with self.assertRaises(ValueError):
                runner.infer(self.output, 'train', kind='deterministic')
            loader.assert_not_called()

    def test_combination_preserves_predicted_inputs_and_uses_full_source_authority(self):
        self._frozen(); self._infer('test'); runner.score(self.output, 'test')
        before = {split: json.loads((self.output / split / 'predictions.json').read_text()) for split in ('train', 'test')}
        with patch.object(runner, 'load_pack', side_effect=self._load):
            result = runner.combine(self.output)
        self.assertEqual(result['combined_claims'], 30)
        combined = json.loads((self.output / 'combined/predictions.json').read_text())
        expected = {claim['claim_id']: claim for batch in before.values() for claim in batch['inputs']}
        for claim in combined['inputs']:
            original = expected[claim['claim_id']]
            self.assertEqual({k: v for k, v in claim.items() if k != 'input_fingerprint'},
                             {k: v for k, v in original.items() if k != 'input_fingerprint'})
        self.assertEqual(combined['usage']['external_calls'], 0)
