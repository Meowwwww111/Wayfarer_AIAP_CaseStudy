"""Train-only development, immutable freeze and one retrospective test pass.

Inference never opens label files. The evaluator-only preparation step separates
labels, and score runs after prediction bytes have been committed. This cannot
undo the original corpus's earlier development exposure.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter

from .claim_partition import load_partition, partition_fingerprint, prepare_labels, score_split
from poc.wayfarer_workflow.pack import DEFAULT_PACK, load_pack
from poc.wayfarer_workflow.runner import build_batch
from poc.wayfarer_workflow.store import canonical, fingerprint

ROOT = Path(__file__).resolve().parents[1]
PARTITION = ROOT / 'eval/partitions/wayfarer-20-10-v1.json'
# Only this audited corpus has established complete correction families for the
# fixed split. A new archive requires a new family audit, not an inferred parent
# from an arbitrary subset of PDFs. The second digest is the identical raw inner
# source ZIP shared by the two portable role bundles.
AUDITED_SOURCE_SHA256 = frozenset({
    '6912321469016d098c931b77fafae3069cf352ff36acf7846f06e574b2b9dbf5',
    '26667c6c66845acf12099baf960e6447309c2bc25bb0614f93cdf7e6c0a76b41',
})
AUDITED_LABEL_FREE_SOURCE_SHA256 = 'b62703bb595b65fde0042aafbe921d8cfe66ccb6ed50b976ee96c871a9a22718'


def _now():
    return datetime.now(timezone.utc).isoformat()


def _sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1_048_576), b''):
            digest.update(block)
    return digest.hexdigest()


def _read(path):
    with Path(path).open('rb') as stream:
        raw = stream.read(16 * 1024 * 1024 + 1)
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError('ARTIFACT_TOO_LARGE')
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError('INVALID_ARTIFACT')
            value[key] = item
        return value
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('INVALID_ARTIFACT')))


def _write(path, value):
    """Create only; historical inference, labels, freezes and reports are immutable."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n')
        stream.flush()
        os.fsync(stream.fileno())


def code_state():
    workflow = sorted((ROOT / 'poc/wayfarer_workflow').glob('*.py'))
    files = sorted(set(workflow + [ROOT / name for name in (
        'poc/wayfarer_ai/azure_provider.py', 'poc/wayfarer_ai/contracts.py',
        'poc/prompts/azure-extraction-v1.txt', 'eval/workflow.py',
        'eval/claim_partition.py', 'eval/workflow_split.py')]))
    digests = {str(path.relative_to(ROOT)): _sha(path) for path in files}
    return {'code_sha256': hashlib.sha256(b''.join(path.read_bytes() for path in workflow)).hexdigest(),
            'pipeline_sha256': fingerprint(digests), 'files': digests}


def _extractor(kind, allow_external=False, allow_unpriced=False):
    if kind == 'deterministic':
        return None
    if not allow_external or not allow_unpriced:
        raise ValueError('AZURE_REQUIRES_EXPLICIT_EXTERNAL_AND_UNPRICED_FLAGS')
    from poc.wayfarer_ai.azure_provider import AzureConfig
    from poc.wayfarer_workflow.azure import AzureWorkflowExtractor
    return AzureWorkflowExtractor(AzureConfig.from_env(), allow_external=True, allow_unpriced=True)


def _configuration(extractor, code):
    return extractor.configuration_fingerprint if extractor else fingerprint({'extractor': 'deterministic-pdf-v1', 'code_sha256': code['code_sha256']})


def prepare_run(output, data_pack, partition_path=PARTITION):
    output = Path(output)
    partition = load_partition(partition_path)
    if (output / 'preparation.json').exists() or (output / 'freeze.json').exists():
        raise ValueError('RUN_ALREADY_PREPARED')
    container_digest = _sha(data_pack)
    if container_digest not in AUDITED_SOURCE_SHA256:
        raise ValueError('SOURCE_NOT_AUDITED')
    if partition_fingerprint(partition) != partition_fingerprint(load_partition(PARTITION)):
        raise ValueError('PARTITION_CHANGED')
    labels = prepare_labels(data_pack, partition, output / 'labels')
    _write(output / 'partition.json', partition)
    preparation = {'schema_version': 'wayfarer-split-run-v1', 'prepared_at': _now(),
        'data_pack': str(Path(data_pack).resolve()), 'source_container_sha256': container_digest,
        'partition_sha256': partition_fingerprint(partition), 'labels': labels,
        'train_labels_sha256': _sha(output / 'labels/train-labels.csv'),
        'test_labels_sha256': _sha(output / 'labels/test-labels.csv'),
        'prior_exposure': True, 'independent_holdout': False, 'model_weight_training': False}
    _write(output / 'preparation.json', preparation)
    return {'prepared': True, 'train_claims': len(partition['train_ids']), 'test_claims': len(partition['test_ids']),
            'partition_sha256': preparation['partition_sha256'], 'prior_exposure': True}


