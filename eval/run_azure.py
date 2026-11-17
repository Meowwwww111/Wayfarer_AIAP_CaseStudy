"""Explicit live synthetic development baseline. Never reads raw/client archives."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from eval.prose_cases import build_prose_cases
from eval.run import evaluate
from poc.wayfarer_ai.__main__ import azure_request_bundle
from poc.wayfarer_ai.azure_pipeline import process_azure_bundle
from poc.wayfarer_ai.azure_provider import AzureConfig, AzureProvider
from poc.wayfarer_ai.pipeline import process_bundle


def prepare_cases():
    cases = build_prose_cases()
    for case in cases:
        case['bundle'] = azure_request_bundle(case['bundle'], allow_unpriced=True, max_output_tokens=2000)
        case['bundle']['request']['limits'].update(maxAttempts=1, timeoutSeconds=30.0, maxInputTokens=20000)
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Authorize live configured provider calls on synthetic cases')
    parser.add_argument('--allow-unpriced', action='store_true', help='Accept unverified dollar cost; retain attempt/time/token bounds')
    parser.add_argument('--output-dir', type=Path, default=Path('eval/results/azure-live-baseline'))
    parser.add_argument('--wire-format', choices=['full-citations-v1', 'citation-handles-v1'], default='citation-handles-v1')
    args = parser.parse_args()
    if not args.live or not args.allow_unpriced:
        parser.error('--live and --allow-unpriced are required; default makes no calls')
    if args.output_dir.exists():
        parser.error('Output directory already exists; choose a new path to avoid accidental paid repeats')
    cases = prepare_cases()
    config = AzureConfig.from_env()
    source_paths = sorted([*Path('poc/wayfarer_ai').glob('*.py'), *Path('eval').rglob('*.py'), *Path('poc/prompts').glob('*.txt'), Path('poc/requirements.lock')])
    source_hashes = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths if '__pycache__' not in p.parts}
    args.output_dir.mkdir(parents=True)
    started = datetime.now(timezone.utc).isoformat()
    args.output_dir.joinpath('input-cases.json').write_text(json.dumps({'classification': 'synthetic', 'split': 'development', 'sourceVariant': 'synthetic-prose-v1', 'cases': cases}, indent=2) + '\n')
    responses, diagnostics = {}, {}

    def processor(bundle):
        case_id = next(c['caseId'] for c in cases if c['bundle']['request']['claimId'] == bundle['request']['claimId'])
        provider = AzureProvider(config, allow_external=True, allow_unpriced=True,
                                 citation_handles=args.wire_format == 'citation-handles-v1')
        result = process_azure_bundle(bundle, provider)
        responses[case_id] = result
        diagnostics[case_id] = provider.diagnostics()
        args.output_dir.joinpath(case_id + '-response.json').write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps({'caseId': case_id, 'outcome': result['outcome'], 'errorCode': result.get('error', {}).get('code'),
                          'inputTokens': result['usage']['modelInputTokens'], 'outputTokens': result['usage']['modelOutputTokens'],
                          'statusCode': provider.diagnostics()['statusCode']}), flush=True)
        return result

    live = evaluate(cases, processor=processor, mode='azure')
    live.update(startedAtUtc=started, sourceVariant='synthetic-prose-v1', runPolicy={'maxAttemptsPerCase': 1, 'noRetries': True, 'maxOutputTokens': 2000, 'usdCap': None},
                providerConfigurationFingerprint=hashlib.sha256((config.endpoint + '|' + config.chatDeployment).encode()).hexdigest(), diagnostics=diagnostics)
    live['wireFormat'] = args.wire_format
    live['sourceSha256'] = source_hashes
    args.output_dir.joinpath('live-report.json').write_text(json.dumps(live, indent=2) + '\n')
    parser_cases = deepcopy(cases)
    for case in parser_cases:
        request = case['bundle']['request']
        request.update(schemaVersion='1.0', promptVersion='fixture-prompt-v1', configurationVersion='local-fixture-v1')
        request.pop('spendPolicy', None)
        request['limits']['maxCostUsd'] = '0'
    baseline = evaluate(parser_cases, processor=process_bundle)
    baseline['measurementKind'] = 'Zero-call labelled-line parser applied to the SAME synthetic prose cases; no model'
    baseline['sourceVariant'] = 'synthetic-prose-v1'
    args.output_dir.joinpath('parser-report.json').write_text(json.dumps(baseline, indent=2) + '\n')
    comparison = {
        'data': 'Six exposed development cases, synthetic prose v1; no holdout/client qualification',
        'parser': {'correctFacts': baseline['metrics']['extraction']['correctFacts'], 'expectedFacts': baseline['metrics']['extraction']['expectedFacts'], 'externalCalls': 0},
        'azure': {'correctFacts': live['metrics']['extraction']['correctFacts'], 'expectedFacts': live['metrics']['extraction']['expectedFacts'], 'failedCases': live['metrics']['failedCases'], 'calls': live['cost']['externalCalls'], 'modelTokenUsage': live['cost']['modelTokenUsage']},
        'cost': 'Azure USD price unverified; no cheapest-model claim. Parser has zero provider calls; embeddings, vector store and retries unused.',
        'limitations': ['Small visible development sample, one run per case.', 'Literal citation support is not semantic or monetary validation.', 'Configured deployment only; no comparison with other priced deployments.', 'Required approved client-data/Finance evaluation and Person 2 integration remain incomplete.'],
    }
    args.output_dir.joinpath('comparison.json').write_text(json.dumps(comparison, indent=2) + '\n')
    print(json.dumps(comparison), flush=True)
    return 0 if live['metrics']['failedCases'] == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
