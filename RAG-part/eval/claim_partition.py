"""Evaluator-only custody of the user's fixed, retrospective 20/10 partition.

No inference or processing package is imported. Test labels are read only after
the caller supplies its frozen artifact proof; the orchestrator independently
checks that proof against current files/configuration before invoking scoring.
"""
from copy import deepcopy
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re

from .workflow import load_expected_amounts, score_amounts

MAX_PARTITION_BYTES = 16_384
MAX_PREDICTION_BYTES = 16 * 1024 * 1024
_DIGEST = re.compile(r'[a-f0-9]{64}\Z')
_ID = re.compile(r'C-[A-Za-z0-9][A-Za-z0-9_.-]{0,125}\Z')
_FIELDS = {'schema_version', 'partition_id', 'classification', 'expected_corpus_count',
           'train_ids', 'test_ids', 'target', 'primary_metric', 'prior_exposure',
           'independent_holdout', 'test_description', 'tuning_method', 'model_weight_training'}
_FREEZE_FIELDS = ('code_sha256', 'configuration_sha256', 'partition_sha256', 'training_predictions_sha256')


class PartitionError(ValueError):
    """Content-free failures; never include label values or raw source errors."""


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def _digest(value):
    return hashlib.sha256(value).hexdigest()


def _read(path, limit, code):
    try:
        with Path(path).open('rb') as source:
            value = source.read(limit + 1)
        if len(value) > limit:
            raise ValueError()
        return value
    except (OSError, TypeError, ValueError):
        raise PartitionError(code) from None


def _pairs(items):
    value = {}
    for key, item in items:
        if key in value:
            raise ValueError()
        value[key] = item
    return value


def _json(value, code):
    try:
        return json.loads(value, object_pairs_hook=_pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, UnicodeError, RecursionError):
        raise PartitionError(code) from None


def _partition(value):
    try:
        if (type(value) is not dict or set(value) != _FIELDS
                or value['schema_version'] != 'wayfarer-fixed-partition-v1'
                or value['classification'] != 'fictional_benchmark'
                or type(value['expected_corpus_count']) is not int or value['expected_corpus_count'] != 30
                or value['prior_exposure'] is not True or value['independent_holdout'] is not False
                or value['model_weight_training'] is not False
                or value['tuning_method'] != 'prompt_and_extraction_pipeline'
                or value['primary_metric'] != 'exact_calculated_entitlement_cents_per_claim'
                or type(value['partition_id']) is not str
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', value['partition_id'])
                or type(value['test_description']) is not str or not 1 <= len(value['test_description']) <= 512
                or type(value['target']) is not str
                or not re.fullmatch(r'(?:0(?:\.\d{1,8})?|\.\d{1,8}|1(?:\.0{1,8})?)', value['target'])):
            raise ValueError()
        train, test = value['train_ids'], value['test_ids']
        if type(train) is not list or type(test) is not list or len(train) != 20 or len(test) != 10:
            raise ValueError()
        if (any(type(cid) is not str or not _ID.fullmatch(cid) for cid in train + test)
                or len(set(train + test)) != 30 or len(_canonical(value)) > MAX_PARTITION_BYTES):
            raise ValueError()
        return deepcopy(value)
    except (KeyError, TypeError, ValueError, RecursionError):
        raise PartitionError('INVALID_PARTITION') from None


def load_partition(path):
    return _partition(_json(_read(path, MAX_PARTITION_BYTES, 'INVALID_PARTITION'), 'INVALID_PARTITION'))


def partition_fingerprint(partition):
    return _digest(_canonical(_partition(partition)))


def _label_bytes(ids, expected):
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n'); writer.writerow(['claim_id', 'correct_sgd'])
    writer.writerows((claim_id, expected[claim_id]) for claim_id in ids)
    return stream.getvalue().encode()