def _prepared(output):
    output = Path(output)
    preparation = _read(output / 'preparation.json')
    partition = load_partition(output / 'partition.json')
    if partition_fingerprint(partition) != preparation['partition_sha256']:
        raise ValueError('PARTITION_CHANGED')
    if partition_fingerprint(partition) != partition_fingerprint(load_partition(PARTITION)):
        raise ValueError('PARTITION_CHANGED')
    if _sha(preparation['data_pack']) != preparation['source_container_sha256']:
        raise ValueError('SOURCE_CHANGED')
    if preparation['source_container_sha256'] not in AUDITED_SOURCE_SHA256:
        raise ValueError('SOURCE_NOT_AUDITED')
    return preparation, partition


def validate_freeze(output, *, configuration_sha256=None):
    output = Path(output)
    preparation, partition = _prepared(output)
    frozen = _read(output / 'freeze.json')
    code = code_state()
    expected = {'code_sha256': code['code_sha256'], 'pipeline_sha256': code['pipeline_sha256'],
        'partition_sha256': partition_fingerprint(partition),
        'training_predictions_sha256': _sha(output / 'train/predictions.json'),
        'training_report_sha256': _sha(output / 'reports/train.json'),
        'training_runtime_sha256': _sha(output / 'train/runtime.json'),
        'train_labels_sha256': _sha(output / 'labels/train-labels.csv'),
        'test_labels_sha256': _sha(output / 'labels/test-labels.csv'),
        'source_container_sha256': preparation['source_container_sha256']}
    if configuration_sha256 is not None:
        expected['configuration_sha256'] = configuration_sha256
    if any(frozen.get(key) != value for key, value in expected.items()):
        raise ValueError('FROZEN_CONFIGURATION_CHANGED')
    if frozen.get('partition') != partition or frozen.get('files') != code['files']:
        raise ValueError('FROZEN_CONFIGURATION_CHANGED')
    training_runtime = _read(output / 'train/runtime.json')
    if frozen.get('configuration_sha256') != training_runtime.get('configuration_sha256'):
        raise ValueError('FROZEN_CONFIGURATION_CHANGED')
    return frozen


def _prediction_artifact(output, split, partition, *, frozen=None):
    """Bind a score to the committed inference bytes before opening answers."""
    path = Path(output) / split / 'predictions.json'
    batch, runtime = _read(path), _read(Path(output) / split / 'runtime.json')
    code = code_state()
    if runtime.get('code_sha256') != code['code_sha256'] or runtime.get('pipeline_sha256') != code['pipeline_sha256']:
        raise ValueError('PIPELINE_CHANGED_SINCE_INFERENCE')
    if runtime.get('predictions_sha256') != _sha(path):
        raise ValueError('PREDICTIONS_CHANGED')
    if (batch.get('code_sha256') != runtime['code_sha256'] or batch.get('source_sha256') != runtime.get('source_sha256')
            or batch.get('usage') != runtime.get('usage') or batch.get('expected_labels_used') is not False):
        raise ValueError('INFERENCE_ARTIFACT_MISMATCH')
    marker = _read(Path(output) / split / 'started.json')
    if (marker.get('split') != split or any(marker.get(key) != runtime.get(key) for key in
            ('code_sha256', 'pipeline_sha256', 'configuration_sha256'))):
        raise ValueError('INFERENCE_CONFIGURATION_MISMATCH')
    batch_configuration = batch.get('provider_configuration_sha256')
    if batch_configuration is None:
        if batch.get('extractor') != 'deterministic-pdf-v1':
            raise ValueError('INFERENCE_CONFIGURATION_MISMATCH')
        batch_configuration = _configuration(None, code)
    if batch_configuration != runtime.get('configuration_sha256'):
        raise ValueError('INFERENCE_CONFIGURATION_MISMATCH')
    required = set(partition[split + '_ids'])
    for rows in (batch.get('inputs'), batch.get('claims')):
        if not isinstance(rows, list) or len(rows) != len(required) or {row.get('claim_id') for row in rows} != required:
            raise ValueError('SPLIT_COVERAGE_MISMATCH')
    if set(runtime.get('claim_ids', [])) != required or len(runtime['claim_ids']) != len(required):
        raise ValueError('SPLIT_COVERAGE_MISMATCH')
    if frozen is not None:
        if (runtime.get('configuration_sha256') != frozen['configuration_sha256']
                or marker.get('configuration_sha256') != frozen['configuration_sha256']
                or marker.get('freeze_sha256') != _sha(Path(output) / 'freeze.json')):
            raise ValueError('FROZEN_CONFIGURATION_CHANGED')
    return batch, runtime


