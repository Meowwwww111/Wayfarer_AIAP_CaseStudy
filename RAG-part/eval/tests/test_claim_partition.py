"""Partition custody/scoring tests with invented claims and labels only."""
from copy import deepcopy
import csv
import hashlib
import io
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from eval.claim_partition import (PartitionError, load_partition, partition_fingerprint,
                                  prepare_labels, score_split)


def partition_fixture():
    return {'schema_version': 'wayfarer-fixed-partition-v1', 'partition_id': 'invented-20-10',
            'classification': 'fictional_benchmark', 'expected_corpus_count': 30,
            'train_ids': [f'C-INVENTED-{i:02d}' for i in range(20)],
            'test_ids': [f'C-INVENTED-{i:02d}' for i in range(20, 30)],
            'target': '0.99', 'prior_exposure': True, 'independent_holdout': False,
            'primary_metric': 'exact_calculated_entitlement_cents_per_claim',
            'test_description': 'Retrospective fictional regression only.',
            'tuning_method': 'prompt_and_extraction_pipeline', 'model_weight_training': False}


def labels_bytes(partition):
    text = io.StringIO(newline='')
    writer = csv.writer(text); writer.writerow(['claim_id', 'correct_sgd'])
    for index, claim_id in enumerate(partition['train_ids'] + partition['test_ids']):
        writer.writerow([claim_id, f'{index + 1}.00'])
    return text.getvalue().encode()


def predictions(ids):
    return [{'claim_id': cid, 'status': 'ReviewReady', 'calculated_amount': f'{index + 1}.00'}
            for index, cid in enumerate(ids)]


class ClaimPartitionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.partition = partition_fixture()
        self.path = self.root / 'partition.json'; self.path.write_text(json.dumps(self.partition))
        self.labels = self.root / 'checked_claims.csv'; self.labels.write_bytes(labels_bytes(self.partition))

    def proof(self):
        return {'code_sha256': 'a' * 64, 'configuration_sha256': 'b' * 64,
                'partition_sha256': partition_fingerprint(self.partition),
                'training_predictions_sha256': 'c' * 64}

    def test_manifest_rejects_overlap_duplicates_wrong_sizes_and_label_bearing_fields(self):
        self.assertEqual(load_partition(self.path), self.partition)
        for mutate in (lambda v: v['test_ids'].__setitem__(0, v['train_ids'][0]),
                       lambda v: v['train_ids'].__setitem__(1, v['train_ids'][0]),
                       lambda v: v['test_ids'].pop(), lambda v: v.update(target=0.99),
                       lambda v: v.update(expected_corpus_count=True),
                       lambda v: v.update(answers={'private': '900.00'}),
                       lambda v: v.update(independent_holdout=True)):
            value = deepcopy(self.partition); mutate(value); self.path.write_text(json.dumps(value))
            with self.subTest(value=value), self.assertRaisesRegex(PartitionError, '^INVALID_PARTITION$'):
                load_partition(self.path)

    def test_manifest_duplicate_json_keys_are_rejected(self):
        self.path.write_text('{"train_ids":[],"train_ids":[]}')
        with self.assertRaisesRegex(PartitionError, '^INVALID_PARTITION$'):
            load_partition(self.path)

    def test_custodian_writes_private_disjoint_label_files_and_no_answers_in_metadata(self):
        prepared = prepare_labels(self.labels, self.partition, self.root / 'private-labels')
        self.assertEqual((prepared['train_count'], prepared['test_count']), (20, 10))
        self.assertEqual(prepared['partition_sha256'], partition_fingerprint(self.partition))
        for name, ids in [('train', self.partition['train_ids']), ('test', self.partition['test_ids'])]:
            path = Path(prepared[f'{name}_labels'])
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual([r['claim_id'] for r in csv.DictReader(io.StringIO(path.read_text()))], ids)
            self.assertEqual(prepared[f'{name}_labels_sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertNotIn('correct_sgd', json.dumps(prepared))
        original = Path(prepared['train_labels']).read_bytes()
        with self.assertRaisesRegex(PartitionError, '^LABEL_OUTPUT_EXISTS$'):
            prepare_labels(self.labels, self.partition, self.root / 'private-labels')
        self.assertEqual(Path(prepared['train_labels']).read_bytes(), original)

    def test_label_corpus_must_match_the_whole_partition_without_partial_writes(self):
        self.labels.write_text('claim_id,correct_sgd\nC-UNKNOWN,1.00\n')
        with self.assertRaisesRegex(PartitionError, '^LABEL_CORPUS_MISMATCH$'):
            prepare_labels(self.labels, self.partition, self.root / 'absent')
        self.assertFalse((self.root / 'absent').exists())

    def test_test_gate_is_validated_before_any_label_or_prediction_read(self):
        for proof in (None, {}, {'code_sha256': 'PRIVATE'}, self.proof() | {'partition_sha256': '0' * 64}):
            with self.subTest(proof=proof), patch('eval.claim_partition.load_expected_amounts') as read_labels:
                with self.assertRaisesRegex(PartitionError, '^FREEZE_REQUIRED$'):
                    score_split(self.root / 'missing.json', self.root / 'missing.csv', self.partition, 'test', frozen_manifest=proof)
                read_labels.assert_not_called()

    def test_training_keeps_failed_missing_duplicate_and_extra_outputs_in_diagnostics(self):
        prepared = prepare_labels(self.labels, self.partition, self.root / 'labels')
        rows = predictions(self.partition['train_ids'])
        rows[0]['status'] = 'NeedsInformation'; rows[0]['calculated_amount'] = None
        rows.pop(); rows.append(dict(rows[1])); rows.append({'claim_id': 'C-EXTRA', 'status': 'ReviewReady', 'calculated_amount': '1.00'})
        report = score_split(rows, prepared['train_labels'], self.partition, 'training')
        self.assertEqual(report['dataset']['split'], 'training')
        self.assertEqual(report['dataset']['accuracyPercentagePointsPerClaim'], 5)
        self.assertEqual(report['metrics']['totalExpected'], 20)
        self.assertEqual(report['metrics']['correctCount'], 17)
        self.assertEqual(report['metrics']['failed'], 1)
        self.assertEqual(report['metrics']['missing'], 1)
        self.assertEqual(report['metrics']['duplicateClaims'], 1)
        self.assertEqual(report['metrics']['extraClaims'], 1)
        self.assertFalse(report['metrics']['observedTargetMet'])

    def test_test_report_is_retrospective_exact_and_requires_every_one_of_ten(self):
        prepared = prepare_labels(self.labels, self.partition, self.root / 'labels')
        rows = [{'claim_id': cid, 'status': 'ReviewReady', 'calculated_amount': f'{index + 21}.00'}
                for index, cid in enumerate(self.partition['test_ids'])]
        path = self.root / 'frozen-predictions.json'; path.write_text(json.dumps({'claims': rows}))
        report = score_split(path, prepared['test_labels'], self.partition, 'test', frozen_manifest=self.proof())
        self.assertEqual(report['dataset']['split'], 'retrospective_test')
        self.assertTrue(report['dataset']['prior_exposure']); self.assertFalse(report['dataset']['independentHoldout'])
        self.assertEqual(report['dataset']['accuracyPercentagePointsPerClaim'], 10)
        self.assertEqual(report['metrics']['correctCount'], 10); self.assertTrue(report['metrics']['observedTargetMet'])
        self.assertEqual(report['fingerprints']['predictionsSha256'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertNotIn('thirty', ' '.join(report['limitations']))
        rows[-1]['calculated_amount'] = '0.00'
        failed = score_split(rows, prepared['test_labels'], self.partition, 'test', frozen_manifest=self.proof())
        self.assertEqual(failed['metrics']['accuracy'], .9); self.assertFalse(failed['metrics']['observedTargetMet'])

    def test_scoring_refuses_mixed_or_wrong_label_files(self):
        prepared = prepare_labels(self.labels, self.partition, self.root / 'labels')
        with self.assertRaisesRegex(PartitionError, '^LABEL_PARTITION_MISMATCH$'):
            score_split([], self.labels, self.partition, 'train')
        with self.assertRaisesRegex(PartitionError, '^LABEL_PARTITION_MISMATCH$'):
            score_split([], prepared['train_labels'], self.partition, 'test', frozen_manifest=self.proof())


if __name__ == '__main__':
    unittest.main()
