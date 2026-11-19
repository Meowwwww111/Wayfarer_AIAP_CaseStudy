"""Independent exact-cent examples for the fictional tour allowance rules."""
from copy import deepcopy
import unittest

try:
    from poc.wayfarer_workflow.rules import calculate_batch, calculate_claim
except ImportError:
    calculate_batch = calculate_claim = None


def policy():
    return {
        "version": "fictional-policy-v1",
        "daily_rates": {
            "AS": {"staff": "70.00", "freelancer": "60.00"},
            "AU": {"staff": "85.00", "freelancer": "70.00"},
            "EU": {"staff": "95.00", "freelancer": "80.00"},
        },
        "midnight_amount": "60.00", "large_group_amount": "100.00",
    }


def claim(**changes):
    result = {
        "claim_id": "C-arbitrary-alpha", "tour_code": "TOUR-alpha",
        "tour_leader_id": "TL-alpha", "days": 3, "region": "AS",
        "hr_status": "staff", "scheduled_departure": "12:00",
        "rooming_guests": 20, "claimed_amount": "210.00",
        "ops_status": None, "ops_daily_rate": None, "ops_total": None,
        "replaces_claim_id": None, "issues": [],
        "citations": [{"field": "days", "document": "assignments.csv", "page": 1, "quote": "3D"}],
        "input_fingerprint": "a" * 64,
    }
    result.update(changes)
    return result


class WorkflowRuleTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(calculate_claim, "pure allowance rules are missing")

    def test_base_daily_amount_and_original_evidence_are_preserved(self):
        source = claim()
        result = calculate_claim(source, policy())
        self.assertEqual(result["status"], "ReviewReady")
        self.assertEqual(result["calculated_amount"], "210.00")
        self.assertEqual(result["delta"], "0.00")
        self.assertEqual(result["reasons"], [])
        self.assertEqual(result["input_fingerprint"], "a" * 64)
        self.assertEqual(result["citations"], source["citations"])
        result["citations"][0]["quote"] = "changed"
        self.assertEqual(source["citations"][0]["quote"], "3D")

    def test_scheduled_outbound_midnight_window_has_exact_boundaries(self):
        for departure, expected in [("00:00", "270.00"), ("05:59", "270.00"), ("06:00", "210.00"), ("23:59", "210.00")]:
            with self.subTest(departure=departure):
                result = calculate_claim(claim(scheduled_departure=departure), policy())
                self.assertEqual(result["calculated_amount"], expected)

    def test_large_group_uses_guests_excluding_leader_and_is_once_per_tour(self):
        for guests, expected in [(30, "210.00"), (31, "310.00"), (60, "310.00")]:
            with self.subTest(guests=guests):
                result = calculate_claim(claim(rooming_guests=guests), policy())
                self.assertEqual(result["calculated_amount"], expected)

    def test_midnight_and_large_group_are_added_once(self):
        result = calculate_claim(claim(days=8, scheduled_departure="02:15", rooming_guests=31), policy())
        self.assertEqual(result["calculated_amount"], "720.00")

    def test_region_and_employment_rates_are_selected_independently(self):
        for region, status, expected in [("AS", "freelancer", "180.00"), ("AU", "staff", "255.00"), ("AU", "freelancer", "210.00"), ("EU", "staff", "285.00"), ("EU", "freelancer", "240.00")]:
            with self.subTest(region=region, status=status):
                self.assertEqual(calculate_claim(claim(region=region, hr_status=status), policy())["calculated_amount"], expected)

    def test_decimal_arithmetic_does_not_use_binary_float(self):
        rates = policy()
        rates["daily_rates"]["AS"]["staff"] = "0.10"
        result = calculate_claim(claim(claimed_amount="0.30"), rates)
        self.assertEqual((result["calculated_amount"], result["delta"]), ("0.30", "0.00"))

    def test_large_decimal_values_are_not_rounded_by_context(self):
        result = calculate_claim(claim(ops_daily_rate="1234567890123456789012345678.91"), policy())
        self.assertEqual(result["calculated_amount"], "3703703670370370367037037036.73")

    def test_both_overclaim_and_underclaim_are_flagged(self):
        for claimed, delta in [("220.00", "-10.00"), ("200.00", "10.00")]:
            with self.subTest(claimed=claimed):
                result = calculate_claim(claim(claimed_amount=claimed), policy())
                self.assertEqual(result["status"], "ReviewReady")
                self.assertEqual(result["delta"], delta)
                self.assertIn("CLAIM_AMOUNT_MISMATCH", result["reasons"])

    def test_ops_status_overrides_hr_with_review_flag(self):
        result = calculate_claim(claim(ops_status="freelancer"), policy())
        self.assertEqual(result["calculated_amount"], "180.00")
        self.assertIn("OPS_AMENDMENT_REVIEW", result["reasons"])
        self.assertEqual(result["status"], "ReviewReady")

    def test_authoritative_ops_status_does_not_require_the_replaced_hr_value(self):
        for hr_status in (None, "unknown"):
            with self.subTest(hr_status=hr_status):
                result = calculate_claim(claim(hr_status=hr_status, ops_status="freelancer"), policy())
                self.assertEqual(result["status"], "ReviewReady")
                self.assertEqual(result["calculated_amount"], "180.00")

    def test_authoritative_ops_rate_does_not_require_a_sheet_rate(self):
        amended_policy = policy()
        amended_policy["daily_rates"] = {}
        result = calculate_claim(claim(ops_daily_rate="72.35"), amended_policy)
        self.assertEqual(result["calculated_amount"], "217.05")
        self.assertIn("OPS_AMENDMENT_REVIEW", result["reasons"])

    def test_missing_or_malformed_evidence_citations_block_calculation(self):
        for citations in (None, [], ["not a citation"], [{"field": "days", "document": "assignments.csv", "page": True, "quote": "3D"}], [{"field": "days", "document": "assignments.csv", "page": 0, "quote": "3D"}]):
            with self.subTest(citations=citations):
                result = calculate_claim(claim(citations=citations), policy())
                self.assertEqual(result["status"], "NeedsInformation")
                self.assertIsNone(result["calculated_amount"])

    def test_nonpaginated_references_allow_null_page_but_pdf_requires_physical_page(self):
        for document, expected in [("assignments.csv", "ReviewReady"), ("rates.xlsx", "ReviewReady"), ("policy.md", "ReviewReady"), ("policy.docx", "ReviewReady"), ("claim.pdf", "NeedsInformation")]:
            with self.subTest(document=document):
                source = claim(citations=[{"field": "days", "document": document, "page": None, "quote": "3D"}])
                self.assertEqual(calculate_claim(source, policy())["status"], expected)

    def test_ops_offsheet_rate_and_total_overrides_follow_guide(self):
        rate = calculate_claim(claim(ops_daily_rate="72.35"), policy())
        self.assertEqual(rate["calculated_amount"], "217.05")
        total = calculate_claim(claim(ops_status="freelancer", ops_daily_rate="72.35", ops_total="234.56", scheduled_departure="01:00", rooming_guests=31), policy())
        self.assertEqual((total["calculated_amount"], total["delta"]), ("234.56", "24.56"))
        self.assertIn("OPS_AMENDMENT_REVIEW", total["reasons"])

    def test_explicit_zero_ops_total_is_an_override(self):
        result = calculate_claim(claim(ops_total="0.00"), policy())
        self.assertEqual(result["calculated_amount"], "0.00")
        self.assertIn("OPS_AMENDMENT_REVIEW", result["reasons"])

    def test_missing_material_inputs_never_become_zero_success(self):
        for field in ["days", "region", "hr_status", "scheduled_departure", "rooming_guests", "claimed_amount", "tour_leader_id", "input_fingerprint"]:
            with self.subTest(field=field):
                source = claim()
                source.pop(field)
                result = calculate_claim(source, policy())
                self.assertEqual(result["status"], "NeedsInformation")
                self.assertIsNone(result["calculated_amount"])
                self.assertIsNone(result["delta"])
                self.assertTrue(result["reasons"])

    def test_malformed_and_coercive_values_block_calculation(self):
        for changes in [{"days": True}, {"days": "3"}, {"days": 0}, {"days": -1}, {"rooming_guests": True}, {"rooming_guests": -1}, {"region": "UNKNOWN"}, {"hr_status": "unknown"}, {"scheduled_departure": "24:00"}, {"scheduled_departure": "5:00"}, {"claimed_amount": 210.0}, {"claimed_amount": True}, {"claimed_amount": "NaN"}, {"claimed_amount": "-1.00"}, {"claimed_amount": "210.001"}, {"ops_daily_rate": 72.35}, {"ops_daily_rate": "72.351"}, {"ops_status": "unknown"}, {"input_fingerprint": "raw private text"}]:
            with self.subTest(changes=changes):
                result = calculate_claim(claim(**changes), policy())
                self.assertEqual(result["status"], "NeedsInformation")
                self.assertIsNone(result["calculated_amount"])

    def test_missing_and_malformed_policy_blocks_instead_of_defaulting(self):
        for broken in [None, {}, {**policy(), "version": None}, {**policy(), "midnight_amount": None}, {**policy(), "large_group_amount": True}, {**policy(), "daily_rates": {}}]:
            with self.subTest(policy=broken):
                result = calculate_claim(claim(), broken)
                self.assertEqual(result["status"], "NeedsInformation")
                self.assertIsNone(result["calculated_amount"])

    def test_existing_evidence_issues_block_and_untrusted_messages_are_not_echoed(self):
        result = calculate_claim(claim(issues=["MISSING_BOARDING_PASS"]), policy())
        self.assertEqual(result["status"], "NeedsInformation")
        self.assertIn("MISSING_BOARDING_PASS", result["reasons"])
        invalid = calculate_claim(claim(issues=["private message with passenger values"]), policy())
        self.assertEqual(invalid["status"], "NeedsInformation")
        self.assertNotIn("private message", str(invalid["reasons"]))

    def test_claim_and_policy_are_not_mutated(self):
        source, rates = claim(), policy()
        before = deepcopy((source, rates))
        calculate_batch([source], rates)
        self.assertEqual((source, rates), before)

    def test_corrected_claim_supersedes_previous_for_same_tour(self):
        old = claim(claim_id="C-original")
        replacement = claim(claim_id="C-corrected", replaces_claim_id="C-original", claimed_amount="200.00")
        result = calculate_batch([old, replacement], policy())
        self.assertEqual([row["status"] for row in result], ["Superseded", "ReviewReady"])
        self.assertEqual([row["calculated_amount"] for row in result], ["0.00", "210.00"])
        self.assertEqual(result[0]["delta"], "-210.00")

    def test_valid_replacement_chain_has_only_one_payable_claim(self):
        claims = [claim(claim_id="C-first"), claim(claim_id="C-second", replaces_claim_id="C-first"), claim(claim_id="C-third", replaces_claim_id="C-second")]
        result = calculate_batch(claims, policy())
        self.assertEqual([row["calculated_amount"] for row in result], ["0.00", "0.00", "210.00"])

    def test_same_tour_duplicates_without_replacement_block_every_claim(self):
        result = calculate_batch([claim(claim_id="C-one"), claim(claim_id="C-two")], policy())
        self.assertEqual([row["status"] for row in result], ["NeedsInformation", "NeedsInformation"])
        self.assertTrue(all(row["calculated_amount"] is None for row in result))
        self.assertTrue(all("DUPLICATE_TOUR_CLAIMS" in row["reasons"] for row in result))

    def test_unknown_self_future_and_cross_tour_replacement_are_blocked(self):
        examples = [
            [claim(replaces_claim_id="C-missing")],
            [claim(replaces_claim_id="C-arbitrary-alpha")],
            [claim(claim_id="C-later", replaces_claim_id="C-earlier"), claim(claim_id="C-earlier")],
            [claim(claim_id="C-original", tour_code="TOUR-other"), claim(replaces_claim_id="C-original")],
        ]
        for records in examples:
            with self.subTest(records=records):
                result = calculate_batch(records, policy())
                amended = next(row for row in result if row["claim_id"] == records[0 if len(records) == 1 or records[0].get("replaces_claim_id") else 1]["claim_id"])
                self.assertEqual(amended["status"], "NeedsInformation")
                self.assertIsNone(amended["calculated_amount"])

    def test_cycles_and_replacement_branches_never_supersede_into_payment(self):
        examples = [
            [claim(claim_id="C-one", replaces_claim_id="C-two"), claim(claim_id="C-two", replaces_claim_id="C-one")],
            [claim(claim_id="C-one"), claim(claim_id="C-two", replaces_claim_id="C-one"), claim(claim_id="C-three", replaces_claim_id="C-one")],
        ]
        for records in examples:
            with self.subTest(records=records):
                result = calculate_batch(records, policy())
                self.assertTrue(all(row["status"] == "NeedsInformation" for row in result))
                self.assertTrue(all(row["calculated_amount"] is None for row in result))

    def test_duplicate_claim_identity_is_blocked_even_across_different_tours(self):
        result = calculate_batch([claim(), claim(tour_code="TOUR-other")], policy())
        self.assertTrue(all(row["status"] == "NeedsInformation" for row in result))
        self.assertTrue(all("DUPLICATE_CLAIM_ID" in row["reasons"] for row in result))

    def test_single_claim_cannot_assert_its_own_replacement_link(self):
        result = calculate_claim(claim(replaces_claim_id="C-prior"), policy())
        self.assertEqual(result["status"], "NeedsInformation")
        self.assertIn("REPLACEMENT_RECONCILIATION_REQUIRED", result["reasons"])


if __name__ == "__main__":
    unittest.main()