def _report_binding(output, split, report, runtime, partition):
    fingerprints = report.get('fingerprints', {})
    required = {'predictionsSha256': _sha(Path(output) / split / 'predictions.json'),
        'partitionSha256': partition_fingerprint(partition), 'codeSha256': runtime['code_sha256'],
        'configurationSha256': runtime['configuration_sha256'], 'pipelineSha256': runtime['pipeline_sha256']}
    if any(fingerprints.get(key) != value for key, value in required.items()):
        raise ValueError('REPORT_ARTIFACT_MISMATCH')


def infer(output, split, *, kind='azure', allow_external=False, allow_unpriced=False):
    output = Path(output)
    preparation, partition = _prepared(output)
    if split not in ('train', 'test'):
        raise ValueError('INVALID_SPLIT')
    if (output / split / 'predictions.json').exists() or (output / split / 'started.json').exists():
        raise ValueError('SPLIT_ALREADY_ATTEMPTED')
    if split == 'train' and (output / 'freeze.json').exists():
        raise ValueError('TRAINING_ALREADY_FROZEN')
    code = code_state()
    extractor = _extractor(kind, allow_external, allow_unpriced)
    configuration = _configuration(extractor, code)
    frozen = validate_freeze(output, configuration_sha256=configuration) if split == 'test' else None
    # Commit the attempt marker before reading this split's evidence. There is
    # no automatic repeated test pass or silent retry after an unknown outcome.
    _write(output / split / 'started.json', {'started_at': _now(), 'split': split,
        'configuration_sha256': configuration, **code, 'freeze_sha256': _sha(output / 'freeze.json') if frozen else None})
    pack = load_pack(preparation['data_pack'], claim_ids=partition[split + '_ids'])
    if {c['claim_id'] for c in pack['claims']} != set(partition[split + '_ids']):
        raise ValueError('SPLIT_COVERAGE_MISMATCH')
    started, per_claim = perf_counter(), []
    if extractor is not None:
        class RecordedExtractor:
            version = extractor.version
            configuration_fingerprint = extractor.configuration_fingerprint
            @property
            def usage(self):
                return extractor.usage
            def extract(self, claim):
                begin = perf_counter()
                before = extractor.usage
                value = extractor.extract(claim)
                after = extractor.usage
                timing = {'claim_id': claim['claim_id'], 'elapsed_ms': round((perf_counter() - begin) * 1000, 3),
                    'external_calls': after['external_calls'] - before['external_calls'],
                    'issues': value.get('issues', [])}
                _write(output / split / 'observations' / (claim['claim_id'] + '.json'),
                       {'source_sha256': fingerprint(claim), 'configuration_sha256': configuration,
                        'observation': value, 'timing': timing, 'cumulative_usage': after})
                per_claim.append(timing)
                return value
        worker = RecordedExtractor()
    else:
        worker = None
    def progress(index, total, claim_id):
        print(json.dumps({'split': split, 'processed': index, 'total': total, 'claim_id': claim_id,
                          'external_calls': worker.usage['external_calls'] if worker else 0}), flush=True)
    batch = build_batch(pack, extractor=worker, progress=progress)
    if code_state() != code:
        raise ValueError('PIPELINE_CHANGED_DURING_INFERENCE')
    _write(output / split / 'predictions.json', batch)
    runtime = {'split': split, 'started_at': _read(output / split / 'started.json')['started_at'],
        'completed_at': _now(), 'elapsed_ms': round((perf_counter() - started) * 1000, 3),
        'configuration_sha256': configuration, **code, 'usage': batch['usage'], 'per_claim': per_claim,
        'labels_loaded': False, 'source_sha256': pack['metadata']['source_sha256'],
        'predictions_sha256': _sha(output / split / 'predictions.json'),
        'claim_ids': [c['claim_id'] for c in pack['claims']], 'model_weight_training': False}
    _write(output / split / 'runtime.json', runtime)
    return {'split': split, 'claims': len(batch['claims']), 'usage': batch['usage'], 'elapsed_ms': runtime['elapsed_ms']}


