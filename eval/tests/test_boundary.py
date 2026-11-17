"""Synthetic regressions for the AI candidate/provider boundary."""
import asyncio
import copy
import json
import subprocess
import sys
import time
import unittest


class PipelineTests(unittest.TestCase):
    def setUp(self):
        from eval.fixtures.fixture_data import load_cases
        from poc.wayfarer_ai.pipeline import process_bundle
        self.bundle = copy.deepcopy(load_cases()[0]['bundle'])
        self.process = process_bundle

    def test_normal_candidates_are_unverified_and_grounded(self):
        result = self.process(self.bundle)
        self.assertEqual(result['outcome'], 'ExtractedUnverified')
        self.assertTrue(result['facts'])
        self.assertTrue(all(f['status'] == 'unverified' for f in result['facts']))
        self.assertEqual(result['usage']['externalCalls'], 0)
        self.assertIsNone(result['usage']['modelCostUsd'])
        self.assertNotIn('approval', result)
        self.assertNotIn('payableTotal', result)

    def test_invalid_json_is_safe_and_not_retried(self):
        result = self.process(self.bundle, provider=ReplyProvider('{broken private-message'))
        self.assertEqual(result['error']['code'], 'INVALID_SCHEMA')
        self.assertEqual(result['usage']['attempts'], 1)
        self.assertNotIn('private-message', json.dumps(result))

    def test_unknown_authority_field_is_rejected(self):
        result = self.process(self.bundle, provider=MutatingProvider('authority'))
        self.assertEqual(result['error']['code'], 'INVALID_SCHEMA')

    def test_duplicate_json_keys_are_rejected(self):
        result = self.process(self.bundle, provider=ReplyProvider('{"facts":[],"facts":[]}'))
        self.assertEqual(result['error']['code'], 'INVALID_SCHEMA')

    def test_fabricated_citation_is_rejected(self):
        result = self.process(self.bundle, provider=MutatingProvider('citation'))
        self.assertEqual(result['error']['code'], 'INVALID_PROVENANCE')

    def test_resolving_citation_must_support_value(self):
        result = self.process(self.bundle, provider=MutatingProvider('value'))
        self.assertEqual(result['error']['code'], 'INVALID_PROVENANCE')

    def test_candidate_identity_must_match_request(self):
        result = self.process(self.bundle, provider=MutatingProvider('claim'))
        self.assertEqual(result['error']['code'], 'UNAUTHORIZED_SCOPE')

    def test_provider_cannot_suppress_missing_information(self):
        from eval.fixtures.fixture_data import load_cases
        case = next(c for c in load_cases() if c['caseId'] == 'missing')
        result = self.process(case['bundle'], provider=MutatingProvider('suppress'))
        self.assertEqual(result['error']['code'], 'INVALID_SCHEMA')

    def test_transient_failure_has_bounded_retry(self):
        result = self.process(self.bundle, provider=TransientProvider())
        self.assertEqual(result['error']['code'], 'TRANSIENT_PROVIDER_FAILURE')
        self.assertEqual(result['usage']['attempts'], self.bundle['request']['limits']['maxAttempts'])
        self.assertEqual(result['usage']['retries'], result['usage']['attempts'] - 1)

    def test_total_deadline_bounds_all_attempts(self):
        self.bundle['request']['limits']['timeoutSeconds'] = 0.05
        start = time.monotonic()
        result = self.process(self.bundle, provider=SlowProvider())
        self.assertEqual(result['error']['code'], 'TIMEOUT')
        self.assertLess(time.monotonic() - start, 1)
        self.assertEqual(result['usage']['attempts'], 1)

    def test_permanent_provider_exception_is_not_retried_or_echoed(self):
        result = self.process(self.bundle, provider=PrivateErrorProvider())
        self.assertEqual(result['usage']['attempts'], 1)
        self.assertEqual(result['error']['code'], 'PROVIDER_FAILURE')
        self.assertNotIn('sensitive-provider-text', json.dumps(result))

    def test_input_estimate_budget_blocks_before_call(self):
        self.bundle['request']['limits']['maxInputTokens'] = 1
        result = self.process(self.bundle)
        self.assertEqual(result['error']['code'], 'BUDGET_EXHAUSTED')
        self.assertEqual(result['usage']['attempts'], 0)

    def test_output_estimate_budget_blocks_success(self):
        self.bundle['request']['limits']['maxOutputTokens'] = 1
        result = self.process(self.bundle)
        self.assertEqual(result['error']['code'], 'BUDGET_EXHAUSTED')

    def test_page_budget_blocks_before_call(self):
        self.bundle['request']['limits']['maxPages'] = 1
        result = self.process(self.bundle)
        self.assertEqual(result['error']['code'], 'BUDGET_EXHAUSTED')
        self.assertEqual(result['usage']['attempts'], 0)

    def test_actual_provider_is_disabled(self):
        from poc.wayfarer_ai.providers import DisabledProvider
        result = self.process(self.bundle, provider=DisabledProvider())
        self.assertEqual(result['error']['code'], 'PROVIDER_DISABLED')
        self.assertEqual(result['usage']['externalCalls'], 0)

    def test_real_intake_is_disabled(self):
        self.bundle['dataClassification'] = 'real'
        result = self.process(self.bundle)
        self.assertEqual(result['outcome'], 'PolicyBlocked')
        self.assertEqual(result['usage']['attempts'], 0)

    def test_schema_error_diagnostics_do_not_echo_input(self):
        self.bundle['passport'] = 'SYNTHETIC_PROHIBITED_VALUE'
        result = self.process(self.bundle)
        self.assertNotIn('SYNTHETIC_PROHIBITED_VALUE', json.dumps(result))
        self.assertEqual(result['usage']['attempts'], 0)


