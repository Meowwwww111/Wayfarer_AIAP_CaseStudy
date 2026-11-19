"""Authoritative intake verifies source custody and independently computed money."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from eval.fixtures.harness_example import trusted_pack_fixture
from poc.wayfarer_workflow.authority import PackAuthority, validate_api_candidate
from poc.wayfarer_workflow.runner import build_batch
from poc.wayfarer_workflow.rules import calculate_batch
from poc.wayfarer_workflow.store import WorkflowError, fingerprint


class HarnessAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.pack = trusted_pack_fixture()
        self.authority = PackAuthority(self.pack)
        self.batch = build_batch(self.pack)

    def test_admission_recomputes_exact_amounts_and_owns_context(self):
        result = self.authority.admit(self.batch)
        self.assertEqual([c['calculated_amount'] for c in result['claims']], ['350.00', '420.00'])
        self.assertEqual(result['context'], self.authority.context())
        self.assertTrue(result['context']['policy_approved'])
        self.assertEqual(result['context']['currency'], 'SGD')
        self.assertEqual(result['context']['applicability'], 'pack_bound')
        self.assertEqual(set(result['context']), {'policy', 'policy_version', 'policy_digest',
            'policy_approved', 'hr_version', 'hr_digest', 'hr_statuses', 'evidence_version',
            'currency', 'rounding', 'classification', 'applicability'})
        result['context']['policy']['daily_rates']['AS']['staff'] = '999.00'
        self.assertEqual(self.authority.context()['policy']['daily_rates']['AS']['staff'], '70.00')

    def test_caller_mutation_cannot_change_trusted_pack_custody(self):
        self.pack['claims'][0]['ops_total'] = '999.00'
        self.pack['policy']['daily_rates']['AS']['staff'] = '999.00'
        self.assertEqual(self.authority.admit(self.batch)['claims'][0]['calculated_amount'], '350.00')

    def test_precomputed_amount_status_delta_line_items_and_reasons_are_untrusted(self):
        for key, value in [('calculated_amount', '999.00'), ('status', 'Approved'),
                           ('delta', '649.00'), ('line_items', []), ('reasons', ['MODEL_APPROVED'])]:
            with self.subTest(key=key):
                batch = deepcopy(self.batch)
                batch['claims'][0][key] = value
                with self.assertRaisesRegex(WorkflowError, 'RESULT_MISMATCH'):
                    self.authority.admit(batch)

    def test_unknown_and_model_authority_fields_are_rejected(self):
        for location in ('batch', 'input', 'result', 'citation'):
            with self.subTest(location=location):
                batch = deepcopy(self.batch)
                targets = {'batch': batch, 'input': batch['inputs'][0],
                           'result': batch['claims'][0], 'citation': batch['inputs'][0]['citations'][0]}
                targets[location]['approved'] = True
                with self.assertRaisesRegex(WorkflowError, 'INVALID_BATCH|INVALID_INPUT|INVALID_CITATION'):
                    self.authority.admit(batch)

    def test_policy_source_and_hr_versions_bind_to_host_context(self):
        for kind in ('source', 'policy', 'hr_version', 'evidence_version', 'policy_digest', 'policy_approved'):
            with self.subTest(kind=kind):
                batch = deepcopy(self.batch)
                if kind == 'source':
                    batch['source_sha256'] = '0' * 64
                elif kind == 'policy':
                    batch['policy']['version'] = 'another-v9'
                else:
                    batch['context'] = self.authority.context()
                    batch['context'][kind] = False if kind == 'policy_approved' else 'stale'
                with self.assertRaisesRegex(WorkflowError, 'STALE_CONTEXT|SOURCE_MISMATCH|POLICY_MISMATCH'):
                    self.authority.admit(batch)

    def test_cross_claim_and_fabricated_coordinates_are_rejected(self):
        for kind in ('claim', 'page', 'quote'):
            with self.subTest(kind=kind):
                batch = deepcopy(self.batch)
                cite = batch['inputs'][0]['citations'][0]
                if kind == 'claim': cite['document'] = 'claims/C-TEST-B/claim.pdf'
                if kind == 'page': cite['page'] = 99
                if kind == 'quote': cite['quote'] = 'Total claimed S$999.00'
                batch['claims'] = calculate_batch(batch['inputs'], batch['policy'])
                with self.assertRaisesRegex(WorkflowError, 'INVALID_CITATION'):
                    self.authority.admit(batch)

    def test_real_quote_does_not_support_arbitrary_amount(self):
        batch = deepcopy(self.batch)
        batch['inputs'][0]['claimed_amount'] = '999.00'
        batch['inputs'][0]['input_fingerprint'] = fingerprint(batch['inputs'][0])
        batch['claims'] = calculate_batch(batch['inputs'], batch['policy'])
        with self.assertRaisesRegex(WorkflowError, 'UNSUPPORTED_VALUE'):
            self.authority.admit(batch)

    def test_a_correct_value_cannot_be_cited_to_a_different_source_field(self):
        batch = deepcopy(self.batch)
        cite = batch['inputs'][0]['citations'][0]
        cite.update(document='claims/C-TEST-A/rooming.pdf', quote='Total 19 guests')
        batch['claims'] = calculate_batch(batch['inputs'], batch['policy'])
        with self.assertRaisesRegex(WorkflowError, 'UNSUPPORTED_VALUE'):
            self.authority.admit(batch)

    def test_an_explicit_ops_amendment_cannot_be_omitted_into_default_payment(self):
        source = self.pack['claims'][0]
        section = source['sections'][0]
        section['text'] += '\nDaily rate S$60.00 [amended by Ops, was 70.00]'
        source['ops_daily_rate'] = '60.00'
        source['citations'].append({'field': 'ops_daily_rate', 'document': section['document'],
                                    'page': 1, 'quote': 'S$60.00 [amended by Ops, was 70.00]'})
        authority = PackAuthority(self.pack)
        batch = build_batch(self.pack)
        batch['inputs'][0]['ops_daily_rate'] = None
        batch['claims'] = calculate_batch(batch['inputs'], batch['policy'])
        with self.assertRaisesRegex(WorkflowError, 'MISSING_SOURCE_ISSUES'):
            authority.admit(batch)

    def test_assignment_identity_and_hr_status_cannot_be_selected_by_model(self):
        for field, value in [('days', 365), ('hr_status', 'freelancer'),
                             ('tour_code', 'AS-OTHER'), ('tour_leader_id', 'TL-OTHER'),
                             ('region', 'EU'), ('replaces_claim_id', 'C-TEST-B')]:
            with self.subTest(field=field):
                batch = deepcopy(self.batch)
                batch['inputs'][0][field] = value
                batch['claims'] = calculate_batch(batch['inputs'], batch['policy'])
                with self.assertRaisesRegex(WorkflowError, 'SOURCE_MISMATCH'):
                    self.authority.admit(batch)

    def test_source_blockers_cannot_be_removed(self):
        self.pack['claims'][0]['issues'] = ['CONFLICTING_ROOMING_TOTALS']
        authority = PackAuthority(self.pack)
        batch = build_batch(self.pack)
        batch['inputs'][0]['issues'] = []
        batch['claims'] = calculate_batch(batch['inputs'], batch['policy'])
        with self.assertRaisesRegex(WorkflowError, 'MISSING_SOURCE_ISSUES'):
            authority.admit(batch)

    def test_missing_observations_remain_blocked_without_parser_fallback(self):
        batch = deepcopy(self.batch)
        batch['inputs'][0]['rooming_guests'] = None
        batch['inputs'][0]['issues'] = ['AI_MISSING_ROOMING_GUESTS']
        batch['claims'] = calculate_batch(batch['inputs'], batch['policy'])
        result = self.authority.admit(batch)
        self.assertIsNone(result['inputs'][0]['rooming_guests'])
        self.assertEqual(result['claims'][0]['status'], 'NeedsInformation')

    def test_legacy_saved_predictions_ignore_code_hash_but_not_data_hash(self):
        self.batch['code_sha256'] = '9' * 64
        self.assertEqual(self.authority.admit(self.batch)['claims'][0]['calculated_amount'], '350.00')

    def test_malformed_fingerprint_cannot_promote_a_blocked_supplied_result(self):
        self.batch['inputs'][0]['input_fingerprint'] = None
        self.batch['claims'] = calculate_batch(self.batch['inputs'], self.batch['policy'])
        with self.assertRaisesRegex(WorkflowError, 'INVALID_INPUT'):
            self.authority.admit(self.batch)

    def test_duplicate_and_unknown_claim_identity_is_rejected(self):
        for value in ('C-TEST-B', 'C-UNKNOWN'):
            batch = deepcopy(self.batch)
            batch['inputs'][0]['claim_id'] = value
            with self.assertRaisesRegex(WorkflowError, 'INVALID_BATCH|SOURCE_MISMATCH'):
                self.authority.admit(batch)

    def test_omitting_a_duplicate_tour_peer_cannot_make_a_claim_reviewable(self):
        self.pack['claims'][1]['tour_code'] = self.pack['claims'][0]['tour_code']
        authority = PackAuthority(self.pack)
        batch = build_batch(self.pack)
        self.assertEqual([c['status'] for c in batch['claims']], ['NeedsInformation', 'NeedsInformation'])
        batch['inputs'] = batch['inputs'][:1]
        batch['claims'] = calculate_batch(batch['inputs'], batch['policy'])
        self.assertEqual(batch['claims'][0]['status'], 'ReviewReady')
        with self.assertRaisesRegex(WorkflowError, 'INCOMPLETE_CLAIM_FAMILY'):
            authority.admit(batch)

    def test_a_unique_tour_can_be_admitted_without_other_tour_families(self):
        self.batch['inputs'] = self.batch['inputs'][:1]
        self.batch['claims'] = self.batch['claims'][:1]
        result = self.authority.admit(self.batch)
        self.assertEqual([c['claim_id'] for c in result['inputs']], ['C-TEST-A'])
        self.assertEqual(result['claims'][0]['calculated_amount'], '350.00')

    def correction_family(self):
        first, second = self.pack['claims']
        first['tour_code'] = second['tour_code']
        first['replaces_claim_id'] = second['claim_id']
        section = first['sections'][0]
        quote = 'Replaces C-TEST-B'
        section['text'] += '\n' + quote
        first['citations'].append({'field': 'replaces_claim_id', 'document': section['document'],
                                   'page': 1, 'quote': quote})
        self.pack['claims'] = [second, first]
        return PackAuthority(self.pack), build_batch(self.pack)

    def test_correction_chains_follow_trusted_pack_order_and_compare_results_by_identity(self):
        authority, batch = self.correction_family()
        batch['inputs'].reverse()
        batch['claims'].reverse()
        result = authority.admit(batch)
        self.assertEqual([c['claim_id'] for c in result['inputs']], ['C-TEST-B', 'C-TEST-A'])
        self.assertEqual([c['claim_id'] for c in result['claims']], ['C-TEST-B', 'C-TEST-A'])
        self.assertEqual([c['status'] for c in result['claims']], ['Superseded', 'ReviewReady'])
        self.assertEqual([c['calculated_amount'] for c in result['claims']], ['0.00', '350.00'])

    def test_caller_reordering_cannot_change_reconciliation_results(self):
        authority, batch = self.correction_family()
        batch['inputs'].reverse()
        batch['claims'] = calculate_batch(batch['inputs'], batch['policy'])
        with self.assertRaisesRegex(WorkflowError, 'RESULT_MISMATCH'):
            authority.admit(batch)


class OriginalApiAdapterTests(unittest.TestCase):
    def setUp(self):
        from poc.wayfarer_ai.contracts import validate_bundle
        from poc.wayfarer_ai.evidence import EvidenceBroker
        from poc.wayfarer_ai.pipeline import process_request
        self.bundle = validate_bundle(json.loads(Path('eval/fixtures/normal.json').read_text()))
        self.request = self.bundle.request
        self.broker = EvidenceBroker(self.bundle)
        self.candidate = process_request(self.request, self.broker)
        self.source = deepcopy(trusted_pack_fixture()['claims'][1])
        self.source.update(claim_id=self.request.claimId, tour_leader_id='TL-SYN-001',
                           tour_code='TOUR-SYN-001', days=5, rooming_guests=12,
                           scheduled_departure='10:00')
        self.policy = trusted_pack_fixture()['policy']
        self.versions = PackAuthority(trusted_pack_fixture()).context()
        self.versions['hr_statuses'] = {'TL-SYN-001': 'staff'}
        self.versions['hr_digest'] = fingerprint(self.versions['hr_statuses'])
        self.versions['request'] = self.request.model_dump(mode='json')

    def test_original_candidate_passes_existing_validator_before_normalization(self):
        result = validate_api_candidate(self.candidate, self.request, self.broker,
                                        self.source, self.policy, self.versions)
        self.assertEqual(result['claim_id'], self.request.claimId)
        self.assertEqual(result['claimed_amount'], '420.00')
        self.assertEqual(result['scheduled_departure'], '10:00')
        self.assertNotIn('calculated_amount', result)
        self.assertNotIn('approved', result)

    def test_api_unknown_authority_field_wrong_claim_or_stale_request_is_rejected(self):
        from poc.wayfarer_ai.errors import BoundaryError
        for kind in ('approval', 'claim', 'stale'):
            with self.subTest(kind=kind):
                candidate = deepcopy(self.candidate)
                versions = deepcopy(self.versions)
                if kind == 'approval': candidate['approved'] = True
                if kind == 'claim': candidate['claimId'] = 'OTHER'
                if kind == 'stale': versions['request']['claimVersion'] += 1
                with self.assertRaises((WorkflowError, BoundaryError)):
                    validate_api_candidate(candidate, self.request, self.broker,
                                           self.source, self.policy, versions)

    def test_api_policy_hr_and_rounding_must_match_authoritative_source_context(self):
        for kind in ('hr', 'policy', 'rounding'):
            with self.subTest(kind=kind):
                versions = deepcopy(self.versions)
                if kind == 'hr':
                    versions['hr_statuses']['TL-SYN-001'] = 'freelancer'
                    versions['hr_digest'] = fingerprint(versions['hr_statuses'])
                elif kind == 'policy':
                    versions['policy']['version'] = 'wrong-v9'
                else:
                    versions['rounding'] = 'round_up'
                with self.assertRaisesRegex(WorkflowError, 'STALE_CONTEXT|SOURCE_MISMATCH'):
                    validate_api_candidate(self.candidate, self.request, self.broker,
                                           self.source, self.policy, versions)

    def test_existing_azure_versions_dispatch_without_provider_calls(self):
        from poc.wayfarer_ai import contracts
        from poc.wayfarer_ai.evidence import EvidenceBroker
        from poc.wayfarer_ai.admission import AdmittedDocument, PermittedEvidenceBroker
        from eval.tests.test_admission import AdmissionTests

        for version in ('1.1', '1.2', '1.3'):
            with self.subTest(version=version):
                bundle = self.bundle.model_dump(mode='json')
                request_data = bundle['request']
                configuration = {'1.1': 'azure-synthetic-v1', '1.2': 'azure-synthetic-unpriced-v1',
                                 '1.3': 'azure-permitted-v1'}[version]
                request_data.update(schemaVersion=version, promptVersion='azure-extraction-prompt-v1',
                                    configurationVersion=configuration)
                if version == '1.2':
                    request_data['spendPolicy'] = 'user_approved_unpriced'
                    request_data['limits']['maxCostUsd'] = None
                if version == '1.3':
                    request_data['processingContextRef'] = 'synthetic-context'
                    for category in ('evidenceRefs', 'policyRefs', 'hrRefs'):
                        for reference in request_data[category]: reference['origin'] = 'sanitized'
                    request = contracts.validate_request(request_data)
                    artifacts = {a['reference']['evidenceId']: a for a in bundle['artifacts']}

                    class Source:
                        def fetch(self, reference):
                            pages = artifacts[reference.evidenceId]['pages']
                            content = json.dumps(pages, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
                            return AdmittedDocument(reference, 'application/vnd.wayfarer.sections+json', content)

                    class Decoder:
                        def decode(self, document, allowed_pages):
                            return [contracts.EvidencePage.model_validate(page)
                                    for page in json.loads(document.content) if page['page'] in allowed_pages]

                    mock = AdmissionTests()
                    mock.setUp()
                    broker = PermittedEvidenceBroker(request, authority=mock.authority, source=Source(),
                                                     decoder=Decoder(), provider_fingerprint='a' * 64)
                else:
                    parsed = contracts.validate_bundle(bundle)
                    request, broker = parsed.request, EvidenceBroker(parsed)
                candidate = deepcopy(self.candidate)
                candidate.update(schemaVersion=version, promptVersion=request.promptVersion,
                                 configurationVersion=configuration, extractorVersion='azure-extractor-v1', usage={})
                if version == '1.3': candidate['processingContextRef'] = request.processingContextRef
                versions = deepcopy(self.versions)
                versions['request'] = request.model_dump(mode='json')
                result = validate_api_candidate(candidate, request, broker, self.source, self.policy, versions)
                self.assertEqual(result['claimed_amount'], '420.00')


if __name__ == '__main__':
    unittest.main()