def score(output, split):
    output = Path(output)
    preparation, partition = _prepared(output)
    if split not in ('train', 'test'):
        raise ValueError('INVALID_SPLIT')
    frozen = validate_freeze(output) if split == 'test' else None
    if split == 'train' and (output / 'freeze.json').exists():
        raise ValueError('TRAINING_ALREADY_FROZEN')
    predictions_path = output / split / 'predictions.json'
    predictions, runtime = _prediction_artifact(output, split, partition, frozen=frozen)
    labels_path = output / 'labels' / (split + '-labels.csv')
    if _sha(labels_path) != preparation[split + '_labels_sha256']:
        raise ValueError('LABELS_CHANGED')
    report = score_split(predictions['claims'], labels_path, partition, split, frozen_manifest=frozen)
    report['fingerprints'].update(predictionsSha256=_sha(predictions_path),
        predictionHashScope='exact frozen prediction file bytes', codeSha256=runtime['code_sha256'],
        configurationSha256=runtime['configuration_sha256'], pipelineSha256=runtime['pipeline_sha256'])
    report['execution'] = {'usage': runtime['usage'], 'elapsed_ms': runtime['elapsed_ms'],
                           'labelsUsedForInference': False, 'weightTrainingPerformed': False}
    if frozen is not None:
        report['fingerprints']['fullFreezeFileSha256'] = _sha(output / 'freeze.json')
    _write(output / 'reports' / (split + '.json'), report)
    return {'split': split, **report['metrics']}


def freeze(output):
    output = Path(output)
    preparation, partition = _prepared(output)
    if (output / 'test/started.json').exists():
        raise ValueError('TEST_ALREADY_STARTED')
    training = _read(output / 'reports/train.json')
    predictions, runtime = _prediction_artifact(output, 'train', partition)
    code = code_state()
    if runtime['code_sha256'] != code['code_sha256'] or runtime['pipeline_sha256'] != code['pipeline_sha256']:
        raise ValueError('PIPELINE_CHANGED_SINCE_TRAINING')
    if training['metrics']['observedTargetMet'] is not True:
        raise ValueError('TRAINING_TARGET_NOT_MET')
    _report_binding(output, 'train', training, runtime, partition)
    # Rechecking training labels is allowed; held-out answers remain unopened.
    labels_path = output / 'labels/train-labels.csv'
    if _sha(labels_path) != preparation['train_labels_sha256']:
        raise ValueError('LABELS_CHANGED')
    rescored = score_split(predictions['claims'], labels_path, partition, 'train')
    if training['metrics'] != rescored['metrics'] or training['cases'] != rescored['cases']:
        raise ValueError('TRAINING_REPORT_CHANGED')
    frozen = {'schema_version': 'wayfarer-train-test-freeze-v1', 'frozen_at': _now(), **code,
        'configuration_sha256': runtime['configuration_sha256'], 'extractor': _read(output / 'train/predictions.json')['extractor'],
        'partition_sha256': partition_fingerprint(partition), 'partition': partition,
        'training_predictions_sha256': _sha(output / 'train/predictions.json'),
        'training_runtime_sha256': _sha(output / 'train/runtime.json'),
        'training_report_sha256': _sha(output / 'reports/train.json'),
        'train_labels_sha256': _sha(output / 'labels/train-labels.csv'),
        'test_labels_sha256': _sha(output / 'labels/test-labels.csv'),
        'source_container_sha256': preparation['source_container_sha256'],
        'source_sha256': AUDITED_LABEL_FREE_SOURCE_SHA256,
        'training_correct': training['metrics']['correctCount'], 'training_total': training['metrics']['totalExpected'],
        'model_weight_training': False, 'prior_exposure': True, 'independent_holdout': False,
        'test_runs_permitted': 1}
    _write(output / 'freeze.json', frozen)
    validate_freeze(output)
    return {'frozen': True, 'freeze_sha256': _sha(output / 'freeze.json'),
            'training_correct': frozen['training_correct'], 'training_total': frozen['training_total']}