def prepare_labels(data_pack, partition, output_dir):
    """Custodian-only preparation; return paths/counts/hashes, never answers."""
    partition = _partition(partition)
    expected = load_expected_amounts(data_pack)
    if set(expected) != set(partition['train_ids'] + partition['test_ids']):
        raise PartitionError('LABEL_CORPUS_MISMATCH')
    directory = Path(output_dir)
    if directory.is_symlink():
        raise PartitionError('INVALID_LABEL_OUTPUT')
    train_bytes = _label_bytes(partition['train_ids'], expected)
    test_bytes = _label_bytes(partition['test_ids'], expected)
    train_path, test_path, manifest_path = (directory / name for name in ('train-labels.csv', 'test-labels.csv', 'labels-manifest.json'))
    if any(path.exists() or path.is_symlink() for path in (train_path, test_path, manifest_path)):
        raise PartitionError('LABEL_OUTPUT_EXISTS')
    metadata = {'schema_version': 'wayfarer-partition-labels-v1', 'partition_id': partition['partition_id'],
                'classification': partition['classification'], 'partition_sha256': partition_fingerprint(partition),
                'source_labels_sha256': _digest(_canonical(expected)),
                'train_labels': str(train_path.resolve()), 'test_labels': str(test_path.resolve()),
                'train_count': 20, 'test_count': 10,
                'train_labels_sha256': _digest(train_bytes), 'test_labels_sha256': _digest(test_bytes)}
    created = []
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        for path, data in ((train_path, train_bytes), (test_path, test_bytes), (manifest_path, _canonical(metadata) + b'\n')):
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            created.append(path)
            with os.fdopen(descriptor, 'wb') as destination:
                destination.write(data); destination.flush(); os.fsync(destination.fileno())
        return metadata
    except OSError:
        for path in created:
            path.unlink(missing_ok=True)
        raise PartitionError('LABEL_WRITE_FAILED') from None


def _freeze(proof, partition):
    if (type(proof) is not dict or any(type(proof.get(key)) is not str or not _DIGEST.fullmatch(proof[key]) for key in _FREEZE_FIELDS)
            or proof['partition_sha256'] != partition_fingerprint(partition)):
        raise PartitionError('FREEZE_REQUIRED')
    # Retain only known digests, never arbitrary caller-provided configuration.
    return {key: proof[key] for key in _FREEZE_FIELDS}


def score_split(predictions, expected_csv, partition, split, *, frozen_manifest=None):
    """Score one explicit split; parent validates live artifact hashes first."""
    partition = _partition(partition)
    if split not in ('train', 'training', 'test', 'retrospective_test'):
        raise PartitionError('INVALID_SPLIT')
    testing = split in ('test', 'retrospective_test')
    proof = _freeze(frozen_manifest, partition) if testing else None
    # Freeze validation deliberately precedes every test-label/prediction read.
    file_bytes = None
    if isinstance(predictions, (str, Path)):
        file_bytes = _read(predictions, MAX_PREDICTION_BYTES, 'INVALID_PREDICTIONS')
        predictions = _json(file_bytes, 'INVALID_PREDICTIONS')
    if isinstance(predictions, dict):
        predictions = predictions.get('claims')
    expected = load_expected_amounts(expected_csv)
    ids = partition['test_ids' if testing else 'train_ids']
    if set(expected) != set(ids):
        raise PartitionError('LABEL_PARTITION_MISMATCH')
    report = score_amounts(predictions, expected, target=partition['target'])
    report['schemaVersion'] = 'wayfarer-partition-evaluation-v1'
    report['dataset'].update(split='retrospective_test' if testing else 'training',
        partition_id=partition['partition_id'], prior_exposure=True, independentHoldout=False,
        productionQualified=False, tuningMethod=partition['tuning_method'], modelWeightTraining=False)
    report['fingerprints']['partitionSha256'] = partition_fingerprint(partition)
    if file_bytes is not None:
        report['fingerprints'].update(predictionsSha256=_digest(file_bytes), predictionHashScope='exact frozen input file bytes')
    if proof is not None:
        report['freeze'] = proof
        report['fingerprints']['freezeSha256'] = _digest(_canonical(proof))
    count = len(ids)
    report['limitations'] = [
        'All source claims were previously development-evaluated; this partition is retrospective, not an independent unseen holdout.',
        f'With {count} claims, one claim changes observed accuracy by {100 / count:g} percentage points; meeting the observed target does not establish 99% population reliability.',
        'Claims may be related; the records do not establish independent population reliability.',
        'Missing, failed, abstaining and duplicate expected claims remain wrong in the full expected-claim denominator; extras are reported separately.',
        'The labels score exact calculated entitlement only, not field extraction accuracy, citation correctness or recall.',
        'Prompt/pipeline tuning is not model-weight training. The caller validates frozen code/configuration/training artifacts before test scoring.',
    ]
    return report
