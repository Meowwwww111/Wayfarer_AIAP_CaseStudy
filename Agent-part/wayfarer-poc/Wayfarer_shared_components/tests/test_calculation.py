"""Synthetic regression cases for Finance's monetary and missing-fact rules."""

import unittest
from decimal import Decimal

from pydantic import ValidationError

from wayfarer_core.calculation import ClaimFacts, calculate_claim
from wayfarer_core.references import money


class ExampleReferences:
    midnight_extra = Decimal("60.00")
    group_extra = Decimal("100.00")
    versions = {"test_rules": "synthetic-v1"}

    def lookup_tour(self, tour_code):
        return {"days": 5, "region": "Asia", "hr_status": "freelancer", "tour_leader_id": "TL-0001",
                "sources": {"tour": {"document": "tour_assignments.csv", "row": 2},
                            "hr": {"document": "hr_tour_leaders.csv", "row": 2}}}

    def rate_for(self, region, status):
        return {"amount": Decimal("70.00" if status == "staff" else "60.00"),
                "source": {"document": "master_rate_sheet.xlsx", "sheet": "Rates", "cell": "C6"}}


class CalculationChecks(unittest.TestCase):
    def setUp(self):
        self.references = ExampleReferences()
        self.base = {"claim_id": "C-0001", "tour_code": "AS-VNM-2608-A", "claimed_sgd": "300.00",
                     "scheduled_departure": "12:00", "flight_source": {"document": "C-0001/manifest.pdf", "page": 1},
                     "guest_count": 30, "guest_source": {"document": "C-0001/rooming.pdf", "page": 1},
                     "supporting_documents_complete": True}

    def result(self, **changes):
        return calculate_claim(ClaimFacts.model_validate({**self.base, **changes}), self.references)

    def test_midnight_window_boundaries(self):
        for departure, extra in [("00:00", "60.00"), ("05:59", "60.00"),
                                 ("06:00", "0.00"), ("23:55", "0.00")]:
            with self.subTest(departure=departure):
                self.assertEqual(self.result(scheduled_departure=departure)["post_midnight_sgd"], extra)

    def test_group_threshold_and_unclaimed_extra(self):
        self.assertEqual(self.result(guest_count=30)["calculated_sgd"], "300.00")
        result = self.result(guest_count=31)
        self.assertEqual(result["calculated_sgd"], "400.00")
        self.assertEqual(result["difference_sgd"], "100.00")

    def test_missing_guest_information_preserves_daily_component(self):
        result = self.result(guest_count=None, guest_source=None)
        self.assertIsNone(result["calculated_sgd"])
        self.assertIsNone(result["large_group_sgd"])
        self.assertEqual(result["daily_allowance_sgd"], "300.00")
        self.assertEqual(result["status"], "needs_information")

    def test_missing_flight_source_is_not_zero_allowance(self):
        result = self.result(flight_source=None)
        self.assertIsNone(result["calculated_sgd"])
        self.assertIsNone(result["post_midnight_sgd"])

    def test_missing_supporting_file_keeps_claim_pending(self):
        self.assertIsNone(self.result(supporting_documents_complete=False)["calculated_sgd"])

    def test_ops_status_overrides_hr_and_is_flagged(self):
        change = {"field": "status", "old_value": "Freelancer", "new_value": "Staff",
                  "source": {"document": "C-0001/claim.pdf", "page": 1}}
        result = self.result(ops_amendments=[change])
        self.assertEqual(result["hr_status"], "freelancer")
        self.assertEqual(result["applied_status"], "staff")
        self.assertEqual(result["calculated_sgd"], "350.00")
        self.assertEqual(result["flags"][0]["code"], "ops_amendment")

    def test_explicit_ops_rate_outside_rate_sheet_is_used(self):
        change = {"field": "daily_rate", "old_value": "60", "new_value": "75",
                  "source": {"document": "C-0001/claim.pdf", "page": 1}}
        result = self.result(ops_amendments=[change])
        self.assertEqual(result["calculated_sgd"], "375.00")
        self.assertEqual(result["sources"]["applied_rate"]["document"], "C-0001/claim.pdf")

    def test_amended_total_is_visible_with_recomputed_components(self):
        change = {"field": "total", "old_value": "300", "new_value": "325",
                  "source": {"document": "C-0001/claim.pdf", "page": 1}}
        result = self.result(ops_amendments=[change])
        self.assertEqual(result["calculated_sgd"], "325.00")
        self.assertEqual(result["recomputed_line_items_sgd"], "300.00")

    def test_replacement_requires_explicit_evidence(self):
        result = self.result(replaced_by="C-0002")
        self.assertIsNone(result["calculated_sgd"])
        confirmed = self.result(replaced_by="C-0002", replacement_source={"document": "C-0002/claim.pdf", "page": 1})
        self.assertEqual(confirmed["status"], "replaced")
        self.assertEqual(confirmed["calculated_sgd"], "0.00")

    def test_replacement_separates_history_from_current_payment_fields(self):
        confirmed = self.result(claimed_sgd="360.00", replaced_by="C-0002",
                                replacement_source={"document": "C-0002/claim.pdf", "page": 1})
        self.assertIsNone(confirmed["difference_sgd"])
        self.assertIsNone(confirmed["daily_allowance_sgd"])
        self.assertIsNone(confirmed["recomputed_line_items_sgd"])
        self.assertEqual(confirmed["claimed_sgd"], "360.00")
        self.assertEqual(confirmed["pre_replacement_calculation_sgd"], "300.00")
        self.assertEqual(confirmed["pre_replacement_difference_sgd"], "-60.00")
        self.assertEqual(confirmed["pre_replacement"]["daily_allowance_sgd"], "300.00")
        self.assertEqual([flag["code"] for flag in confirmed["flags"]], ["claim_replaced"])

    def test_schema_rejects_extra_or_wrongly_typed_inputs(self):
        for changes in [{"actual_departure": "00:40"}, {"guest_count": "31"}, {"scheduled_departure": "25:00"}]:
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                self.result(**changes)

    def test_unsupported_money_does_not_get_silently_rounded(self):
        for value in ["75.001", "NaN", "Infinity", "-1", "unknown"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                money(value)


if __name__ == "__main__":
    unittest.main()
