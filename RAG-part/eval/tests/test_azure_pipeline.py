"""Offline Azure orchestration tests: injected transport replies, never live calls."""
import asyncio
from copy import deepcopy
from decimal import Decimal
import json
import unittest

from eval.run import load_cases


def azure_case(case_id='normal'):
    case = deepcopy(next(case for case in load_cases() if case['caseId'] == case_id))
    request = case['bundle']['request']
    request.update(schemaVersion='1.1', promptVersion='azure-extraction-prompt-v1',
                   configurationVersion='azure-synthetic-v1')
    request['limits']['maxCostUsd'] = '0.25'
    return case


class AzurePipelineTests(unittest.TestCase):
    def setUp(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_bundle
        self.process = process_azure_bundle
        self.case = azure_case()

    def test_mock_reply_yields_azure_candidate_with_real_usage_separate(self):
        result = self.process(self.case['bundle'], provider=LocalProvider(self.case))
        self.assertEqual(result['schemaVersion'], '1.1')
        self.assertEqual(result['extractorVersion'], 'azure-extractor-v1')
        self.assertEqual(result['usage']['mode'], 'azure')
        self.assertEqual(result['usage']['modelInputTokens'], 300)
        self.assertEqual(result['usage']['modelOutputTokens'], 200)
        self.assertIsNone(result['usage']['modelCostUsd'])
        self.assertEqual(len(result['facts']), 11)
        self.assertEqual(result['usage']['attempts'], 1)
        self.assertGreater(Decimal(result['usage']['reservedCostUsd']), 0)

    def test_narrative_text_can_support_model_facts_without_fixture_labels(self):
        from poc.wayfarer_ai.evidence import canonical_digest
        case = azure_case('scheduled-actual')
        artifact = case['bundle']['artifacts'][0]
        artifact['pages'][0]['sections'][0]['text'] = (
            'SYNTHETIC narrative. The scheduled departure is 2026-11-10T23:55:00+08:00. '
            'The actual departure is 2026-11-11T00:40:00+08:00. Timezone Asia/Singapore.')
        digest = canonical_digest(artifact['pages'])
        artifact['reference']['digest'] = digest
        case['bundle']['request']['evidenceRefs'][0]['digest'] = digest
        for fact in case['expected']['facts']:
            fact['citations'][0]['digest'] = digest
        result = self.process(case['bundle'], provider=LocalProvider(case))
        self.assertEqual(result['outcome'], 'ExtractedUnverified')
        self.assertEqual(len(result['facts']), 3)
        self.assertNotIn('payableTotal', result)

    def test_false_literal_value_is_rejected_without_fixture_fallback(self):
        provider = LocalProvider(self.case)
        provider.facts[0]['value'] = 'FABRICATED-LEADER'
        result = self.process(self.case['bundle'], provider=provider)
        self.assertEqual(result['error']['code'], 'INVALID_PROVENANCE')
        self.assertNotIn('FABRICATED-LEADER', json.dumps(result))
        self.assertNotIn('facts', result)

    def test_fact_extra_authority_and_false_claim_citation_rejected(self):
        for mutation in ['authority', 'scope']:
            with self.subTest(mutation=mutation):
                provider = LocalProvider(self.case)
                if mutation == 'authority':
                    provider.facts[0]['approved'] = True
                else:
                    provider.facts[0]['citations'][0]['evidenceId'] = 'other-claim'
                result = self.process(self.case['bundle'], provider=provider)
                self.assertIn(result['error']['code'], ['INVALID_SCHEMA', 'UNAUTHORIZED_SCOPE'])

    def test_absent_model_facts_produce_explicit_missing_not_fixture_results(self):
        provider = LocalProvider(self.case)
        provider.facts = []
        result = self.process(self.case['bundle'], provider=provider)
        self.assertEqual(result['outcome'], 'NeedsInformation')
        self.assertEqual(result['facts'], [])
        self.assertEqual(len([i for i in result['missingInformation'] if i['reason'] == 'MISSING']), 11)

    def test_model_conflicts_and_unknowns_are_preserved(self):
        for case_id in ['conflicting', 'unknown', 'missing']:
            with self.subTest(case_id=case_id):
                case = azure_case(case_id)
                result = self.process(case['bundle'], provider=LocalProvider(case))
                self.assertEqual(result['outcome'], 'NeedsInformation')
                self.assertEqual(len(result['facts']), len(case['expected']['facts']))

    def test_unapproved_or_unknown_price_blocks_before_attempt(self):
        provider = LocalProvider(self.case)
        provider.allow_external = False
        result = self.process(self.case['bundle'], provider=provider)
        self.assertEqual(result['error']['code'], 'PROVIDER_DISABLED')
        self.assertEqual(result['usage']['externalCalls'], 0)
        provider.allow_external = True
        provider.config.tokenPriceCeilingUsdPerMillion = None
        result = self.process(self.case['bundle'], provider=provider)
        self.assertEqual(result['error']['code'], 'PROVIDER_DISABLED')
        self.assertEqual(result['usage']['externalCalls'], 0)

    def test_cost_reservation_denies_before_http(self):
        self.case['bundle']['request']['limits']['maxCostUsd'] = '0.000001'
        result = self.process(self.case['bundle'], provider=LocalProvider(self.case))
        self.assertEqual(result['error']['code'], 'BUDGET_EXHAUSTED')
        self.assertEqual(result['usage']['externalCalls'], 0)

    def test_timeout_is_not_replayed_and_billing_is_unknown(self):
        self.case['bundle']['request']['limits']['timeoutSeconds'] = 0.03
        result = self.process(self.case['bundle'], provider=LocalProvider(self.case, slow=True))
        self.assertEqual(result['error']['code'], 'TIMEOUT')
        self.assertEqual(result['usage']['externalCalls'], 1)
        self.assertTrue(result['usage']['billingUnknown'])

    def test_retry_after_exceeding_deadline_stops_without_second_call(self):
        result = self.process(self.case['bundle'], provider=LocalProvider(self.case, retry_after=30))
        self.assertEqual(result['error']['code'], 'TIMEOUT')
        self.assertEqual(result['usage']['attempts'], 1)
        self.assertEqual(result['usage']['externalCalls'], 1)

    def test_retry_reserves_cost_for_every_attempt(self):
        result = self.process(self.case['bundle'], provider=LocalProvider(self.case, retry_after=0))
        self.assertEqual(result['error']['code'], 'TRANSIENT_PROVIDER_FAILURE')
        self.assertEqual(result['usage']['attempts'], 2)
        self.assertEqual(result['usage']['externalCalls'], 2)
        self.assertTrue(result['usage']['billingUnknown'])

    def test_real_classification_never_reaches_provider(self):
        self.case['bundle']['dataClassification'] = 'real'
        result = self.process(self.case['bundle'], provider=LocalProvider(self.case))
        self.assertEqual(result['error']['code'], 'PRIVACY_BLOCKED')
        self.assertEqual(result['usage']['externalCalls'], 0)

    def test_legacy_request_requires_explicit_upgrade(self):
        old = deepcopy(load_cases()[0]['bundle'])
        result = self.process(old, provider=LocalProvider(self.case))
        self.assertEqual(result['error']['code'], 'UNSUPPORTED_VERSION')
        self.assertEqual(result['usage']['externalCalls'], 0)


class LocalProvider:
    """Offline stand-in for a response; expected labels stay outside production."""
    version = 'azure-extractor-v1'
    allow_external = True
    def __init__(self, case, *, slow=False, retry_after=None):
        from types import SimpleNamespace
        self.config = SimpleNamespace(tokenPriceCeilingUsdPerMillion=Decimal('2'), pricingReference='SYNTHETIC-PRICING-v1')
        self.facts = [{key: deepcopy(fact[key]) for key in ['field', 'value', 'citations']} for fact in case['expected']['facts']]
        self.slow = slow
        self.retry_after = retry_after

    def request_payload(self, request, passages, max_output_tokens):
        return {'factsContext': [p.text for p in passages], 'max_completion_tokens': max_output_tokens}

    async def complete(self, request, passages, *, max_output_tokens, timeout_seconds):
        from poc.wayfarer_ai.azure_provider import AzureReply, AzureRetryableError
        if self.slow:
            await asyncio.sleep(10)
        if self.retry_after is not None:
            raise AzureRetryableError(self.retry_after)
        return AzureReply(content=json.dumps({'facts': self.facts}), inputTokens=300, outputTokens=200, cacheWriteTokens=None)


class AzureAccountingRegressions(unittest.TestCase):
    def test_precise_pricing_does_not_erase_a_completed_call(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_bundle
        case = azure_case()
        provider = LocalProvider(case)
        provider.config.tokenPriceCeilingUsdPerMillion = Decimal('0.812345678901234567890123456789')
        result = process_azure_bundle(case['bundle'], provider=provider)
        self.assertEqual(result['usage']['externalCalls'], 1)
        self.assertEqual(result['usage']['attempts'], 1)
        self.assertGreater(Decimal(result['usage']['reservedCostUsd']), 0)
        self.assertEqual(result['outcome'], 'ExtractedUnverified')

    def test_later_schema_failure_retains_observed_usage(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_bundle
        case = azure_case()
        provider = LocalProvider(case)
        provider.facts[0]['approved'] = True
        result = process_azure_bundle(case['bundle'], provider=provider)
        self.assertEqual(result['error']['code'], 'INVALID_SCHEMA')
        self.assertEqual(result['usage']['externalCalls'], 1)
        self.assertEqual(result['usage']['modelInputTokens'], 300)
        self.assertGreater(Decimal(result['usage']['reservedCostUsd']), 0)


class UserApprovedUnpricedTests(unittest.TestCase):
    def unpriced_case(self):
        case = azure_case('scheduled-actual')
        case['bundle']['request'].update(schemaVersion='1.2', configurationVersion='azure-synthetic-unpriced-v1', spendPolicy='user_approved_unpriced')
        case['bundle']['request']['limits'].update(maxCostUsd=None, maxAttempts=1)
        return case

    def test_explicit_unpriced_mode_reports_no_fabricated_reservation(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_bundle
        case = self.unpriced_case()
        provider = LocalProvider(case)
        provider.allow_unpriced = True
        provider.config.tokenPriceCeilingUsdPerMillion = None
        provider.config.pricingReference = None
        result = process_azure_bundle(case['bundle'], provider)
        self.assertEqual(result['schemaVersion'], '1.2')
        self.assertEqual(result['outcome'], 'ExtractedUnverified')
        self.assertEqual(result['usage']['pricingStatus'], 'unverified')
        self.assertIsNone(result['usage']['modelCostUsd'])
        self.assertIsNone(result['usage']['reservedCostUsd'])
        self.assertEqual(result['usage']['externalCalls'], 1)
        self.assertEqual(result['usage']['modelInputTokens'], 300)

    def test_unpriced_request_alone_cannot_enable_a_provider(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_bundle
        case = self.unpriced_case()
        result = process_azure_bundle(case['bundle'], LocalProvider(case))
        self.assertEqual(result['error']['code'], 'PROVIDER_DISABLED')
        self.assertEqual(result['usage']['externalCalls'], 0)

    def test_unpriced_mode_still_enforces_token_bounds(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_bundle
        case = self.unpriced_case()
        case['bundle']['request']['limits']['maxInputTokens'] = 1
        provider = LocalProvider(case)
        provider.allow_unpriced = True
        provider.config.tokenPriceCeilingUsdPerMillion = None
        result = process_azure_bundle(case['bundle'], provider)
        self.assertEqual(result['error']['code'], 'BUDGET_EXHAUSTED')
        self.assertEqual(result['usage']['externalCalls'], 0)


class PartialUsageTests(unittest.TestCase):
    def test_each_available_token_count_is_checked(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_bundle
        from poc.wayfarer_ai.azure_provider import AzureReply
        for input_count, output_count in [(None, 100000), (100000, None)]:
            with self.subTest(input=input_count, output=output_count):
                case = UserApprovedUnpricedTests().unpriced_case()
                provider = LocalProvider(case)
                provider.allow_unpriced = True
                async def complete(request, passages, **kwargs):
                    return AzureReply(content=json.dumps({'facts': provider.facts}), inputTokens=input_count, outputTokens=output_count)
                provider.complete = complete
                result = process_azure_bundle(case['bundle'], provider)
                self.assertEqual(result['error']['code'], 'BUDGET_EXHAUSTED')
                self.assertEqual(result['usage']['externalCalls'], 1)


class AbsentEvidenceNormalizationTests(unittest.TestCase):
    def test_null_without_citations_is_missing_information_not_a_fact(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_bundle
        case = UserApprovedUnpricedTests().unpriced_case()
        # Reuse missing fixture with the explicitly authorized 1.2 envelope.
        case = azure_case('missing')
        case['bundle']['request'].update(schemaVersion='1.2', configurationVersion='azure-synthetic-unpriced-v1', spendPolicy='user_approved_unpriced')
        case['bundle']['request']['limits'].update(maxCostUsd=None, maxAttempts=1)
        provider = LocalProvider(case)
        provider.allow_unpriced = True
        provider.facts.append({'field':'scheduledDeparture','value':None,'citations':[]})
        result = process_azure_bundle(case['bundle'], provider)
        self.assertEqual(result['outcome'], 'NeedsInformation')
        self.assertFalse(any(f['field']=='scheduledDeparture' for f in result['facts']))
        self.assertTrue(any(i['field']=='scheduledDeparture' and i['reason']=='MISSING' for i in result['missingInformation']))

    def test_non_null_without_citations_remains_invalid(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_bundle
        case = UserApprovedUnpricedTests().unpriced_case()
        provider = LocalProvider(case)
        provider.allow_unpriced = True
        provider.facts[0]['citations'] = []
        result = process_azure_bundle(case['bundle'], provider)
        self.assertEqual(result['error']['code'], 'INVALID_SCHEMA')


class RejectedReplyUsageTests(unittest.TestCase):
    def test_rejected_handle_response_keeps_service_token_counts(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_bundle
        from poc.wayfarer_ai.errors import BoundaryError
        case = UserApprovedUnpricedTests().unpriced_case()
        provider = LocalProvider(case)
        provider.allow_unpriced = True
        async def complete(request, passages, **kwargs):
            provider.last_usage = {'inputTokens': 300, 'outputTokens': 200, 'cacheWriteTokens': None}
            raise BoundaryError('INVALID_PROVENANCE')
        provider.complete = complete
        result = process_azure_bundle(case['bundle'], provider)
        self.assertEqual(result['error']['code'], 'INVALID_PROVENANCE')
        self.assertEqual(result['usage']['externalCalls'], 1)
        self.assertEqual(result['usage']['modelInputTokens'], 300)
        self.assertEqual(result['usage']['modelOutputTokens'], 200)
