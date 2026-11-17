"""Local mock-HTTP regressions; this suite never loads the workspace .env."""
import asyncio
from dataclasses import FrozenInstanceError
from decimal import Decimal, localcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
import warnings
from unittest.mock import patch

import httpx

from poc.wayfarer_ai.azure_provider import (
    AzureConfig, AzureProvider, AzureReply, AzureRetryableError,
    MAX_RESPONSE_BYTES, SYSTEM_PROMPT, build_payload, reserve_attempt,
)
from poc.wayfarer_ai.contracts import Citation
from poc.wayfarer_ai.errors import BoundaryError
from poc.wayfarer_ai.evidence import Passage


def config(endpoint='https://resource.openai.azure.com', **overrides):
    values = dict(endpoint=endpoint, apiKey='mock-key-only', chatDeployment='chat-test',
                  tokenPriceCeilingUsdPerMillion=Decimal('8'), pricingReference='rate-card-v1')
    values.update(overrides)
    return AzureConfig(**values)


def request():
    return SimpleNamespace(allowedFields=['leaderRef', 'passengerCount'],
                           limits=SimpleNamespace(maxCostUsd='2', maxInputTokens=10000, maxOutputTokens=100),
                           claimId='PRIVATE-METADATA', usage={'secret': 'PRIVATE-METADATA'})


def passages():
    return [Passage(Citation(evidenceId='evidence-1', version='v1', digest='a' * 64,
                             page=1, section='details', anchor='details-1'),
                    'leaderRef: SYNTHETIC-1\npassengerCount: 4', True)]


def response(**updates):
    result = {'choices': [{'index': 0, 'finish_reason': 'stop',
                          'message': {'role': 'assistant', 'content': '{"facts":[]}', 'refusal': None}}],
              'usage': {'prompt_tokens': 200, 'completion_tokens': 20, 'total_tokens': 220,
                        'prompt_tokens_details': {'cached_tokens': 10, 'cache_write_tokens': 30}}}
    result.update(updates)
    return result


