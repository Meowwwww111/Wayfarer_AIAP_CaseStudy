"""Optional model extraction against mock HTTP only; never read .env or labels."""
from copy import deepcopy
import gzip
import json
import unittest

import httpx

from poc.wayfarer_ai.azure_provider import AzureConfig

try:
    from poc.wayfarer_workflow.azure import AzureWorkflowExtractor
except ImportError:
    AzureWorkflowExtractor = None


FIELDS = ("claimed_amount", "scheduled_departure", "rooming_guests", "ops_status", "ops_daily_rate", "ops_total", "replaces_claim_id")
BASE_FIELDS = ("claimed_amount", "scheduled_departure", "rooming_guests")


def source_claim():
    return {
        "claim_id": "C-current", "tour_code": "AS-MOCK-UNIT", "tour_leader_id": "TL-mock",
        "days": 3, "region": "AS", "hr_status": "staff", "claimed_amount": "9999.99",
        "scheduled_departure": "22:22", "rooming_guests": 999,
        "ops_status": "staff", "ops_daily_rate": "7777.77", "ops_total": "8888.88",
        "replaces_claim_id": "C-parser-only", "issues": [],
        "citations": [{"field": "days", "document": "assignments.csv", "page": None, "quote": "3D2N"},
                      {"field": "claimed_amount", "document": "old.pdf", "page": 1, "quote": "9999.99"}],
        "input_fingerprint": "a" * 64,
        "checked_labels": "LABEL-MUST-NEVER-BE-SENT",
        "sections": [
            {"document": "claim.pdf", "page": 2, "kind": "claim", "text": "Claim form\nTotal claimed: S$345.67\n"},
            {"document": "manifest.pdf", "page": 1, "kind": "manifest", "text": "Scheduled departure: 05:59\n"},
            {"document": "rooming.pdf", "page": 1, "kind": "rooming", "text": "Guests in house: 31\n"},
        ],
    }


def valid_facts(*ops_fields):
    values = {
        "claimed_amount": ("345.67", "S1", "Total claimed: S$345.67"),
        "scheduled_departure": ("05:59", "S2", "Scheduled departure: 05:59"),
        "rooming_guests": (31, "S3", "Guests in house: 31"),
    }
    return {"facts": [{"field": field, "value": values.get(field, (None, None, None))[0],
                       "section": values.get(field, (None, None, None))[1],
                       "quote": values.get(field, (None, None, None))[2]} for field in (*BASE_FIELDS, *ops_fields)]}


def response(content=None, *, usage=True, tool_calls=None):
    message = {"role": "assistant", "content": json.dumps(valid_facts() if content is None else content), "refusal": None}
    if tool_calls is not None:
        message["tool_calls"] = tool_calls
    result = {"choices": [{"index": 0, "finish_reason": "stop", "message": message}]}
    if usage:
        result["usage"] = {"prompt_tokens": 120, "completion_tokens": 60, "total_tokens": 180}
    return httpx.Response(200, json=result)


class WorkflowAzureTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(AzureWorkflowExtractor, "optional safe-section Azure extractor is missing")
        self.calls = []

    def extractor(self, handler=None, **flags):
        def capture(request):
            self.calls.append(request)
            return handler(request) if handler else response()
        return AzureWorkflowExtractor(
            AzureConfig("https://resource.openai.azure.com", "mock-key-only", "mock-chat"),
            allow_external=flags.get("allow_external", True),
            allow_unpriced=flags.get("allow_unpriced", True),
            transport=httpx.MockTransport(capture))

    def test_model_values_replace_parser_answers_and_keep_reference_truth(self):
        source = source_claim()
        original = deepcopy(source)
        extractor = self.extractor()
        actual = extractor.extract(source)
        self.assertEqual((actual["claimed_amount"], actual["scheduled_departure"], actual["rooming_guests"]), ("345.67", "05:59", 31))
        self.assertEqual((actual["days"], actual["region"], actual["hr_status"]), (3, "AS", "staff"))
        self.assertIsNone(actual["ops_daily_rate"])
        self.assertIsNone(actual["replaces_claim_id"])
        self.assertEqual(actual["issues"], [])
        self.assertTrue(all(field in actual for field in FIELDS))
        self.assertEqual(source, original)
        self.assertEqual(len(actual["input_fingerprint"]), 64)
        citations = [citation for citation in actual["citations"] if citation["field"] == "claimed_amount"]
        self.assertEqual(citations, [{"field": "claimed_amount", "document": "claim.pdf", "page": 2, "quote": "Total claimed: S$345.67"}])
        self.assertEqual(extractor.usage["external_calls"], 1)
        self.assertEqual(extractor.usage["model_input_tokens"], 120)
        self.assertEqual(extractor.usage["model_output_tokens"], 60)
        self.assertIsNone(extractor.usage["external_provider_spend_usd"])

    def test_wire_contains_only_safe_sections_and_a_strict_bounded_schema(self):
        self.extractor().extract(source_claim())
        payload = json.loads(self.calls[0].content)
        self.assertLessEqual(payload["max_completion_tokens"], 1800)
        self.assertEqual(payload["model"], "mock-chat")
        self.assertEqual(payload["n"], 1)
        self.assertFalse(payload["stream"])
        self.assertFalse(payload["store"])
        self.assertNotIn("tools", payload)
        content = json.dumps(payload)
        for forbidden in ("9999.99", "22:22", "7777.77", "8888.88", "C-parser-only", "LABEL-MUST-NEVER-BE-SENT", "mock-key-only"):
            self.assertNotIn(forbidden, content)
        schema = payload["response_format"]["json_schema"]
        self.assertTrue(schema["strict"])
        fact = schema["schema"]["properties"]["facts"]["items"]
        self.assertFalse(fact["additionalProperties"])
        self.assertEqual(set(fact["required"]), {"field", "value", "section", "quote"})
        self.assertEqual(set(fact["properties"]["field"]["enum"]), set(BASE_FIELDS))
        fact_array = schema["schema"]["properties"]["facts"]
        self.assertEqual((fact_array["minItems"], fact_array["maxItems"]), (3, 3))
        self.assertEqual(json.loads(payload["messages"][1]["content"])["allowedFields"], list(BASE_FIELDS))
        self.assertLessEqual(self.calls[0].extensions["timeout"]["read"], 30)

    def test_both_explicit_flags_are_required_before_transport(self):
        for flags in ({"allow_external": False}, {"allow_unpriced": False}, {"allow_external": 1}, {"allow_unpriced": 1}):
            with self.subTest(flags=flags):
                extractor = self.extractor(**flags)
                actual = extractor.extract(source_claim())
                self.assertIn("AI_PROVIDER_DISABLED", actual["issues"])
                self.assertTrue(all(actual[field] is None for field in FIELDS))
                self.assertEqual(extractor.usage["external_calls"], 0)
        self.assertEqual(self.calls, [])

    def test_unsafe_or_oversized_sections_are_blocked_before_transport(self):
        for sections in ([], [{"document": "claim.pdf", "page": 1, "kind": "claim", "text": "Passport X1234567Q"}], [{"document": "claim.pdf", "page": 1, "kind": "claim", "text": "A" * 50001}], [{"document": "checked_claims.csv", "page": 1, "kind": "claim", "text": "Total: 999.00"}], [{"document": "../raw.pdf", "page": 1, "kind": "claim", "text": "Total: 999.00"}]):
            with self.subTest(section_count=len(sections)):
                source = source_claim()
                source["sections"] = sections
                actual = self.extractor().extract(source)
                self.assertIn("AI_UNSAFE_SECTIONS", actual["issues"])
                self.assertTrue(all(actual[field] is None for field in FIELDS))
                self.assertEqual(actual["sections"], [])
        self.assertEqual(self.calls, [])

    def test_fabricated_quote_handle_or_value_blocks_all_extraction(self):
        for changes in ({"quote": "Total claimed: S$9999.99"}, {"section": "S999"}, {"value": "345.68"}, {"value": 345.67}):
            with self.subTest(changes=changes):
                facts = valid_facts()
                facts["facts"][0].update(changes)
                extractor = self.extractor(lambda _: response(facts))
                actual = extractor.extract(source_claim())
                self.assertIn("AI_INVALID_MODEL_OUTPUT", actual["issues"])
                self.assertTrue(all(actual[field] is None for field in FIELDS))
                self.assertEqual(extractor.usage["model_input_tokens"], 120)

    def test_quote_kind_scope_prevents_using_claim_count_as_hotel_count(self):
        source = source_claim()
        source["sections"][0]["text"] += "Guests in house: 31\n"
        facts = valid_facts()
        facts["facts"][2]["section"] = "S1"
        actual = self.extractor(lambda _: response(facts)).extract(source)
        self.assertIn("AI_INVALID_MODEL_OUTPUT", actual["issues"])

    def test_every_field_is_required_exactly_once_and_unknown_authority_is_rejected(self):
        variants = []
        missing = valid_facts(); missing["facts"].pop(); variants.append(missing)
        duplicate = valid_facts(); duplicate["facts"][-1] = deepcopy(duplicate["facts"][0]); variants.append(duplicate)
        extra = valid_facts(); extra["approved"] = True; variants.append(extra)
        invalid = valid_facts(); invalid["facts"][0]["field"] = "calculated_amount"; variants.append(invalid)
        for facts in variants:
            with self.subTest(facts=facts):
                actual = self.extractor(lambda _: response(facts)).extract(source_claim())
                self.assertIn("AI_INVALID_MODEL_OUTPUT", actual["issues"])

    def test_null_required_value_remains_unknown_without_parser_fallback(self):
        facts = valid_facts()
        facts["facts"][0].update(value=None, section=None, quote=None)
        actual = self.extractor(lambda _: response(facts)).extract(source_claim())
        self.assertIsNone(actual["claimed_amount"])
        self.assertIn("AI_MISSING_CLAIMED_AMOUNT", actual["issues"])

    def test_explicit_ops_amendments_support_only_new_values(self):
        source = source_claim()
        source["sections"][0]["text"] += "freelancer [amended by Ops, was staff]\nDaily rate: S$72.35 [amended by Ops, was S$70.00]\nTotal S$234.56 [amended by Ops, was S$210.00]\n"
        facts = valid_facts("ops_status", "ops_daily_rate", "ops_total")
        for field, value, quote in (("ops_status", "freelancer", "freelancer [amended by Ops, was staff]"), ("ops_daily_rate", "72.35", "Daily rate: S$72.35 [amended by Ops, was S$70.00]"), ("ops_total", "234.56", "Total S$234.56 [amended by Ops, was S$210.00]")):
            next(fact for fact in facts["facts"] if fact["field"] == field).update(value=value, section="S1", quote=quote)
        actual = self.extractor(lambda _: response(facts)).extract(source)
        self.assertEqual((actual["ops_status"], actual["ops_daily_rate"], actual["ops_total"]), ("freelancer", "72.35", "234.56"))
        next(fact for fact in facts["facts"] if fact["field"] == "ops_daily_rate")["value"] = "70.00"
        self.assertIn("AI_INVALID_MODEL_OUTPUT", self.extractor(lambda _: response(facts)).extract(source)["issues"])

    def test_amended_rate_under_vertical_table_heading_keeps_exact_value_quote(self):
        source = source_claim()
        source["sections"][0]["text"] = ("Tour code\nTour name\nFrom\nTo\nDays\nRate (S$)\nAmount (S$)\n"
                                                "AS-EXAMPLE\nExample 3D2N\n1-Jan-27\n3-Jan-27\n3\n"
                                                "72.35 [amended by Ops, was 70.00]\n217.05\nTOTAL\n217.05\n")
        facts = valid_facts("ops_daily_rate")
        next(fact for fact in facts["facts"] if fact["field"] == "claimed_amount").update(value="217.05", quote="TOTAL\n217.05")
        next(fact for fact in facts["facts"] if fact["field"] == "ops_daily_rate").update(value="72.35", section="S1", quote="72.35 [amended by Ops, was 70.00]")
        actual = self.extractor(lambda _: response(facts)).extract(source)
        self.assertEqual(actual["ops_daily_rate"], "72.35")
        self.assertEqual(actual["issues"], [])
        self.assertEqual(next(citation for citation in actual["citations"] if citation["field"] == "ops_daily_rate")["quote"], "72.35 [amended by Ops, was 70.00]")

    def test_amended_rate_in_multiline_daily_allowance_formula_is_supported(self):
        source = source_claim()
        source["sections"][0]["text"] += "Daily allowance\n3 days x S$72.35 [amended by Ops, was S$70.00]\nS$217.05\n"
        facts = valid_facts("ops_daily_rate")
        next(fact for fact in facts["facts"] if fact["field"] == "ops_daily_rate").update(value="72.35", section="S1", quote="3 days x S$72.35 [amended by Ops, was S$70.00]")
        actual = self.extractor(lambda _: response(facts)).extract(source)
        self.assertEqual(actual["ops_daily_rate"], "72.35")
        self.assertEqual(actual["issues"], [])

    def test_amended_amount_column_cannot_masquerade_as_daily_rate(self):
        source = source_claim()
        source["sections"][0]["text"] = ("Days\nRate (S$)\nAmount (S$)\n3\n70.00\n"
                                                "210.00 [amended by Ops, was 200.00]\nTOTAL\n210.00\n")
        facts = valid_facts("ops_daily_rate")
        next(fact for fact in facts["facts"] if fact["field"] == "claimed_amount").update(value="210.00", quote="TOTAL\n210.00")
        next(fact for fact in facts["facts"] if fact["field"] == "ops_daily_rate").update(value="210.00", section="S1", quote="210.00 [amended by Ops, was 200.00]")
        actual = self.extractor(lambda _: response(facts)).extract(source)
        self.assertIn("AI_INVALID_MODEL_OUTPUT", actual["issues"])
        self.assertIn("AI_INVALID_RESPONSE_SCHEMA", actual["issues"])

    def test_failed_known_field_has_safe_enum_diagnostic_without_reply_text(self):
        for field, changes in (("scheduled_departure", {"value": "06:00"}),
                               ("rooming_guests", {"value": 32}),
                               ("claimed_amount", {"quote": "PRIVATE-UNSUPPORTED-QUOTE"})):
            with self.subTest(field=field):
                facts = valid_facts()
                next(fact for fact in facts["facts"] if fact["field"] == field).update(changes)
                actual = self.extractor(lambda _: response(facts)).extract(source_claim())
                self.assertIn("AI_INVALID_MODEL_OUTPUT", actual["issues"])
                self.assertIn("AI_INVALID_" + field.upper(), actual["issues"])
                self.assertNotIn("PRIVATE-UNSUPPORTED-QUOTE", json.dumps(actual))

    def test_malformed_reply_uses_safe_response_schema_diagnostic(self):
        actual = self.extractor(lambda _: response({"facts": "PRIVATE-INVALID-CONTENT"})).extract(source_claim())
        self.assertIn("AI_INVALID_MODEL_OUTPUT", actual["issues"])
        self.assertIn("AI_INVALID_RESPONSE_SCHEMA", actual["issues"])
        self.assertNotIn("PRIVATE-INVALID-CONTENT", json.dumps(actual))

    def test_compact_manifest_time_and_pax_rooming_abbreviations_are_supported(self):
        source = source_claim()
        source["sections"][1]["text"] = "STD 0000"
        source["sections"][2]["text"] = "pax: 21"
        facts = valid_facts()
        next(fact for fact in facts["facts"] if fact["field"] == "scheduled_departure").update(value="00:00", quote="STD 0000")
        next(fact for fact in facts["facts"] if fact["field"] == "rooming_guests").update(value=21, quote="pax: 21")
        actual = self.extractor(lambda _: response(facts)).extract(source)
        self.assertEqual((actual["scheduled_departure"], actual["rooming_guests"]), ("00:00", 21))

    def test_ops_values_without_an_explicit_amendment_marker_are_rejected(self):
        source = source_claim()
        source["sections"][0]["text"] += "Daily rate: S$72.35\n"
        facts = valid_facts("ops_daily_rate")
        next(fact for fact in facts["facts"] if fact["field"] == "ops_daily_rate").update(value="72.35", section="S1", quote="Daily rate: S$72.35")
        actual = self.extractor(lambda _: response(facts)).extract(source)
        self.assertIn("AI_INVALID_MODEL_OUTPUT", actual["issues"])

    def test_unresolved_material_ops_amendment_blocks_instead_of_using_hr_rate(self):
        source = source_claim()
        source["sections"][0]["text"] += "Daily rate: S$72.35 [amended by Ops, was S$70.00]\n"
        actual = self.extractor(lambda _: response(valid_facts("ops_daily_rate"))).extract(source)
        self.assertIsNone(actual["ops_daily_rate"])
        self.assertIn("AI_UNRESOLVED_OPS_AMENDMENT", actual["issues"])

    def test_unresolved_replacement_statement_does_not_silently_become_a_new_claim(self):
        source = source_claim()
        source["sections"][0]["text"] += "Corrected claim replaces the earlier form.\n"
        actual = self.extractor().extract(source)
        self.assertIsNone(actual["replaces_claim_id"])
        self.assertIn("AI_UNRESOLVED_REPLACEMENT", actual["issues"])

    def test_fractional_cent_source_amount_does_not_match_a_truncated_cent_value(self):
        source = source_claim()
        source["sections"][0]["text"] = "Total claimed: S$345.678\n"
        facts = valid_facts()
        facts["facts"][0]["quote"] = "Total claimed: S$345.678"
        actual = self.extractor(lambda _: response(facts)).extract(source)
        self.assertIn("AI_INVALID_MODEL_OUTPUT", actual["issues"])

    def test_total_amended_before_its_new_value_is_supported(self):
        source = source_claim()
        source["sections"][0]["text"] = "Total\n[amended by Ops, was S$210.00]\nS$234.56\n"
        facts = valid_facts("ops_total")
        for field in ("claimed_amount", "ops_total"):
            next(fact for fact in facts["facts"] if fact["field"] == field).update(value="234.56", section="S1", quote=source["sections"][0]["text"].strip())
        actual = self.extractor(lambda _: response(facts)).extract(source)
        self.assertEqual(actual["claimed_amount"], "234.56")
        self.assertEqual(actual["ops_total"], "234.56")

    def test_replacement_identity_is_owned_by_structural_reconciliation(self):
        source = source_claim()
        source["sections"][0]["text"] += "Corrected claim replaces C-old.\n"
        actual = self.extractor().extract(source)
        self.assertIsNone(actual["replaces_claim_id"])
        self.assertIn("AI_UNRESOLVED_REPLACEMENT", actual["issues"])
        payload = json.loads(self.calls[0].content)
        allowed = payload["response_format"]["json_schema"]["schema"]["properties"]["facts"]["items"]["properties"]["field"]["enum"]
        self.assertNotIn("replaces_claim_id", allowed)

    def test_genuine_ops_amendment_adds_only_its_field_to_wire_and_requires_one_fact(self):
        source = source_claim()
        source["sections"][0]["text"] += "Daily rate: S$72.35 [amended by Ops, was S$70.00]\n"
        facts = valid_facts("ops_daily_rate")
        next(fact for fact in facts["facts"] if fact["field"] == "ops_daily_rate").update(value="72.35", section="S1", quote="Daily rate: S$72.35 [amended by Ops, was S$70.00]")
        actual = self.extractor(lambda _: response(facts)).extract(source)
        self.assertEqual(actual["ops_daily_rate"], "72.35")
        self.assertIsNone(actual["ops_status"])
        self.assertEqual(actual["issues"], [])
        payload = json.loads(self.calls[0].content)
        fact_schema = payload["response_format"]["json_schema"]["schema"]["properties"]["facts"]
        self.assertEqual(fact_schema["items"]["properties"]["field"]["enum"], [*BASE_FIELDS, "ops_daily_rate"])
        self.assertEqual((fact_schema["minItems"], fact_schema["maxItems"]), (4, 4))
        missing = self.extractor(lambda _: response(valid_facts())).extract(source)
        self.assertIn("AI_INVALID_MODEL_OUTPUT", missing["issues"])

    def test_undeclared_ops_status_cannot_be_returned_even_with_a_status_quote(self):
        source = source_claim()
        source["sections"][0]["text"] += "Employment: staff\n"
        facts = valid_facts()
        facts["facts"][-1] = {"field": "ops_status", "value": "staff", "section": "S1", "quote": "Employment: staff"}
        actual = self.extractor(lambda _: response(facts)).extract(source)
        self.assertIn("AI_INVALID_MODEL_OUTPUT", actual["issues"])
        self.assertIsNone(actual["ops_status"])

    def test_unrecognized_ops_note_is_not_promoted_to_a_model_field(self):
        source = source_claim()
        source["sections"][0]["text"] += "Special incentive: S$12.00 [amended by Ops, was S$10.00]\n"
        actual = self.extractor().extract(source)
        self.assertIn("AI_UNRESOLVED_OPS_AMENDMENT", actual["issues"])
        payload = json.loads(self.calls[0].content)
        self.assertEqual(json.loads(payload["messages"][1]["content"])["allowedFields"], list(BASE_FIELDS))

    def test_tool_call_reply_is_rejected_and_service_tokens_are_retained(self):
        extractor = self.extractor(lambda _: response(tool_calls=[{"id": "mock", "type": "function", "function": {"name": "approve", "arguments": "{}"}}]))
        actual = extractor.extract(source_claim())
        self.assertIn("AI_PROVIDER_FAILURE", actual["issues"])
        self.assertEqual(extractor.usage["external_calls"], 1)
        self.assertEqual(extractor.usage["model_input_tokens"], 120)
        self.assertEqual(extractor.usage["model_output_tokens"], 60)

    def test_http_failure_has_one_attempt_no_retries_and_no_raw_diagnostics(self):
        extractor = self.extractor(lambda _: httpx.Response(503, json={"error": {"message": "private provider diagnostic"}}))
        actual = extractor.extract(source_claim())
        self.assertEqual(len(self.calls), 1)
        self.assertIn("AI_PROVIDER_FAILURE", actual["issues"])
        self.assertNotIn("private provider diagnostic", json.dumps(actual))
        self.assertEqual(extractor.usage["external_calls"], 1)
        self.assertEqual(extractor.usage["retries"], 0)
        self.assertEqual(extractor.usage["unknown_input_token_calls"], 1)

    def test_timeout_is_not_replayed(self):
        def timed_out(request):
            raise httpx.ReadTimeout("private timeout", request=request)
        extractor = self.extractor(timed_out)
        actual = extractor.extract(source_claim())
        self.assertEqual(len(self.calls), 1)
        self.assertIn("AI_PROVIDER_FAILURE", actual["issues"])

    def test_compressed_provider_reply_is_consumed_once_and_tokens_are_measured(self):
        original = response()
        compressed = gzip.compress(original.content)
        extractor = self.extractor(lambda _: httpx.Response(200, content=compressed, headers={"content-encoding": "gzip"}))
        actual = extractor.extract(source_claim())
        self.assertEqual(actual["claimed_amount"], "345.67")
        self.assertEqual(extractor.usage["model_input_tokens"], 120)

    def test_unknown_usage_is_explicit_and_repeated_claims_accumulate_known_tokens(self):
        responses = [response(), response(usage=False)]
        extractor = self.extractor(lambda _: responses.pop(0))
        extractor.extract(source_claim())
        extractor.extract(source_claim())
        self.assertEqual(extractor.usage["external_calls"], 2)
        self.assertEqual(extractor.usage["model_input_tokens"], 120)
        self.assertEqual(extractor.usage["unknown_input_token_calls"], 1)
        self.assertEqual(extractor.usage["unknown_output_token_calls"], 1)


if __name__ == "__main__":
    unittest.main()
