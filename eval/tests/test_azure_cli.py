"""CLI readiness and consent gates, using temporary synthetic configuration."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class AzureCliTests(unittest.TestCase):
    def run_cli(self, args):
        from poc.wayfarer_ai.__main__ import main
        output = io.StringIO()
        with patch('sys.argv', ['wayfarer', *args]), redirect_stdout(output):
            status = main()
        return status, json.loads(output.getvalue())

    def test_readiness_reads_only_explicit_config_and_never_prints_secrets(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'synthetic.env'
            path.write_text('AZURE_OPENAI_ENDPOINT=https://gateway.example.test/v1\nAZURE_OPENAI_API_KEY=SYNTHETIC-SECRET\nAZURE_OPENAI_MODEL=synthetic-chat\n')
            status, result = self.run_cli(['--mode', 'azure', '--check-config', '--env-file', str(path)])
        self.assertEqual(status, 0)
        self.assertTrue(result['configured'])
        self.assertFalse(result['hasTokenPriceCeiling'])
        self.assertEqual(result['externalCalls'], 0)
        self.assertNotIn('SYNTHETIC-SECRET', json.dumps(result))
        self.assertNotIn('gateway.example.test', json.dumps(result))

    def test_azure_without_external_opt_in_does_not_load_env(self):
        with patch('poc.wayfarer_ai.azure_provider.AzureConfig.from_env', side_effect=AssertionError('must not load')):
            status, result = self.run_cli(['--mode', 'azure', '--input', 'eval/fixtures/normal.json'])
        self.assertEqual(status, 2)
        self.assertEqual(result['error']['code'], 'PROVIDER_DISABLED')
        self.assertEqual(result['usage']['externalCalls'], 0)

    def test_user_budget_and_output_cap_are_explicitly_issued_in_upgrade(self):
        from poc.wayfarer_ai.__main__ import azure_request_bundle
        from eval.run import load_cases
        original = load_cases()[0]['bundle']
        result = azure_request_bundle(original, budget_usd='0.25', max_output_tokens=1200)
        self.assertEqual(result['request']['schemaVersion'], '1.1')
        self.assertEqual(result['request']['limits']['maxCostUsd'], '0.25')
        self.assertEqual(result['request']['limits']['maxOutputTokens'], 1200)
        self.assertEqual(original['request']['schemaVersion'], '1.0')

    def test_fixture_route_ignores_azure_configuration(self):
        with patch('poc.wayfarer_ai.azure_provider.AzureConfig.from_env', side_effect=AssertionError('must not load')):
            status, result = self.run_cli(['--input', 'eval/fixtures/normal.json'])
        self.assertEqual(status, 0)
        self.assertEqual(result['schemaVersion'], '1.0')
        self.assertEqual(result['usage']['mode'], 'fixture')


class UnpricedCliTests(unittest.TestCase):
    def test_unpriced_upgrade_is_explicit_and_has_no_dollar_number(self):
        from poc.wayfarer_ai.__main__ import azure_request_bundle
        from eval.run import load_cases
        result = azure_request_bundle(load_cases()[0]['bundle'], allow_unpriced=True, max_output_tokens=1200)
        self.assertEqual(result['request']['schemaVersion'], '1.2')
        self.assertEqual(result['request']['spendPolicy'], 'user_approved_unpriced')
        self.assertIsNone(result['request']['limits']['maxCostUsd'])


class MalformedAzureUpgradeTests(unittest.TestCase):
    def test_malformed_structure_is_a_typed_error(self):
        from copy import deepcopy
        from eval.run import load_cases
        from poc.wayfarer_ai.__main__ import azure_request_bundle
        from poc.wayfarer_ai.errors import BoundaryError
        for patch_value in [{'schemaVersion': []}, {'limits': []}]:
            with self.subTest(patch=patch_value):
                bundle = deepcopy(load_cases()[0]['bundle'])
                bundle['request'].update(patch_value)
                with self.assertRaises(BoundaryError) as raised:
                    azure_request_bundle(bundle, allow_unpriced=True)
                self.assertEqual(raised.exception.code, 'INVALID_SCHEMA')


class CheapCliDefaultsTests(unittest.TestCase):
    def test_unpriced_cli_upgrade_issues_one_attempt(self):
        from eval.run import load_cases
        from poc.wayfarer_ai.__main__ import azure_request_bundle
        result = azure_request_bundle(load_cases()[0]['bundle'], allow_unpriced=True)
        self.assertEqual(result['request']['limits']['maxAttempts'], 1)