class AzureConfigTests(unittest.TestCase):
    def test_env_file_is_literal_allowlisted_and_environment_wins(self):
        with TemporaryDirectory() as directory:
            env_file = Path(directory) / 'credentials.txt'
            sentinel = Path(directory) / 'must-not-exist'
            content = ("# sample settings\n"
                       "AZURE_OPENAI_ENDPOINT=https://gateway.example.test/v1\n"
                       "export AZURE_OPENAI_API_KEY='literal-${NOT_EXPANDED}'\n"
                       "AZURE_OPENAI_DEPLOYMENT=chat-file\n"
                       "WAYFARER_AZURE_TOKEN_PRICE_CEILING_PER_M=8.50 # comment\n"
                       "WAYFARER_AZURE_PRICING_REFERENCE=rate-card-v1\n"
                       f"UNRELATED=$(touch {sentinel})\n"
                       "AZURE_OPENAI_EMBEDDING_DEPLOYMENT=embedding-only\n")
            env_file.write_text(content)
            parsed = AzureConfig.from_env(env_file, {'AZURE_OPENAI_MODEL': 'chat-environment'})
            self.assertEqual(parsed.chatDeployment, 'chat-environment')
            self.assertEqual(parsed.apiKey, 'literal-${NOT_EXPANDED}')
            self.assertEqual(parsed.tokenPriceCeilingUsdPerMillion, Decimal('8.50'))
            self.assertFalse(sentinel.exists())
            self.assertEqual(env_file.read_text(), content)

    def test_missing_chat_configuration_never_uses_embeddings(self):
        env = {'AZURE_OPENAI_ENDPOINT': 'https://gateway.example.test/v1',
               'AZURE_OPENAI_API_KEY': 'mock-key-only',
               'AZURE_OPENAI_EMBEDDING_DEPLOYMENT': 'embedding-only'}
        with self.assertRaises(BoundaryError) as caught:
            AzureConfig.from_env(None, env)
        self.assertEqual(caught.exception.code, 'PROVIDER_DISABLED')

    def test_os_environment_precedence_and_missing_optional_file(self):
        env = {'AZURE_OPENAI_ENDPOINT': 'https://gateway.example.test/v1',
               'AZURE_OPENAI_API_KEY': 'mock-key-only', 'AZURE_OPENAI_MODEL': 'chat-test'}
        with TemporaryDirectory() as directory, patch.dict('os.environ', env, clear=True):
            parsed = AzureConfig.from_env(Path(directory) / 'absent')
        self.assertIsNone(parsed.tokenPriceCeilingUsdPerMillion)
        self.assertEqual(parsed.chatDeployment, 'chat-test')

    def test_config_is_frozen_and_diagnostics_do_not_expose_values(self):
        parsed = config()
        with self.assertRaises(FrozenInstanceError):
            parsed.apiKey = 'changed'
        diagnostics = repr(parsed) + json.dumps(parsed.as_dict())
        for value in (parsed.endpoint, parsed.apiKey, parsed.chatDeployment, parsed.pricingReference):
            self.assertNotIn(value, diagnostics)
        self.assertEqual(parsed.as_dict(), {'configured': True, 'hasTokenPriceCeiling': True,
                                            'hasPricingReference': True})

    def test_route_and_auth_selection(self):
        for endpoint, expected, header in [
            ('https://resource.openai.azure.com', 'https://resource.openai.azure.com/openai/v1/chat/completions', 'api-key'),
            ('https://resource.services.ai.azure.com/openai/v1/', 'https://resource.services.ai.azure.com/openai/v1/chat/completions', 'api-key'),
            ('https://resource.cognitiveservices.azure.com/openai/v1', 'https://resource.cognitiveservices.azure.com/openai/v1/chat/completions', 'api-key'),
            ('https://gateway.example.test/v1', 'https://gateway.example.test/v1/chat/completions', 'Authorization'),
            ('https://gateway.example.test/v1/chat/completions', 'https://gateway.example.test/v1/chat/completions', 'Authorization'),
        ]:
            with self.subTest(endpoint=endpoint):
                parsed = config(endpoint)
                self.assertEqual(parsed.chat_url, expected)
                self.assertEqual(parsed.auth_header_name, header)

    def test_unsafe_or_ambiguous_endpoints_fail_safely(self):
        endpoints = ['http://gateway.example.test/v1', 'https://user:password@gateway.example.test/v1',
                     'https://gateway.example.test/v1?secret=value', 'https://gateway.example.test/v1#secret',
                     'https://gateway.example.test/v1?', 'https://gateway.example.test/v1#',
                     'https://localhost/v1', 'https://127.0.0.1/v1', 'https://127.1/v1',
                     'https://[::1]/v1', 'https://10.0.0.1/v1', 'https://gateway.local/v1',
                     'https://gateway.example.test:bad/v1', 'https://gateway.example.test:65536/v1',
                     'https://gateway.example.test', 'https://gateway.example.test/embeddings',
                     'https://gateway.example.test/v1/../v1', 'https://gateway.example.test/%76%31',
                     'https://gateway.example.test//v1', 'https://bad_host.example.test/v1',
                     'https://gateway.example.test\\@other.example.test/v1']
        for endpoint in endpoints:
            with self.subTest(endpoint=endpoint), self.assertRaises(BoundaryError) as caught:
                config(endpoint)
            self.assertEqual(caught.exception.code, 'PROVIDER_DISABLED')
            self.assertNotIn(endpoint, str(caught.exception))

    def test_invalid_prices_reference_and_headers_fail_safely(self):
        for overrides in ({'tokenPriceCeilingUsdPerMillion': '0'},
                          {'tokenPriceCeilingUsdPerMillion': '-1'},
                          {'tokenPriceCeilingUsdPerMillion': 'NaN'},
                          {'tokenPriceCeilingUsdPerMillion': 'Infinity'},
                          {'tokenPriceCeilingUsdPerMillion': True},
                          {'pricingReference': 'https://secret.example.test'},
                          {'apiKey': 'key\nInjected: true'}, {'chatDeployment': ''}):
            with self.subTest(overrides=overrides), self.assertRaises(BoundaryError):
                config(**overrides)