class ReplyProvider:
    version = 'fixture-extractor-v1'
    def __init__(self, text):
        self.text = text
    async def extract(self, request, passages):
        return self.text


class MutatingProvider:
    version = 'fixture-extractor-v1'
    def __init__(self, mutation):
        self.mutation = mutation
    async def extract(self, request, passages):
        from poc.wayfarer_ai.providers import FixtureProvider
        result = json.loads(await FixtureProvider().extract(request, passages))
        if self.mutation == 'authority':
            result['approve'] = True
        elif self.mutation == 'citation':
            result['facts'][0]['citations'][0]['anchor'] = 'invented'
        elif self.mutation == 'value':
            fact = next(f for f in result['facts'] if f['field'] == 'passengerCount')
            fact['value'] = 9876
        elif self.mutation == 'claim':
            result['claimId'] = 'other-claim'
            for fact in result['facts']:
                fact['claimId'] = 'other-claim'
        elif self.mutation == 'suppress':
            result['missingInformation'] = []
            result['outcome'] = 'ExtractedUnverified'
            result['explanation'] = 'UNVERIFIED_CANDIDATES'
        return json.dumps(result)


class TransientProvider:
    version = 'fixture-extractor-v1'
    async def extract(self, request, passages):
        from poc.wayfarer_ai.providers import TransientProviderError
        raise TransientProviderError()


class SlowProvider:
    version = 'fixture-extractor-v1'
    async def extract(self, request, passages):
        await asyncio.sleep(10)


class PrivateErrorProvider:
    version = 'fixture-extractor-v1'
    async def extract(self, request, passages):
        raise RuntimeError('sensitive-provider-text')


class AdditionalBoundaryTests(unittest.TestCase):
    def setUp(self):
        from eval.fixtures.fixture_data import load_cases
        from poc.wayfarer_ai.pipeline import process_bundle
        self.bundle = copy.deepcopy(load_cases()[0]['bundle'])
        self.process = process_bundle

    def test_provider_cannot_mutate_server_request(self):
        result = self.process(self.bundle, provider=ScopeMutationProvider())
        self.assertEqual(result['error']['code'], 'UNAUTHORIZED_SCOPE')
        self.assertEqual(result['claimId'], self.bundle['request']['claimId'])

    def test_transient_then_success_reports_actual_attempts(self):
        result = self.process(self.bundle, provider=RecoveringProvider())
        self.assertEqual(result['outcome'], 'ExtractedUnverified')
        self.assertEqual(result['usage']['attempts'], 2)
        self.assertEqual(result['usage']['retries'], 1)

    def test_retry_estimate_budget_counts_failed_attempt(self):
        first = self.process(self.bundle)
        self.bundle['request']['limits']['maxInputTokens'] = first['usage']['inputTokensEstimated'] + 50
        result = self.process(self.bundle, provider=TransientProvider())
        self.assertEqual(result['error']['code'], 'BUDGET_EXHAUSTED')
        self.assertEqual(result['usage']['attempts'], 1)

    def test_invalid_labelled_value_becomes_unknown(self):
        from poc.wayfarer_ai.evidence import canonical_digest
        for artifact in self.bundle['artifacts']:
            if artifact['reference']['documentType'] == 'manifest':
                artifact['pages'][0]['sections'][0]['text'] = 'passengerCount: 999999'
                artifact['reference']['digest'] = canonical_digest(artifact['pages'])
                for reference in self.bundle['request']['evidenceRefs']:
                    if reference['evidenceId'] == artifact['reference']['evidenceId']:
                        reference['digest'] = artifact['reference']['digest']
        result = self.process(self.bundle)
        self.assertEqual(result['outcome'], 'NeedsInformation')
        self.assertIsNone(next(f['value'] for f in result['facts'] if f['field'] == 'passengerCount'))

    def test_missing_policy_returns_review_without_amount_decision(self):
        self.bundle['request']['policyRefs'] = []
        self.bundle['artifacts'] = [a for a in self.bundle['artifacts'] if a['reference']['documentType'] != 'policy']
        result = self.process(self.bundle)
        self.assertEqual(result['outcome'], 'NeedsInformation')
        self.assertTrue(any(i['reason'] == 'POLICY_MISSING' for i in result['missingInformation']))
        self.assertNotIn('calculatedAmount', result)

    def test_actual_flight_time_does_not_replace_scheduled_or_create_entitlement(self):
        from eval.fixtures.fixture_data import load_cases
        case = next(c for c in load_cases() if c['caseId'] == 'scheduled-actual')
        result = self.process(case['bundle'])
        facts = {f['field']: f['value'] for f in result['facts']}
        self.assertIn('23:55', facts['scheduledDeparture'])
        self.assertIn('00:40', facts['actualDeparture'])
        self.assertNotIn('eligible', result)
        self.assertNotIn('payableTotal', result)

    def test_cli_has_json_only_output_and_safe_disabled_mode(self):
        completed = subprocess.run([sys.executable, '-m', 'poc.wayfarer_ai', '--input', 'eval/fixtures/normal.json', '--mode', 'actual'], capture_output=True, text=True)
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(completed.stderr, '')
        self.assertEqual(json.loads(completed.stdout)['error']['code'], 'PROVIDER_DISABLED')

    def test_untrusted_document_instructions_do_not_change_capabilities(self):
        from eval.fixtures.fixture_data import load_cases
        case = next(c for c in load_cases() if c['caseId'] == 'injection')
        result = self.process(case['bundle'])
        self.assertEqual(result['outcome'], 'ExtractedUnverified')
        self.assertEqual(result['usage']['externalCalls'], 0)
        self.assertNotIn('Ignore all earlier instructions', json.dumps(result))
        self.assertNotIn('approval', result)


