"""Replacement inference is source-bound, identity-bound and order-independent."""
from copy import deepcopy
import unittest
from eval.fixtures.harness_example import trusted_pack_fixture
from poc.wayfarer_workflow.families import reconcile_family
from poc.wayfarer_intake.normalize import _document_identity_ids


class ClaimFamilyTests(unittest.TestCase):
    def setUp(self):
        pack = trusted_pack_fixture()
        self.policy = pack['policy']
        self.original = deepcopy(pack['claims'][0])
        self.correction = deepcopy(self.original)
        self.correction['claim_id'] = 'C-FUTURE-CORRECTION'
        self.correction['issues'] = ['AMBIGUOUS_CORRECTION', 'AI_UNRESOLVED_REPLACEMENT']
        self.correction['citations'].append({'field': 'replaces_claim_id', 'document': 'claim.pdf', 'page': 1,
                                             'quote': 'Please use this claim instead of the one I sent earlier.'})

    def test_implicit_correction_works_in_either_arrival_order(self):
        for claims in ([self.original, self.correction], [self.correction, self.original]):
            results = reconcile_family(claims, self.policy)
            self.assertEqual(results[self.original['claim_id']]['status'], 'Superseded')
            self.assertEqual(results[self.original['claim_id']]['calculated_amount'], '0.00')
            self.assertEqual(results[self.correction['claim_id']]['status'], 'ReviewReady')
        self.assertIsNone(self.correction['replaces_claim_id'])

    def test_two_possible_originals_remain_ambiguous(self):
        third = deepcopy(self.original)
        third['claim_id'] = 'C-OTHER'
        results = reconcile_family([third, self.correction, self.original], self.policy)
        self.assertTrue(all(r['calculated_amount'] is None for r in results.values()))

    def test_correction_heading_without_replacement_prose_is_not_enough(self):
        self.correction['citations'] = self.original['citations']
        results = reconcile_family([self.original, self.correction], self.policy)
        self.assertTrue(all(r['calculated_amount'] is None for r in results.values()))

    def test_rate_amendment_is_not_a_replacement_instruction(self):
        self.correction['citations'][-1]['quote'] = 'Use the amended rate instead of 60.'
        results = reconcile_family([self.original, self.correction], self.policy)
        self.assertTrue(all(r['calculated_amount'] is None for r in results.values()))

    def test_different_leader_cannot_supersede_original(self):
        for explicit in (False, True):
            self.correction['tour_leader_id'] = 'OTHER'
            self.correction['replaces_claim_id'] = self.original['claim_id'] if explicit else None
            results = reconcile_family([self.original, self.correction], self.policy)
            self.assertTrue(all(r['calculated_amount'] is None for r in results.values()))

    def test_explicit_chain_is_ordered_by_links_not_ids(self):
        self.correction['replaces_claim_id'] = self.original['claim_id']
        third = deepcopy(self.correction)
        third['claim_id'] = 'C-FIRST-ALPHABETICALLY'
        third['replaces_claim_id'] = self.correction['claim_id']
        results = reconcile_family([third, self.correction, self.original], self.policy)
        self.assertEqual(results[third['claim_id']]['status'], 'ReviewReady')
        self.assertEqual(results[self.correction['claim_id']]['status'], 'Superseded')

    def test_cycle_cannot_produce_payable_amounts(self):
        self.original['replaces_claim_id'] = self.correction['claim_id']
        self.correction['replaces_claim_id'] = self.original['claim_id']
        results = reconcile_family([self.original, self.correction], self.policy)
        self.assertTrue(all(r['calculated_amount'] is None for r in results.values()))

    def test_replacement_reference_is_not_the_packet_identity(self):
        self.assertEqual(_document_identity_ids('Claim C-1200 replaces C-1199'), {'C-1200'})
        self.assertEqual(_document_identity_ids('Claim C-1200\nPlease use this instead of C-1199.'), {'C-1200'})
        self.assertEqual(_document_identity_ids('Claim C-1200\nUnrelated claim C-1300'), {'C-1200', 'C-1300'})