class AzureProviderTests(unittest.IsolatedAsyncioTestCase):
    async def invoke(self, body=None, *, status=200, headers=None, endpoint=None, handler=None):
        if handler is None:
            def handler(http_request):
                return httpx.Response(status, json=response() if body is None else body, headers=headers)
        provider = AzureProvider(config(endpoint) if endpoint else config(), allow_external=True,
                                 transport=httpx.MockTransport(handler))
        return await provider.complete(request(), passages(), max_output_tokens=100, timeout_seconds=2.0)

    async def test_success_wire_body_headers_and_strict_minimal_schema(self):
        seen = []
        def handler(http_request):
            seen.append(http_request)
            return httpx.Response(200, json=response())
        result = await self.invoke(handler=handler)
        self.assertEqual((result.inputTokens, result.outputTokens, result.cacheWriteTokens), (200, 20, 30))
        self.assertEqual(result.content, '{"facts":[]}')
        self.assertNotIn(result.content, repr(result))
        self.assertEqual(len(seen), 1)
        sent = seen[0]
        self.assertEqual(str(sent.url), 'https://resource.openai.azure.com/openai/v1/chat/completions')
        self.assertEqual(sent.headers['api-key'], 'mock-key-only')
        self.assertNotIn('Authorization', sent.headers)
        payload = json.loads(sent.content)
        self.assertEqual(payload['model'], 'chat-test')
        self.assertEqual(payload['max_completion_tokens'], 100)
        self.assertEqual(payload['n'], 1)
        self.assertIs(payload['stream'], False)
        self.assertIs(payload['store'], False)
        self.assertNotIn('tools', payload)
        self.assertEqual(payload['messages'][0], {'role': 'system', 'content': SYSTEM_PROMPT})
        data = json.loads(payload['messages'][1]['content'])
        self.assertEqual(data['allowedFields'], request().allowedFields)
        self.assertEqual(data['untrustedPassages'][0]['citation'], passages()[0].citation.model_dump())
        self.assertNotIn('PRIVATE-METADATA', sent.content.decode())
        self.assertNotIn('mock-key-only', sent.content.decode())
        schema = payload['response_format']['json_schema']
        self.assertTrue(schema['strict'])
        self.assertEqual(list(schema['schema']['properties']), ['facts'])
        fact = schema['schema']['properties']['facts']['items']
        self.assertEqual(list(fact['properties']), ['field', 'value', 'citations'])
        self.assertEqual(fact['properties']['field']['enum'], request().allowedFields)
        def assert_strict(node):
            if isinstance(node, dict):
                if node.get('type') == 'object':
                    self.assertIs(node['additionalProperties'], False)
                    self.assertEqual(set(node['required']), set(node['properties']))
                self.assertFalse(set(node) & {'pattern', 'minimum', 'maximum', 'maxLength', 'maxItems'})
                for value in node.values():
                    assert_strict(value)
            elif isinstance(node, list):
                for value in node:
                    assert_strict(value)
        assert_strict(schema['schema'])

    async def test_compact_wire_uses_handles_and_expands_exact_issued_citations(self):
        from poc.wayfarer_ai.azure_provider import build_compact_payload
        records = passages()
        seen = []
        def handler(http_request):
            seen.append(http_request)
            body = response()
            body['choices'][0]['message']['content'] = json.dumps({'facts': [
                {'field': 'passengerCount', 'value': 4, 'citations': ['C1', 'C1']},
                {'field': 'leaderRef', 'value': None, 'citations': []}]})
            return httpx.Response(200, json=body)
        provider = AzureProvider(config(), allow_external=True, citation_handles=True,
                                 transport=httpx.MockTransport(handler))
        self.assertEqual(provider.wire_format, 'citation-handles-v1')
        self.assertEqual(AzureProvider(config()).wire_format, 'full-citations-v1')
        expected_payload = {'model': 'chat-test', **build_compact_payload(request(), records, 100)}
        self.assertEqual(provider.request_payload(request(), records, 100), expected_payload)
        result = await provider.complete(request(), records, max_output_tokens=100, timeout_seconds=2.0)
        payload = json.loads(seen[0].content)
        self.assertNotIn(records[0].citation.digest, seen[0].content.decode())
        self.assertEqual(payload['messages'][0]['content'], SYSTEM_PROMPT)
        data = json.loads(payload['messages'][1]['content'])
        self.assertEqual(data['untrustedPassages'][0]['citation'], 'C1')
        fact_schema = payload['response_format']['json_schema']['schema']['properties']['facts']['items']
        self.assertEqual(fact_schema['properties']['citations']['items'], {'type': 'string', 'enum': ['C1']})
        expanded = json.loads(result.content)
        self.assertEqual(expanded['facts'][0]['citations'], [records[0].citation.model_dump()])
        self.assertEqual(expanded['facts'][1], {'field': 'leaderRef', 'value': None, 'citations': []})
        self.assertEqual((result.inputTokens, result.outputTokens, result.cacheWriteTokens), (200, 20, 30))

    async def test_compact_wire_rejects_unknown_handles_and_extra_authority(self):
        for fact, code in [
            ({'field': 'passengerCount', 'value': 4, 'citations': ['C999']}, 'INVALID_PROVENANCE'),
            ({'field': 'passengerCount', 'value': 4, 'citations': ['C1'], 'approved': True}, 'INVALID_SCHEMA'),
            ({'field': 'passengerCount', 'value': 4, 'citations': [{}]}, 'INVALID_PROVENANCE'),
        ]:
            def handler(http_request):
                body = response()
                body['choices'][0]['message']['content'] = json.dumps({'facts': [fact]})
                return httpx.Response(200, json=body)
            provider = AzureProvider(config(), allow_external=True, citation_handles=True,
                                     transport=httpx.MockTransport(handler))
            with self.subTest(fact=fact), self.assertRaises(BoundaryError) as caught:
                await provider.complete(request(), passages(), max_output_tokens=100, timeout_seconds=2.0)
            self.assertEqual(caught.exception.code, code)
            self.assertEqual(provider.last_usage, {'inputTokens': 200, 'outputTokens': 20, 'cacheWriteTokens': 30})
            self.assertNotIn('content', provider.last_usage)

    async def test_gateway_uses_bearer_and_the_explicit_host(self):
        def handler(http_request):
            self.assertEqual(str(http_request.url), 'https://gateway.example.test/v1/chat/completions')
            self.assertEqual(http_request.headers['Authorization'], 'Bearer mock-key-only')
            self.assertNotIn('api-key', http_request.headers)
            return httpx.Response(200, json=response())
        await self.invoke(endpoint='https://gateway.example.test/v1', handler=handler)

    async def test_all_gates_refuse_before_http_client_creation(self):
        for allow, ceiling, reference, cost, expected in [
            (False, Decimal('8'), 'rate-card-v1', '2', 'PROVIDER_DISABLED'),
            (True, None, 'rate-card-v1', '2', 'PROVIDER_DISABLED'),
            (True, Decimal('8'), None, '2', 'PROVIDER_DISABLED'),
            (True, Decimal('8'), 'rate-card-v1', '0', 'BUDGET_EXHAUSTED'),
        ]:
            configured = config(tokenPriceCeilingUsdPerMillion=ceiling, pricingReference=reference)
            provider = AzureProvider(configured, allow_external=allow)
            req = request()
            req.limits.maxCostUsd = cost
            with self.subTest(allow=allow, ceiling=ceiling, cost=cost), patch(
                    'poc.wayfarer_ai.azure_provider.httpx.AsyncClient') as client:
                with self.assertRaises(BoundaryError) as caught:
                    await provider.complete(req, passages(), max_output_tokens=100, timeout_seconds=2.0)
                self.assertEqual(caught.exception.code, expected)
                client.assert_not_called()

    async def test_direct_complete_enforces_issued_input_output_and_cost_before_http(self):
        provider = AzureProvider(config(), allow_external=True)
        payload = provider.request_payload(request(), passages(), 100)
        expected_input = len(json.dumps(payload, ensure_ascii=False).encode('utf-8')) + 1024
        expected_cost = Decimal(2 * expected_input + 100) * Decimal('8') / Decimal(1000000)
        for name, value, output in [
            ('maxInputTokens', expected_input - 1, 100),
            ('maxOutputTokens', 99, 100),
            ('maxCostUsd', format(expected_cost - Decimal('0.00000001'), 'f'), 100),
            ('maxOutputTokens', 100, True),
            ('maxOutputTokens', 100, 0),
            ('maxOutputTokens', 100, -1),
        ]:
            req = request()
            setattr(req.limits, name, value)
            with self.subTest(limit=name, value=value, output=output), patch(
                    'poc.wayfarer_ai.azure_provider.httpx.AsyncClient') as client:
                with self.assertRaises(BoundaryError) as caught:
                    await provider.complete(req, passages(), max_output_tokens=output, timeout_seconds=2.0)
                self.assertEqual(caught.exception.code, 'BUDGET_EXHAUSTED')
                client.assert_not_called()

    async def test_direct_complete_accepts_exact_conservative_reservation(self):
        calls = []
        def handler(http_request):
            calls.append(http_request)
            return httpx.Response(200, json=response())
        provider = AzureProvider(config(), allow_external=True, transport=httpx.MockTransport(handler))
        req = request()
        payload = provider.request_payload(req, passages(), 100)
        input_tokens = len(json.dumps(payload, ensure_ascii=False).encode('utf-8')) + 1024
        cost = Decimal(2 * input_tokens + 100) * Decimal('8') / Decimal(1000000)
        req.limits.maxInputTokens = input_tokens
        req.limits.maxCostUsd = format(cost, 'f')
        result = await provider.complete(req, passages(), max_output_tokens=100, timeout_seconds=2.0)
        self.assertEqual(result.outputTokens, 20)
        self.assertEqual(len(calls), 1)

    async def test_citation_serialization_never_emits_raw_model_warnings(self):
        records = passages()
        records[0].citation.page = 'PRIVATE-WARNING-MARKER'
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter('always')
            build_payload(request(), records, 100)
        self.assertNotIn('PRIVATE-WARNING-MARKER', ''.join(str(warning.message) for warning in captured))

    async def test_prompt_comes_from_fixed_versioned_local_file(self):
        prompt_file = Path(__file__).resolve().parents[2] / 'poc/prompts/azure-extraction-v1.txt'
        self.assertEqual(SYSTEM_PROMPT, prompt_file.read_text(encoding='utf-8'))

    async def test_explicit_unpriced_v12_opt_in_sends_one_bounded_request(self):
        from poc.wayfarer_ai.azure_provider import input_token_reservation
        calls = []
        def handler(http_request):
            calls.append(http_request)
            return httpx.Response(200, json=response())
        provider = AzureProvider(config(tokenPriceCeilingUsdPerMillion=None, pricingReference=None),
                                 allow_external=True, allow_unpriced=True, transport=httpx.MockTransport(handler))
        req = request()
        req.schemaVersion = '1.2'
        req.spendPolicy = 'user_approved_unpriced'
        req.limits.maxCostUsd = None
        expected = len(json.dumps(provider.request_payload(req, passages(), 100), ensure_ascii=False).encode('utf-8')) + 1024
        self.assertEqual(input_token_reservation(provider.request_payload(req, passages(), 100)), expected)
        result = await provider.complete(req, passages(), max_output_tokens=100, timeout_seconds=2.0)
        self.assertEqual(result.inputTokens, 200)
        self.assertEqual(len(calls), 1)

    async def test_unpriced_opt_in_does_not_bypass_legacy_or_missing_consent(self):
        for version, policy, allow, external, cost in [
            ('1.1', 'user_approved_unpriced', True, True, None),
            ('1.2', 'user_approved_unpriced', False, True, None),
            ('1.2', 'user_approved_unpriced', True, False, None),
            ('1.2', 'other', True, True, None),
            ('1.2', 'user_approved_unpriced', True, True, '2'),
        ]:
            provider = AzureProvider(config(tokenPriceCeilingUsdPerMillion=None, pricingReference=None),
                                     allow_external=external, allow_unpriced=allow)
            req = request()
            req.schemaVersion = version
            req.spendPolicy = policy
            req.limits.maxCostUsd = cost
            with self.subTest(version=version, allow=allow, external=external, cost=cost), patch(
                    'poc.wayfarer_ai.azure_provider.httpx.AsyncClient') as client:
                with self.assertRaises(BoundaryError) as caught:
                    await provider.complete(req, passages(), max_output_tokens=100, timeout_seconds=2.0)
                self.assertEqual(caught.exception.code, 'PROVIDER_DISABLED')
                client.assert_not_called()

    async def test_unpriced_v12_still_enforces_issued_token_caps_before_http(self):
        provider = AzureProvider(config(tokenPriceCeilingUsdPerMillion=None, pricingReference=None),
                                 allow_external=True, allow_unpriced=True)
        for input_limit, output_limit in [(1, 100), (10000, 99)]:
            req = request()
            req.schemaVersion = '1.2'
            req.spendPolicy = 'user_approved_unpriced'
            req.limits.maxCostUsd = None
            req.limits.maxInputTokens = input_limit
            req.limits.maxOutputTokens = output_limit
            with self.subTest(input_limit=input_limit, output_limit=output_limit), patch(
                    'poc.wayfarer_ai.azure_provider.httpx.AsyncClient') as client:
                with self.assertRaises(BoundaryError) as caught:
                    await provider.complete(req, passages(), max_output_tokens=100, timeout_seconds=2.0)
                self.assertEqual(caught.exception.code, 'BUDGET_EXHAUSTED')
                client.assert_not_called()

    async def test_pure_wire_builder_and_unreadable_text(self):
        records = passages()
        records.append(Passage(records[0].citation, 'UNREADABLE-MARKER', False))
        payload = build_payload(request(), records, 100)
        self.assertNotIn('UNREADABLE-MARKER', json.dumps(payload))
        data = json.loads(payload['messages'][1]['content'])
        self.assertEqual(data['untrustedPassages'][1]['text'], '')
        provider = AzureProvider(config())
        self.assertEqual(provider.request_payload(request(), records, 100), {'model': 'chat-test', **payload})

    async def test_absent_usage_and_cached_reads_never_become_writes(self):
        result = await self.invoke(response(usage=None))
        self.assertEqual((result.inputTokens, result.outputTokens, result.cacheWriteTokens), (None, None, None))
        body = response()
        del body['usage']['prompt_tokens_details']['cache_write_tokens']
        result = await self.invoke(body)
        self.assertIsNone(result.cacheWriteTokens)

    async def test_empty_tool_calls_are_a_valid_no_tools_response(self):
        for calls in (None, []):
            body = response()
            body['choices'][0]['message']['tool_calls'] = calls
            with self.subTest(calls=calls):
                result = await self.invoke(body)
                self.assertEqual(result.content, '{"facts":[]}')
        for calls in ([{'id': 'forbidden-call'}], {}, '', False, 0):
            body = response()
            body['choices'][0]['message']['tool_calls'] = calls
            with self.subTest(calls=calls), self.assertRaises(BoundaryError) as caught:
                await self.invoke(body)
            self.assertEqual(caught.exception.code, 'PROVIDER_FAILURE')

    async def test_refusals_truncation_tool_requests_and_choice_count_fail(self):
        for mutation in ['refusal', 'length', 'tool_calls', 'function_call', 'no_choices', 'two_choices', 'non_text']:
            body = response()
            choice = body['choices'][0]
            if mutation == 'refusal':
                choice['message']['refusal'] = 'PRIVATE-REFUSAL'
            elif mutation == 'length':
                choice['finish_reason'] = 'length'
            elif mutation in ('tool_calls', 'function_call'):
                choice['message'][mutation] = {'PRIVATE': 'TOOL'}
            elif mutation == 'no_choices':
                body['choices'] = []
            elif mutation == 'two_choices':
                body['choices'] *= 2
            elif mutation == 'non_text':
                choice['message']['content'] = [{'text': 'PRIVATE-CONTENT'}]
            with self.subTest(mutation=mutation), self.assertRaises(BoundaryError) as caught:
                await self.invoke(body)
            self.assertEqual(caught.exception.code, 'PROVIDER_FAILURE')
            self.assertNotIn('PRIVATE', str(caught.exception))

    async def test_redirects_are_rejected_without_following(self):
        calls = []
        def handler(http_request):
            calls.append(http_request)
            return httpx.Response(307, headers={'location': 'https://other.example.test/v1/chat/completions'})
        with self.assertRaises(BoundaryError):
            await self.invoke(handler=handler)
        self.assertEqual(len(calls), 1)

    async def test_known_transients_have_finite_bounded_retry_delay(self):
        for status, code, header, expected in [
            (429, 'rate_limit_exceeded', '2.5', 2.5),
            (429, '429', '-1', 0.0), (500, 'private', '9000', 30.0),
            (503, 'private', 'NaN', 0.0), (503, 'private', 'invalid', 0.0),
        ]:
            with self.subTest(status=status, code=code), self.assertRaises(AzureRetryableError) as caught:
                await self.invoke({'error': {'code': code, 'message': 'PRIVATE-PROVIDER-TEXT'}},
                                  status=status, headers={'retry-after': header})
            self.assertEqual(caught.exception.code, 'TRANSIENT_PROVIDER_FAILURE')
            self.assertEqual(caught.exception.retry_after_seconds, expected)
            self.assertNotIn('PRIVATE', str(caught.exception))

    async def test_retry_after_milliseconds_is_supported(self):
        with self.assertRaises(AzureRetryableError) as caught:
            await self.invoke({'error': {'code': 'rate_limit_exceeded'}}, status=429,
                              headers={'retry-after-ms': '1500'})
        self.assertEqual(caught.exception.retry_after_seconds, 1.5)

    async def test_retry_delay_honors_most_restrictive_valid_header(self):
        for headers, expected in [
            ({'retry-after': '0', 'retry-after-ms': '1000'}, 1.0),
            ({'retry-after': '2', 'retry-after-ms': '1000', 'x-ms-retry-after-ms': '3000'}, 3.0),
            ({'retry-after': 'invalid', 'retry-after-ms': '1000'}, 1.0),
            ({'retry-after': 'NaN', 'retry-after-ms': '1000'}, 1.0),
        ]:
            with self.subTest(headers=headers), self.assertRaises(AzureRetryableError) as caught:
                await self.invoke({'error': {'code': 'rate_limit_exceeded'}}, status=429, headers=headers)
            self.assertEqual(caught.exception.retry_after_seconds, expected)

    async def test_reservation_rounds_up_to_representable_decimal_text(self):
        payload = {'test': 'synthetic'}
        for price in [Decimal('0.812345678901234567890123456789'),
                      Decimal('0.000000000000000000000000000000000000000000000001'),
                      Decimal('1e-1000'), Decimal('12345678901234567890123456789')]:
            with self.subTest(price=price):
                input_tokens, cost = reserve_attempt(payload, 100, price)
                with localcontext() as context:
                    context.prec = 100
                    exact = Decimal(2 * input_tokens + 100) * price / Decimal(1000000)
                self.assertGreaterEqual(cost, exact)
                self.assertGreater(cost, 0)
                self.assertLessEqual(len(format(cost, 'f')), 27)
                self.assertLessEqual(len(format(cost * 3, 'f')), 30)
                if exact < Decimal('0.000000000001'):
                    self.assertEqual(cost, Decimal('0.000000000001'))

    async def test_unrepresentable_huge_price_blocks_before_http(self):
        for price in (Decimal('1e40'), Decimal('1e1000000')):
            provider = AzureProvider(config(tokenPriceCeilingUsdPerMillion=price), allow_external=True)
            with self.subTest(price=price), patch('poc.wayfarer_ai.azure_provider.httpx.AsyncClient') as client:
                with self.assertRaises(BoundaryError) as caught:
                    await provider.complete(request(), passages(), max_output_tokens=100, timeout_seconds=2.0)
                self.assertEqual(caught.exception.code, 'BUDGET_EXHAUSTED')
                client.assert_not_called()

    async def test_quota_and_unknown_errors_are_permanent_and_do_not_echo(self):
        for status, error in [(429, {'code': 'insufficient_quota'}),
                              (429, {'code': 'rate_limit_exceeded', 'type': 'insufficient_quota'}),
                              (429, {'code': 'UNKNOWN-PRIVATE-CODE'}),
                              (401, {'code': 'invalid_api_key'}), (403, {'code': 'denied'}),
                              (400, {'code': 'invalid_request_error'})]:
            error['message'] = 'PRIVATE-KEY-AND-BODY'
            with self.subTest(status=status, error=error), self.assertRaises(BoundaryError) as caught:
                await self.invoke({'error': error}, status=status)
            self.assertEqual(caught.exception.code, 'PROVIDER_FAILURE')
            self.assertNotIn('PRIVATE', repr(caught.exception))

    async def test_http_diagnostics_are_finite_allowlisted_and_reset_per_call(self):
        cases = [
            (400, {'code': 'unsupported_parameter', 'param': 'response_format'}, 'UNSUPPORTED_PARAMETER', 'response_format'),
            (400, {'type': 'unsupported_value', 'param': 'temperature'}, 'UNSUPPORTED_PARAMETER', 'temperature'),
            (401, {'code': 'PRIVATE-UNKNOWN', 'param': 'PRIVATE-UNKNOWN'}, 'AUTHENTICATION', None),
            (403, {}, 'AUTHENTICATION', None), (404, {}, 'NOT_FOUND', None),
            (429, {'code': 'insufficient_quota'}, 'QUOTA', None),
            (429, {'code': 'rate_limit_exceeded'}, 'RATE_LIMIT', None),
            (500, {}, 'TRANSIENT', None), (503, {}, 'TRANSIENT', None),
            (400, {'code': {'PRIVATE': 'OBJECT'}, 'param': []}, 'PROVIDER_REJECTED', None),
        ]
        for status, error, category, parameter in cases:
            error['message'] = 'PRIVATE-PROVIDER-MESSAGE-AND-SECRET'
            replies = [httpx.Response(status, json={'error': error}), httpx.Response(200, json=response())]
            provider = AzureProvider(config(), allow_external=True,
                                     transport=httpx.MockTransport(lambda _: replies.pop(0)))
            with self.subTest(status=status, category=category):
                with self.assertRaises(BoundaryError):
                    await provider.complete(request(), passages(), max_output_tokens=100, timeout_seconds=2.0)
                self.assertEqual(provider.diagnostics(), {'statusCode': status, 'errorCategory': category,
                                                          'errorParameter': parameter})
                self.assertNotIn('PRIVATE', json.dumps(provider.diagnostics()))
                await provider.complete(request(), passages(), max_output_tokens=100, timeout_seconds=2.0)
                self.assertEqual(provider.diagnostics(), {'statusCode': 200, 'errorCategory': None, 'errorParameter': None})
                provider.allow_external = False
                with self.assertRaises(BoundaryError):
                    await provider.complete(request(), passages(), max_output_tokens=100, timeout_seconds=2.0)
                self.assertEqual(provider.diagnostics(), {'statusCode': None, 'errorCategory': None, 'errorParameter': None})
                self.assertIsNone(provider.last_usage)

    async def test_timeout_transport_reset_and_async_deadline_are_safe(self):
        for error, expected in [(httpx.ReadTimeout('PRIVATE-TIMEOUT'), 'TIMEOUT'),
                                (httpx.ReadError('PRIVATE-RESET'), 'PROVIDER_FAILURE')]:
            def handler(http_request):
                raise error
            with self.subTest(expected=expected), self.assertRaises(BoundaryError) as caught:
                await self.invoke(handler=handler)
            self.assertEqual(caught.exception.code, expected)
            self.assertNotIn('PRIVATE', str(caught.exception))
        async def slow_handler(http_request):
            await asyncio.sleep(1)
            return httpx.Response(200, json=response())
        provider = AzureProvider(config(), allow_external=True, transport=httpx.MockTransport(slow_handler))
        with self.assertRaises(BoundaryError) as caught:
            await provider.complete(request(), passages(), max_output_tokens=100, timeout_seconds=0.01)
        self.assertEqual(caught.exception.code, 'TIMEOUT')

    async def test_external_cancellation_remains_cancellable(self):
        entered = asyncio.Event()
        async def handler(http_request):
            entered.set()
            await asyncio.Event().wait()
        provider = AzureProvider(config(), allow_external=True, transport=httpx.MockTransport(handler))
        task = asyncio.create_task(provider.complete(request(), passages(), max_output_tokens=100, timeout_seconds=2))
        await entered.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task

    async def test_oversize_response_and_duplicate_json_fail_safely(self):
        for body in [b'x' * (MAX_RESPONSE_BYTES + 1), b'{"choices":[],"choices":[]}']:
            def handler(http_request):
                return httpx.Response(200, content=body)
            with self.subTest(length=len(body)), self.assertRaises(BoundaryError) as caught:
                await self.invoke(handler=handler)
            self.assertEqual(caught.exception.code, 'PROVIDER_FAILURE')
        class LargeStream(httpx.AsyncByteStream):
            async def __aiter__(self):
                for _ in range(17):
                    yield b'x' * 65536
        with self.assertRaises(BoundaryError) as caught:
            await self.invoke(handler=lambda _: httpx.Response(200, stream=LargeStream()))
        self.assertEqual(caught.exception.code, 'PROVIDER_FAILURE')

    async def test_malformed_usage_is_rejected(self):
        malformed = [True, [], {'prompt_tokens': True}, {'completion_tokens': -1},
                     {'prompt_tokens': None}, {'prompt_tokens': 1.5}, {'total_tokens': '20'},
                     {'prompt_tokens': 2, 'completion_tokens': 3, 'total_tokens': 7},
                     {'prompt_tokens_details': []}, {'prompt_tokens_details': {'cache_write_tokens': -1}},
                     {'prompt_tokens_details': {'cached_tokens': True}},
                     {'prompt_tokens_details': {'cache_write_tokens': None}},
                     {'prompt_tokens': 2, 'prompt_tokens_details': {'cache_write_tokens': 3}}]
        for usage in malformed:
            with self.subTest(usage=usage), self.assertRaises(BoundaryError) as caught:
                await self.invoke(response(usage=usage))
            self.assertEqual(caught.exception.code, 'PROVIDER_FAILURE')


if __name__ == '__main__':
    unittest.main()
