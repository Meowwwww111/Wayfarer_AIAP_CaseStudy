"""Scripted responses test harness behaviour, never live-model accuracy."""

import asyncio
import copy
from dataclasses import replace
from decimal import Decimal
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from openpyxl import Workbook

from test_evidence import example_folder
from wayfarer_core.evidence import read_claim_folder
from wayfarer_core.references import ReferenceStore
from wayfarer_llm.config import Settings, SetupError
from wayfarer_llm.model import Meter, ModelGateway, StopRun
from wayfarer_llm.orchestration import run_claim
from wayfarer_llm.tools import TOOLS, ToolSession


def settings(**changes):
    return replace(Settings(endpoint="https://example.invalid/openai/v1/", api_key="synthetic-test-key",
                            model="synthetic-model"), **changes)


def call(name, arguments=None, identifier="call_1"):
    return {"id": identifier, "type": "function", "function": {"name": name, "arguments": json.dumps(arguments or {})}}


def completion(calls=(), finish="tool_calls", refusal=None, usage=True):
    return {"id": "synthetic-response", "object": "chat.completion", "created": 1, "model": "synthetic-model",
            "choices": [{"index": 0, "finish_reason": finish, "message": {"role": "assistant", "content": None,
                         "tool_calls": list(calls), "refusal": refusal}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 40} if usage else None}


class ScriptedClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []
        self.chat = SimpleNamespace(completions=self)

    async def create(self, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if callable(reply):
            return await reply()
        return reply

    async def close(self):
        pass


def reference_files(root):
    (root / "tour_assignments.csv").write_text("tour_code,tour_name,tour_leader_id\nAS-VNM-2608-A,Example tour 5D4N,TL-0001\n")
    (root / "hr_tour_leaders.csv").write_text("tour_leader_id,status\nTL-0001,freelancer\n")
    for name in ["allowance_policy.md", "finance_rules.md"]:
        (root / name).write_text("Synthetic policy: use scheduled time and the first hotel's printed guest total.")
    book = Workbook()
    sheet = book.active
    sheet.title = "Rates"
    for cell, value in {"A5": "Region", "B5": "Staff", "C5": "Freelancer",
                        "A6": "Asia", "B6": 70, "C6": 60, "A7": "Australia", "B7": 85, "C7": 70,
                        "A8": "Europe", "B8": 95, "C8": 80, "A12": "Post-midnight departure", "C12": 60,
                        "A13": "Large group", "C13": 100}.items():
        sheet[cell] = value
    book.save(root / "master_rate_sheet.xlsx")
    book.close()


class RuntimeChecks(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        reference_files(self.root)
        self.refs = ReferenceStore(self.root)
        self.folder = example_folder(self.root)
        self.evidence = read_claim_folder(self.folder, self.refs)
        self.candidate = self.evidence.facts().model_dump(exclude={"replaced_by", "replacement_source"})

    def tearDown(self):
        self.tmp.cleanup()

    def session(self):
        return ToolSession(self.evidence, self.refs, {self.evidence.claim_id: self.evidence}, {}, {})

    async def execute_run(self, approach, replies, **changes):
        config = settings(**changes)
        client = ScriptedClient(replies)
        gateway = ModelGateway(config, client)
        return await run_claim(approach, self.session(), gateway, config), client

    def agent_reads(self):
        requests = [(name, {}) for name in ["list_claim_documents", "read_allowance_rules", "lookup_tour_and_leader", "find_related_claims"]]
        requests += [("read_evidence", {"document_id": "active:" + role})
                     for role in ["claim", "manifest", "rooming_list", "boarding_pass"]]
        return [completion([call(name, args, "call_" + str(i))]) for i, (name, args) in enumerate(requests)]

    async def test_fixed_and_agent_share_checked_amount_with_fresh_calls(self):
        fixed, fixed_client = await self.execute_run("workflow", [completion([call("calculate_entitlement", self.candidate)])])
        agent, agent_client = await self.execute_run("agent", self.agent_reads() + [completion([call("calculate_entitlement", self.candidate, "call_calc")])])
        self.assertEqual(fixed["calculated_sgd"], "400.00")
        self.assertEqual(agent["calculated_sgd"], fixed["calculated_sgd"])
        self.assertEqual((fixed["model_calls"], agent["model_calls"]), (1, 9))
        self.assertFalse(agent["payment_approved"])
        self.assertIsNone(agent["complete_review_pass"])
        self.assertNotEqual(fixed["run_id"], agent["run_id"])
        self.assertEqual(fixed_client.requests[0]["model"], agent_client.requests[0]["model"])

    async def test_one_targeted_candidate_repair_is_allowed(self):
        wrong = {**self.candidate, "guest_count": 99}
        replies = [completion([call("calculate_entitlement", wrong, "call_wrong")]),
                   completion([call("calculate_entitlement", self.candidate, "call_right")])]
        result, client = await self.execute_run("workflow", replies)
        self.assertEqual(result["run_status"], "completed")
        self.assertEqual(result["model_calls"], 2)
        self.assertEqual(result["calculated_sgd"], "400.00")
        feedback = client.requests[1]["messages"][-2]["content"]
        self.assertIn("candidate_not_supported", feedback)
        self.assertNotIn('"guest_count": 31', feedback)

    async def test_repeated_bad_candidate_stops_without_fallback_amount(self):
        wrong = {**self.candidate, "guest_count": 99}
        result, _ = await self.execute_run("workflow", [completion([call("calculate_entitlement", wrong, "c1")]),
                                                       completion([call("calculate_entitlement", wrong, "c2")])])
        self.assertEqual(result["run_status"], "stalled")
        self.assertEqual(result["daily_allowance_sgd"], "300.00")
        self.assertIsNone(result["calculated_sgd"])

    async def test_agent_cannot_skip_required_evidence(self):
        result, _ = await self.execute_run("agent", [completion([call("calculate_entitlement", self.candidate, "c1")]),
                                                    completion([], finish="stop")])
        self.assertEqual(result["run_status"], "stalled")
        self.assertIsNone(result["calculated_sgd"])
        self.assertIsNone(result["daily_allowance_sgd"])

    async def test_budget_prevents_next_provider_request(self):
        result, client = await self.execute_run("agent", self.agent_reads(), max_calls=1)
        self.assertEqual(result["run_status"], "budget_exhausted")
        self.assertEqual(len(client.requests), 1)
        self.assertEqual(result["run_reason"], "model_call_limit")

    async def test_multiple_calls_have_the_correct_result_ids(self):
        reads = [call("list_claim_documents", {}, "list_id"), call("read_allowance_rules", {}, "rules_id")]
        result, client = await self.execute_run("agent", [completion(reads), completion([], finish="stop")])
        messages = client.requests[1]["messages"]
        results = [message["tool_call_id"] for message in messages if message["role"] == "tool"]
        self.assertEqual(results, ["list_id", "rules_id"])
        self.assertEqual(result["run_status"], "stalled")

    async def test_unknown_actions_malformed_json_and_extra_fields_are_denied(self):
        session = self.session()
        self.assertEqual(session.execute("approve_payment", {}, "deny1")["error"], "unknown_tool")
        self.assertEqual(session.execute("read_evidence", {"document_id": "active:claim", "path": "/etc/passwd"}, "deny2")["error"], "invalid_read_arguments")
        self.assertEqual(session.execute("read_evidence", {"document_id": "C-9999:claim"}, "deny3")["error"], "document_outside_active_or_related_scope")
        bad = call("read_evidence", {}, "bad_json")
        bad["function"]["arguments"] = "{not json"
        result, _ = await self.execute_run("agent", [completion([bad]), completion([], finish="stop")])
        self.assertEqual(result["tool_events"][0]["reason"], "malformed_tool_arguments")
        self.assertEqual(result["tool_events"][0]["permission"], "denied")

    async def test_refusal_truncation_and_duplicate_ids_do_not_pass(self):
        refused, _ = await self.execute_run("workflow", [completion([], refusal="synthetic refusal")])
        self.assertEqual(refused["run_status"], "refused")
        short, _ = await self.execute_run("workflow", [completion([], finish="length"), completion([], finish="length")])
        self.assertEqual(short["run_status"], "stalled")
        duplicate, _ = await self.execute_run("agent", [completion([call("list_claim_documents", {}, "same")]),
                                                       completion([call("read_allowance_rules", {}, "same")])])
        self.assertEqual(duplicate["run_reason"], "invalid_or_duplicate_tool_call_id")

    async def test_transient_retry_counts_both_calls_and_unknown_usage(self):
        config = settings()
        client = ScriptedClient([TimeoutError(), completion([call("test")])])
        meter = Meter(config)
        await ModelGateway(config, client).request([], [], meter)
        self.assertEqual(meter.calls, 2)
        self.assertEqual(meter.unknown_usage_calls, 1)
        self.assertIsNone(meter.summary()["model_cost_usd"])

    async def test_outer_deadline_cancels_a_slow_provider_call(self):
        async def slow():
            await asyncio.sleep(2)
            return completion([call("test")])
        config = settings(claim_seconds=1, request_seconds=1)
        meter = Meter(config)
        with self.assertRaises(StopRun) as caught:
            await ModelGateway(config, ScriptedClient([slow])).request([], [], meter)
        self.assertEqual(caught.exception.status, "budget_exhausted")
        self.assertEqual(meter.calls, 1)

    async def test_sensitive_model_content_is_not_saved_or_reused(self):
        reply = completion([])
        reply["choices"][0]["message"]["content"] = "A1234567B"
        result, client = await self.execute_run("workflow", [reply])
        self.assertEqual(result["run_reason"], "blocked_sensitive_content")
        self.assertNotIn("A1234567B", json.dumps(result))
        self.assertEqual(len(client.requests), 1)
        for request in client.requests:
            self.assertNotIn("A1234567B", json.dumps(request))

    async def test_input_and_spending_limits_apply_before_a_call(self):
        for config in [settings(max_input_token_bound=1000),
                       settings(input_price=Decimal("1"), output_price=Decimal("1"), price_source="synthetic fixture",
                                max_cost_usd=Decimal("0"))]:
            meter = Meter(config)
            client = ScriptedClient([])
            with self.subTest(config=config.public()), self.assertRaises(StopRun):
                await ModelGateway(config, client).request([{"role": "user", "content": "x" * 2000}], [], meter)
            self.assertEqual(client.requests, [])
            self.assertEqual(meter.calls, 0)

    async def test_unknown_cost_and_missing_usage_are_not_zero(self):
        config = settings()
        meter = Meter(config)
        await ModelGateway(config, ScriptedClient([completion([], usage=False)])).request([], [], meter)
        self.assertIsNone(meter.summary()["model_cost_usd"])
        self.assertEqual(meter.summary()["unknown_usage_calls"], 1)
        self.assertGreater(meter.token_reserve, 0)

    async def test_sdk_serialises_the_actual_request_and_parses_the_reply(self):
        try:
            import openai
            try:
                import httpx2 as transport
            except ImportError:
                import httpx as transport
        except ImportError:
            self.skipTest("Install requirements to test the real SDK transport.")
        seen = []

        async def handle(request):
            seen.append(json.loads(request.content))
            return transport.Response(200, json=completion([call("calculate_entitlement", self.candidate)]))

        config = settings()
        client = openai.AsyncOpenAI(api_key=config.api_key, base_url=config.endpoint, max_retries=0,
                                    http_client=transport.AsyncClient(transport=transport.MockTransport(handle), trust_env=False))
        gateway = ModelGateway(config, client)
        try:
            result = await run_claim("workflow", self.session(), gateway, config)
        finally:
            await gateway.close()
        self.assertEqual(result["calculated_sgd"], "400.00")
        self.assertEqual(seen[0]["reasoning_effort"], "low")
        self.assertEqual(seen[0]["store"], False)
        self.assertEqual(seen[0]["tool_choice"]["function"]["name"], "calculate_entitlement")


class ConfigurationChecks(unittest.TestCase):
    def test_invalid_configuration_is_a_setup_error(self):
        for changes in [{"max_calls": 0}, {"endpoint": "http://example.invalid"},
                        {"max_cost_usd": Decimal("1")}, {"input_price": Decimal("0.1")},
                        {"claim_seconds": float("nan")}, {"api_key": ""}]:
            with self.subTest(fields=list(changes)), self.assertRaises(SetupError):
                settings(**changes)

    def test_strict_tool_schemas_require_every_property(self):
        def check(node):
            if isinstance(node, dict):
                if node.get("type") == "object":
                    self.assertFalse(node["additionalProperties"])
                    self.assertEqual(set(node["required"]), set(node.get("properties", {})))
                for child in node.values():
                    check(child)
            elif isinstance(node, list):
                for child in node:
                    check(child)
        for definition in TOOLS:
            check(definition["function"]["parameters"])


if __name__ == "__main__":
    unittest.main()