def combine(output):
    """Reconcile the two label-free artifacts for independent full-pack admission."""
    output = Path(output)
    frozen = validate_freeze(output)
    preparation, partition = _prepared(output)
    reports = {split: _read(output / 'reports' / (split + '.json')) for split in ('train', 'test')}
    batches = {split: _read(output / split / 'predictions.json') for split in ('train', 'test')}
    runtime = {split: _read(output / split / 'runtime.json') for split in ('train', 'test')}
    for split in ('train', 'test'):
        batches[split], runtime[split] = _prediction_artifact(output, split, partition, frozen=frozen if split == 'test' else None)
        _report_binding(output, split, reports[split], runtime[split], partition)
        if runtime[split]['configuration_sha256'] != frozen['configuration_sha256']:
            raise ValueError('FROZEN_CONFIGURATION_CHANGED')
    pack = load_pack(preparation['data_pack'])
    by_id = {c['claim_id']: c for batch in batches.values() for c in batch['inputs']}
    if set(by_id) != set(partition['train_ids']) | set(partition['test_ids']):
        raise ValueError('SPLIT_COVERAGE_MISMATCH')
    batch = build_batch(pack)
    batch.update(run_id='azure-split-' + batch['source_sha256'][:16], extractor=frozen['extractor'],
                 inputs=[deepcopy(by_id[c['claim_id']]) for c in pack['claims']],
                 provider_configuration_sha256=frozen['configuration_sha256'])
    from poc.wayfarer_workflow.rules import calculate_batch
    batch['claims'] = calculate_batch(batch['inputs'], batch['policy'])
    prior_results = {c['claim_id']: c for item in batches.values() for c in item['claims']}
    if any(canonical(c) != canonical(prior_results[c['claim_id']]) for c in batch['claims']):
        raise ValueError('FULL_RECONCILIATION_CHANGED')
    keys = set().union(*(b['usage'] for b in batches.values()))
    batch['usage'] = {key: sum(b['usage'].get(key, 0) for b in batches.values())
        if all(type(b['usage'].get(key)) is int for b in batches.values()) else None for key in keys}
    # These are source-checked predictions, never rewritten from expected labels.
    from poc.wayfarer_workflow.authority import PackAuthority
    admitted = PackAuthority(pack).admit(batch)
    _write(output / 'combined/predictions.json', admitted)
    return {'combined_claims': len(admitted['claims']), 'run_id': admitted['run_id'], 'usage': admitted['usage']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare', 'infer', 'score', 'freeze', 'combine'])
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--data-pack', type=Path, default=DEFAULT_PACK)
    parser.add_argument('--partition', type=Path, default=PARTITION)
    parser.add_argument('--split', choices=['train', 'test'])
    parser.add_argument('--extractor', choices=['azure', 'deterministic'], default='azure')
    parser.add_argument('--allow-external', action='store_true')
    parser.add_argument('--allow-unpriced', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.command == 'prepare':
            result = prepare_run(args.output, args.data_pack, args.partition)
        elif args.command == 'infer':
            result = infer(args.output, args.split, kind=args.extractor, allow_external=args.allow_external, allow_unpriced=args.allow_unpriced)
        elif args.command == 'score':
            result = score(args.output, args.split)
        elif args.command == 'freeze':
            result = freeze(args.output)
        else:
            result = combine(args.output)
        print(json.dumps(result, allow_nan=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        code = str(error)
        import re
        print(json.dumps({'error': code if re.fullmatch('[A-Z][A-Z0-9_]{1,80}', code) else 'SPLIT_OPERATION_FAILED'}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
