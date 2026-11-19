"""Live maintenance execution against mocked HTTP, with no credential loading."""
from copy import deepcopy
import hashlib
import json
import unittest

import httpx

from poc.wayfarer_ai.azure_provider import AzureConfig
from poc.wayfarer_workflow import azure

from poc.wayfarer_poc import maintenance_execution


TRAIN_IDS = ('C-0901', 'C-0905', 'C-0906', 'C-0907', 'C-0908', 'C-0909',
             'C-0911', 'C-0912', 'C-0916', 'C-0917', 'C-0918', 'C-0919',
             'C-0920', 'C-0921', 'C-0922', 'C-0924', 'C-0927', 'C-0928',
             'C-0929', 'C-0930')


def config():
    return AzureConfig('https://resource.openai.azure.com', 'mock-key-only', 'mock-chat')


def source_claim(claim_id='C-0901'):
    return {
        'claim_id': claim_id, 'tour_code': 'AS-MOCK-' + claim_id,
        'tour_leader_id': 'TL-mock', 'days': 3, 'region': 'AS', 'hr_status': 'staff',
        'claimed_amount': None, 'scheduled_departure': None, 'rooming_guests': None,
        'ops_status': None, 'ops_daily_rate': None, 'ops_total': None,
        'replaces_claim_id': None, 'issues': [], 'input_fingerprint': 'a' * 64,
        'citations': [
            {'field': 'days', 'document': 'tour_assignments.csv', 'page': None, 'quote': '3D2N'},
            {'field': 'hr_status', 'document': 'hr_tour_leaders.csv', 'page': None, 'quote': 'TL-mock,staff'},
        ],
        'sections': [
            {'document': f'claims/{claim_id}/claim.pdf', 'page': 1,
             'kind': 'claim', 'text': 'Total claimed: S$345.67\n'},
            {'document': f'claims/{claim_id}/manifest.pdf', 'page': 1,
             'kind': 'manifest', 'text': 'Scheduled departure: 05:59\n'},
            {'document': f'claims/{claim_id}/rooming.pdf', 'page': 1,
             'kind': 'rooming', 'text': 'Guests in house: 31\n'},
        ],
    }


def response():
    facts = [
        {'field': 'claimed_amount', 'value': '345.67', 'section': 'S1', 'quote': 'Total claimed: S$345.67'},
        {'field': 'scheduled_departure', 'value': '05:59', 'section': 'S2', 'quote': 'Scheduled departure: 05:59'},
        {'field': 'rooming_guests', 'value': 31, 'section': 'S3', 'quote': 'Guests in house: 31'},
    ]
    return httpx.Response(200, json={
        'choices': [{'index': 0, 'finish_reason': 'stop',
                     'message': {'role': 'assistant', 'content': json.dumps({'facts': facts}), 'refusal': None}}],
        'usage': {'prompt_tokens': 120, 'completion_tokens': 60, 'total_tokens': 180},
    })


class MaintenancePromptTests(unittest.TestCase):
    def extractor(self, addendum=None):
        self.payloads = []

        def capture(request):
            self.payloads.append(json.loads(request.content))
            return response()

        arguments = {} if addendum is None else {'prompt_addendum': addendum}
        return azure.AzureWorkflowExtractor(config(), allow_external=True, allow_unpriced=True,
                                            transport=httpx.MockTransport(capture), **arguments)

    def test_effective_addendum_reaches_only_its_instance_request_and_changes_identity(self):
        base = self.extractor()
        base.extract(source_claim())
        original_payload = deepcopy(self.payloads[0])
        original_fingerprint = base.configuration_fingerprint
        changed = self.extractor('Check the scheduled outbound header carefully.')
        actual = changed.extract(source_claim())
        changed_payload = self.payloads[0]
        self.assertEqual(actual['claimed_amount'], '345.67')
        self.assertEqual(changed_payload['messages'][0]['content'],
                         original_payload['messages'][0]['content'] + '\nCheck the scheduled outbound header carefully.')
        self.assertNotEqual(changed.configuration_fingerprint, original_fingerprint)
        base.extract(source_claim())
        self.assertEqual(self.payloads[-1], original_payload)

    def test_explicit_empty_addendum_preserves_existing_payload_and_configuration(self):
        base = self.extractor()
        base.extract(source_claim())
        original_payload = deepcopy(self.payloads[0])
        empty = self.extractor('')
        empty.extract(source_claim())
        self.assertEqual(self.payloads[0], original_payload)
        original_identity = 'https://resource.openai.azure.com|mock-chat|azure-workflow-sections-v3'
        self.assertEqual(empty.configuration_fingerprint, hashlib.sha256(original_identity.encode()).hexdigest())

    def test_prompt_digest_hashes_effective_instructions_and_is_credential_independent(self):
        digest = getattr(azure, 'effective_prompt_digest', None)
        self.assertIsNotNone(digest, 'effective prompt digest is missing')
        extractor = self.extractor('Read the full amendment.')
        extractor.extract(source_claim())
        actual_text = self.payloads[0]['messages'][0]['content']
        self.assertEqual(digest('Read the full amendment.'), hashlib.sha256(actual_text.encode()).hexdigest())
        self.assertNotEqual(digest('Read the full amendment.'), digest())

    def test_addendum_rejects_nontext_oversize_and_control_characters_before_transport(self):
        for invalid in (False, 1, {}, ['text'], 'a' * 4001, 'hidden\x00text', 'hidden\x1btext'):
            with self.subTest(invalid=repr(invalid)[:60]):
                with self.assertRaises(ValueError):
                    self.extractor(invalid)


class MaintenanceLiveExecutionTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.calls = []
        self.pack = {
            'metadata': {'classification': 'fictional_benchmark', 'labels_loaded': False,
                         'source_sha256': 'b' * 64},
            'policy': {'version': 'mock-policy-v1', 'daily_rates': {'AS': {'staff': '70.00', 'freelancer': '60.00'}},
                       'midnight_amount': '60.00', 'large_group_amount': '100.00'},
            'claims': [source_claim(claim_id) for claim_id in TRAIN_IDS],
        }
        self.candidate = {'candidate_id': 'candidate-v3', 'configuration_digest': 'c' * 64,
                          'prompt_addendum': 'Read every issued source section.'}

    def runner(self, handler=None):
        def capture(request):
            self.calls.append(json.loads(request.content))
            self.assertEqual(self.events[-1][1], 'Sending', 'request preceded its durable Sending callback')
            return response() if handler is None else handler(request)

        return maintenance_execution.make_live_runner(config(), transport=httpx.MockTransport(capture))

    def record(self, claim_id, phase, observation=None, usage=None):
        self.events.append((claim_id, phase, deepcopy(observation), deepcopy(usage)))

    def test_full_training_batch_records_each_request_and_preserves_family_calculation(self):
        self.pack['claims'][-1]['tour_code'] = self.pack['claims'][0]['tour_code']
        self.pack['claims'][-1]['replaces_claim_id'] = TRAIN_IDS[0]
        original = deepcopy(self.pack)
        result = self.runner()(self.pack, self.candidate, self.record)
        self.assertEqual(self.pack, original)
        self.assertEqual([item['claim_id'] for item in result['inputs']], list(TRAIN_IDS))
        self.assertEqual(len(result['claims']), 20)
        self.assertEqual((result['claims'][0]['status'], result['claims'][0]['calculated_amount']), ('Superseded', '0.00'))
        self.assertEqual(result['claims'][-1]['calculated_amount'], '370.00')
        self.assertEqual(result['extractor'], 'azure-workflow-sections-v3')
        self.assertEqual(result['configuration_digest'], 'c' * 64)
        self.assertEqual(result['candidate_id'], 'candidate-v3')
        self.assertEqual(len(result['code_sha256']), 64)
        self.assertEqual(len(result['provider_configuration_sha256']), 64)
        self.assertFalse(result['expected_labels_used'])
        self.assertEqual(result['usage']['external_calls'], 20)
        self.assertEqual(result['usage']['model_input_tokens'], 2400)
        self.assertIsNone(result['usage']['external_provider_spend_usd'])
        self.assertEqual(len(self.events), 40)
        for index, claim_id in enumerate(TRAIN_IDS):
            sending, recorded = self.events[index * 2:index * 2 + 2]
            self.assertEqual(sending[:3], (claim_id, 'Sending', None))
            self.assertEqual(recorded[:2], (claim_id, 'Recorded'))
            self.assertEqual(recorded[2]['claimed_amount'], '345.67')
            self.assertEqual(recorded[2]['citations'][-1]['field'], 'rooming_guests')
            self.assertEqual(recorded[3]['external_calls'], index + 1)
            self.assertEqual(recorded[3]['model_output_tokens'], (index + 1) * 60)
        self.assertIn('Read every issued source section.', self.calls[0]['messages'][0]['content'])

    def test_nontraining_missing_duplicate_or_extra_source_is_rejected_before_any_attempt(self):
        variants = []
        wrong = deepcopy(self.pack)
        wrong['claims'][0]['claim_id'] = 'C-0902'
        variants.append(wrong)
        missing = deepcopy(self.pack)
        missing['claims'].pop()
        variants.append(missing)
        duplicate = deepcopy(self.pack)
        duplicate['claims'][-1] = deepcopy(duplicate['claims'][0])
        variants.append(duplicate)
        extra = deepcopy(self.pack)
        extra['claims'].append(source_claim('C-0902'))
        variants.append(extra)
        reordered = deepcopy(self.pack)
        reordered['claims'].reverse()
        variants.append(reordered)
        runner = self.runner()
        for invalid in variants:
            with self.subTest(ids=[claim['claim_id'] for claim in invalid['claims']]):
                with self.assertRaises(ValueError):
                    runner(invalid, self.candidate, self.record)
        self.assertEqual(self.events, [])
        self.assertEqual(self.calls, [])

    def test_invalid_candidate_identity_and_instructions_are_rejected_before_any_attempt(self):
        runner = self.runner()
        for change in ({'candidate_id': ''}, {'candidate_id': '../candidate'},
                       {'configuration_digest': ''}, {'configuration_digest': 'z' * 64},
                       {'prompt_addendum': None}, {'prompt_addendum': 'x' * 4001}):
            candidate = {**self.candidate, **change}
            with self.subTest(change=repr(change)[:80]):
                with self.assertRaises(ValueError):
                    runner(self.pack, candidate, self.record)
        self.assertEqual(self.events, [])
        self.assertEqual(self.calls, [])

    def test_labels_at_every_pack_level_are_rejected_before_any_attempt(self):
        runner = self.runner()
        for scope, key, value in (
                ('pack', 'labels', {'C-0901': '9999.00'}),
                ('metadata', 'labels_loaded', True),
                ('metadata', 'expected_labels', {}),
                ('policy', 'expected_amount', '9999.00'),
                ('claim', 'checked_labels', 'DO-NOT-SEND'),
                ('claim', 'expectedAmount', '9999.00'),
                ('section', 'gold_answer', 'DO-NOT-SEND')):
            invalid = deepcopy(self.pack)
            target = {'pack': invalid, 'metadata': invalid['metadata'], 'policy': invalid['policy'],
                      'claim': invalid['claims'][0], 'section': invalid['claims'][0]['sections'][0]}[scope]
            target[key] = value
            with self.subTest(scope=scope, key=key):
                with self.assertRaises(ValueError):
                    runner(invalid, self.candidate, self.record)
        self.assertEqual(self.events, [])
        self.assertEqual(self.calls, [])

    def test_sending_callback_failure_cancels_batch_before_network(self):
        error = RuntimeError('durable Sending write failed')

        def reject(*args, **kwargs):
            raise error

        with self.assertRaises(RuntimeError) as caught:
            self.runner()(self.pack, self.candidate, reject)
        self.assertIs(caught.exception, error)
        self.assertEqual(self.calls, [])

    def test_recording_callback_failure_preserves_exception_and_never_sends_next_claim(self):
        error = RuntimeError('durable observation write failed')

        def reject_after_request(claim_id, phase, observation=None, usage=None):
            self.record(claim_id, phase, observation, usage)
            if phase == 'Recorded':
                raise error

        with self.assertRaises(RuntimeError) as caught:
            self.runner()(self.pack, self.candidate, reject_after_request)
        self.assertIs(caught.exception, error)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual([event[1] for event in self.events], ['Sending', 'Recorded'])

    def test_provider_failure_records_blocking_observation_without_retry_or_parser_fallback(self):
        self.pack['claims'][0].update(claimed_amount='9999.00', scheduled_departure='22:22', rooming_guests=999)

        def timeout(request):
            raise httpx.ReadTimeout('private provider response unknown', request=request)

        result = self.runner(timeout)(self.pack, self.candidate, self.record)
        self.assertEqual(result['usage']['external_calls'], 20)
        self.assertEqual(result['usage']['retries'], 0)
        self.assertEqual(result['usage']['unknown_input_token_calls'], 20)
        self.assertTrue(all(item['calculated_amount'] is None for item in result['claims']))
        recorded = self.events[1]
        self.assertIsNone(recorded[2]['claimed_amount'])
        self.assertIn('AI_PROVIDER_FAILURE', recorded[2]['issues'])
        self.assertNotIn('private provider response unknown', json.dumps(result))


if __name__ == '__main__':
    unittest.main()