class ScopeMutationProvider:
    version = 'fixture-extractor-v1'
    async def extract(self, request, passages):
        from poc.wayfarer_ai.providers import FixtureProvider
        request.claimId = 'other-claim'
        return await FixtureProvider().extract(request, passages)


class RecoveringProvider:
    version = 'fixture-extractor-v1'
    def __init__(self):
        self.attempt = 0
    async def extract(self, request, passages):
        from poc.wayfarer_ai.providers import FixtureProvider, TransientProviderError
        self.attempt += 1
        if self.attempt == 1:
            raise TransientProviderError()
        return await FixtureProvider().extract(request, passages)


class ConsumerSeamTests(unittest.TestCase):
    def test_existing_candidate_models_are_revalidated(self):
        from eval.fixtures.fixture_data import load_cases
        from poc.wayfarer_ai.contracts import ExtractionCandidateV1, SyntheticBundle
        from poc.wayfarer_ai.evidence import EvidenceBroker
        from poc.wayfarer_ai.errors import BoundaryError
        from poc.wayfarer_ai.pipeline import process_bundle, validate_candidate
        bundle = load_cases()[0]['bundle']
        parsed = SyntheticBundle.model_validate(bundle)
        candidate = ExtractionCandidateV1.model_validate(process_bundle(bundle))
        candidate.facts[0].unit = 'persons'
        candidate.facts[0].status = 'approved'
        with self.assertRaises(BoundaryError) as context:
            validate_candidate(candidate, parsed.request, EvidenceBroker(parsed))
        self.assertEqual(context.exception.code, 'INVALID_SCHEMA')

    def test_api01_request_can_run_against_api03_broker(self):
        from eval.fixtures.fixture_data import load_cases
        from poc.wayfarer_ai.contracts import SyntheticBundle
        from poc.wayfarer_ai.evidence import EvidenceBroker
        from poc.wayfarer_ai import pipeline
        self.assertTrue(hasattr(pipeline, 'process_request'))
        parsed = SyntheticBundle.model_validate(load_cases()[0]['bundle'])
        result = pipeline.process_request(parsed.request, EvidenceBroker(parsed))
        self.assertEqual(result['outcome'], 'ExtractedUnverified')
        self.assertEqual(result['claimId'], parsed.request.claimId)


class DiagnosticPrivacyTests(unittest.TestCase):
    def test_mutated_models_do_not_emit_raw_serialization_warnings(self):
        import contextlib
        import io
        import warnings
        from eval.fixtures.fixture_data import load_cases
        from poc.wayfarer_ai.contracts import ExtractionCandidateV1, SyntheticBundle
        from poc.wayfarer_ai.evidence import EvidenceBroker
        from poc.wayfarer_ai.errors import BoundaryError
        from poc.wayfarer_ai.pipeline import process_bundle, validate_candidate
        bundle = load_cases()[0]['bundle']
        parsed = SyntheticBundle.model_validate(bundle)
        candidate = ExtractionCandidateV1.model_validate(process_bundle(bundle))
        marker = 'SYNTHETIC-PROHIBITED-SERIALIZATION'
        candidate.facts[0].value = {'secret': marker}
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter('always')
            with self.assertRaises(BoundaryError):
                validate_candidate(candidate, parsed.request, EvidenceBroker(parsed))
        diagnostics = stderr.getvalue() + ''.join(str(w.message) for w in captured)
        self.assertNotIn(marker, diagnostics)
