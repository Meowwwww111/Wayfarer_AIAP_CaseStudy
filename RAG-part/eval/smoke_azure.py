"""End-to-end Azure adapter smoke through MockTransport; zero live requests."""
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import httpx

from poc.wayfarer_ai.azure_provider import AzureConfig, AzureProvider
from poc.wayfarer_ai.azure_pipeline import process_azure_bundle, validate_azure_candidate
from poc.wayfarer_ai.contracts import validate_bundle
from poc.wayfarer_ai.evidence import EvidenceBroker


def run_smoke():
    bundle = json.loads(Path('eval/fixtures/azure-narrative.json').read_text())
    bundle['request']['limits']['maxCostUsd'] = '0.25'  # simulated reservation only
    ref = bundle['request']['evidenceRefs'][0]
    citation = {key: ref[key] for key in ['evidenceId', 'version', 'digest']}
    citation.update(page=1, section='details', anchor='details-1')
    # Independent canned model reply for TRANSPORT testing; no model measured.
    expected = [('scheduledDeparture', '2026-11-10T23:55:00+08:00'),
                ('actualDeparture', '2026-11-11T00:40:00+08:00'), ('timeZone', 'Asia/Singapore')]
    facts = [{'field': field, 'value': value, 'citations': [citation]} for field, value in expected]
    seen = []

    def handler(request):
        payload = json.loads(request.content)
        seen.append({'method': request.method, 'schemaStrict': payload['response_format']['json_schema']['strict'],
                     'noTools': 'tools' not in payload, 'storeFalse': payload['store'] is False,
                     'outputCap': payload['max_completion_tokens']})
        return httpx.Response(200, json={
            'choices': [{'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': json.dumps({'facts': facts})}}],
            'usage': {'prompt_tokens': 300, 'completion_tokens': 200, 'total_tokens': 500},
        })
    config = AzureConfig('https://gateway.example.test/v1', 'SYNTHETIC-KEY', 'synthetic-chat',
                         Decimal('2'), 'SYNTHETIC-PRICING-v1')
    result = process_azure_bundle(bundle, AzureProvider(config, allow_external=True, transport=httpx.MockTransport(handler)))
    admitted = validate_bundle(bundle)
    candidate = validate_azure_candidate(result, admitted.request, EvidenceBroker(admitted))
    checks = {'singleMockPost': len(seen) == 1 and seen[0]['method'] == 'POST',
              'strictSchema': seen[0]['schemaStrict'], 'noTools': seen[0]['noTools'],
              'storeFalse': seen[0]['storeFalse'], 'completionCap': seen[0]['outputCap'] == 1200,
              'version1_1': candidate.schemaVersion == '1.1',
              'separateFlightTimes': {(f.field, f.value) for f in candidate.facts} == set(expected),
              'allUnverified': all(f.status == 'unverified' for f in candidate.facts)}
    return {'measurementKind': 'OFFLINE HTTP mock; canned response, no model extraction measured',
            'actualProviderCalls': 0, 'mockTransportRequests': len(seen), 'checks': checks,
            'passed': all(checks.values()), 'observedOutcome': candidate.outcome,
            'simulatedUsage': candidate.usage.model_dump(mode='json'),
            'liveAzureStatus': 'not run', 'clientDataStatus': 'not opened/not run'}


if __name__ == '__main__':
    result = run_smoke()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['passed'] else 1)
