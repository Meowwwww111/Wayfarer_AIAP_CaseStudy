"""The permitted contract path exercised with labelled SYNTHETIC mock hooks."""
from decimal import Decimal
import hashlib
import json
from types import SimpleNamespace
import unittest


class SyntheticProvider:
    allow_external = True
    allow_unpriced = False
    version = 'azure-extractor-v1'
    def __init__(self):
        self.config = SimpleNamespace(endpoint='https://synthetic.example.test/v1', chatDeployment='synthetic-chat',
                                      tokenPriceCeilingUsdPerMillion=Decimal('2'), pricingReference='synthetic-pricing')
        self.calls = 0
        self.on_complete = None
    def request_payload(self, request, passages, max_output_tokens):
        return {'synthetic-context': [p.text for p in passages], 'max_completion_tokens': max_output_tokens}
    async def complete(self, request, passages, **kwargs):
        from poc.wayfarer_ai.azure_provider import AzureReply
        self.calls += 1
        content = {'facts': [{'field': 'tourRef', 'value': 'SYNTHETIC-TOUR', 'citations': [passages[0].citation.model_dump()]}]}
        if self.on_complete:self.on_complete()
        return AzureReply(json.dumps(content), 200, 50)


class PermittedPipelineTests(unittest.TestCase):
    def setUp(self):
        from eval.tests import test_admission
        from poc.wayfarer_ai.admission import PermittedEvidenceBroker
        self.mock = test_admission.AdmissionTests()
        self.mock.setUp()
        self.provider = SyntheticProvider()
        self.fp = hashlib.sha256((self.provider.config.endpoint + '|' + self.provider.config.chatDeployment).encode()).hexdigest()
        self.broker = PermittedEvidenceBroker(self.mock.request, authority=self.mock.authority,
                     source=self.mock.source, decoder=self.mock.decoder, provider_fingerprint=self.fp)

    def test_permitted_request_uses_granted_context_and_versioned_output(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_request
        result = process_azure_request(self.mock.request, self.broker, self.provider)
        self.assertEqual(result['schemaVersion'], '1.3')
        self.assertEqual(result['processingContextRef'], self.mock.request.processingContextRef)
        self.assertEqual(result['outcome'], 'NeedsInformation')  # approved policy absent
        self.assertEqual(result['facts'][0]['value'], 'SYNTHETIC-TOUR')
        self.assertEqual(self.provider.calls, 1)

    def test_changed_actual_provider_is_rejected_before_model_call(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_request
        self.provider.config.chatDeployment = 'changed-synthetic-deployment'
        result = process_azure_request(self.mock.request, self.broker, self.provider)
        self.assertEqual(result['error']['code'], 'UNAUTHORIZED_SCOPE')
        self.assertEqual(self.provider.calls, 0)
        self.assertEqual(result['usage']['externalCalls'], 0)

    def test_revocation_before_return_refuses_candidate_and_keeps_usage(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_request
        def revoke():self.mock.authority.denied = True
        self.provider.on_complete = revoke
        result = process_azure_request(self.mock.request, self.broker, self.provider)
        self.assertEqual(result['error']['code'], 'PRIVACY_BLOCKED')
        self.assertEqual(result['schemaVersion'], '1.3')
        self.assertNotIn('facts', result)
        self.assertEqual(result['usage']['externalCalls'], 1)
        self.assertEqual(result['usage']['modelInputTokens'], 200)

    def test_synthetic_broker_cannot_satisfy_permitted_request(self):
        from eval.run import load_cases
        from poc.wayfarer_ai.contracts import validate_bundle
        from poc.wayfarer_ai.evidence import EvidenceBroker
        from poc.wayfarer_ai.azure_pipeline import process_azure_request
        synthetic = EvidenceBroker(validate_bundle(load_cases()[0]['bundle']))
        result = process_azure_request(self.mock.request, synthetic, self.provider)
        self.assertEqual(result['error']['code'], 'PRIVACY_BLOCKED')
        self.assertEqual(self.provider.calls, 0)

    def test_unpriced_synthetic_opt_in_does_not_authorize_permitted_spend(self):
        from poc.wayfarer_ai.azure_pipeline import process_azure_request
        self.provider.allow_unpriced = True
        self.provider.config.tokenPriceCeilingUsdPerMillion = None
        result = process_azure_request(self.mock.request, self.broker, self.provider)
        self.assertEqual(result['error']['code'], 'PROVIDER_DISABLED')
        self.assertEqual(self.provider.calls, 0)
