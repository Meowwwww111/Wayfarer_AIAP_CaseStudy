"""One retry owner, hard async deadlines, usage accounting and safe failures."""

import asyncio
from dataclasses import dataclass, field
from decimal import Decimal
import json
import logging
import re
from time import perf_counter

from .config import Settings


PASSPORT = re.compile(r"\b[A-Z]\d{7}[A-Z]\b", re.I)


class StopRun(Exception):
    def __init__(self, status, reason):
        self.status, self.reason = status, reason
        super().__init__(reason)


def safe_payload(value):
    if PASSPORT.search(json.dumps(value, ensure_ascii=False)):
        raise StopRun("error", "blocked_sensitive_content")


def input_token_bound(messages, tools):
    # Conservative engineering bound for this text-only byte-BPE deployment:
    # a token consumes at least one UTF-8 byte; include schema/framing headroom.
    # This is a guard, NOT a tokenizer measurement or reported token usage.
    return len(json.dumps({"messages": messages, "tools": tools}, ensure_ascii=False).encode("utf-8")) + 1024


@dataclass
class Meter:
    settings: Settings
    started: float = field(default_factory=perf_counter)
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0
    unknown_usage_calls: int = 0
    token_reserve: int = 0
    cost_ceiling: Decimal = Decimal("0")
    attempts: list = field(default_factory=list)

    def remaining(self):
        return self.settings.claim_seconds - (perf_counter() - self.started)

    def price(self, input_count, output_count):
        if self.settings.input_price is None:
            return None
        return (input_count * self.settings.input_price + output_count * self.settings.output_price) / Decimal("1000000")

    def admit(self, bound):
        if self.calls >= self.settings.max_calls:
            raise StopRun("budget_exhausted", "model_call_limit")
        if self.remaining() <= 0:
            raise StopRun("budget_exhausted", "claim_time_limit")
        if bound > self.settings.max_input_token_bound:
            raise StopRun("budget_exhausted", "input_token_bound_limit")
        token_ceiling = bound + self.settings.max_output_tokens
        if self.token_reserve + token_ceiling > self.settings.max_total_token_bound:
            raise StopRun("budget_exhausted", "total_token_bound_limit")
        cost = self.price(bound, self.settings.max_output_tokens)
        if cost is not None and self.settings.max_cost_usd is not None and self.cost_ceiling + cost > self.settings.max_cost_usd:
            raise StopRun("budget_exhausted", "configured_spending_limit")
        self.calls += 1
        self.token_reserve += token_ceiling
        if cost is not None:
            self.cost_ceiling += cost
        return token_ceiling, cost

    def summary(self):
        priced = self.price(self.prompt_tokens, self.completion_tokens)
        return {"model_calls": self.calls, "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens, "cached_prompt_tokens": self.cached_tokens,
                "unknown_usage_calls": self.unknown_usage_calls,
                "model_cost_usd": str(priced) if priced is not None and not self.unknown_usage_calls else None,
                "known_usage_cost_ceiling_usd": str(priced) if priced is not None else None,
                "reserved_cost_ceiling_usd": str(self.cost_ceiling) if priced is not None else None,
                "cost_basis": "full-input-rate upper estimate; caching discounts not applied" if priced is not None else "prices_not_configured",
                "elapsed_seconds": round(perf_counter() - self.started, 6), "model_attempts": self.attempts}


class ModelGateway:
    def __init__(self, settings, client=None):
        self.settings = settings
        if client is None:
            from openai import AsyncOpenAI
            # OPENAI_LOG or notebook logging must not expose request bodies.
            for name in ["openai", "httpx", "httpx2", "httpcore", "httpcore2"]:
                logging.getLogger(name).setLevel(logging.CRITICAL)
            client = AsyncOpenAI(base_url=settings.endpoint, api_key=settings.api_key,
                                 max_retries=0, timeout=settings.request_seconds)
        self.client = client

    async def close(self):
        await self.client.close()

    async def request(self, messages, tools, meter, tool_choice="auto"):
        safe_payload(messages)
        safe_payload(tools)
        bound = input_token_bound(messages, tools)
        for retry in range(2):
            reserved_tokens, reserved_cost = meter.admit(bound)
            call_number = meter.calls
            before = perf_counter()
            attempt = {"call_number": call_number, "retry": retry, "outcome": "pending"}
            meter.attempts.append(attempt)
            kwargs = {"model": self.settings.model, "messages": messages, "tools": tools,
                      "tool_choice": tool_choice, "parallel_tool_calls": False,
                      "max_completion_tokens": self.settings.max_output_tokens, "store": False,
                      "timeout": min(self.settings.request_seconds, max(0.001, meter.remaining()))}
            if self.settings.reasoning_effort:
                kwargs["reasoning_effort"] = self.settings.reasoning_effort
            try:
                response = await asyncio.wait_for(self.client.chat.completions.create(**kwargs),
                                                 timeout=min(self.settings.request_seconds, max(0.001, meter.remaining())))
            except Exception as error:
                # Do not save provider messages, request bodies, headers or URLs.
                status = getattr(error, "status_code", None)
                transient = status in {408, 409, 429} or isinstance(status, int) and status >= 500
                transient = transient or isinstance(error, (TimeoutError, ConnectionError)) or type(error).__name__ in {
                    "APITimeoutError", "APIConnectionError"}
                meter.unknown_usage_calls += 1
                attempt.update(outcome="request_failed", elapsed_seconds=round(perf_counter() - before, 6),
                               http_status=status if isinstance(status, int) else None)
                if meter.remaining() <= 0:
                    raise StopRun("budget_exhausted", "claim_time_limit") from None
                if transient and retry == 0:
                    continue
                reason = ("deployment_authentication_failed" if status in {401, 403} else
                          "deployment_request_configuration_failed" if status in {400, 404, 422} else "model_request_failed")
                raise StopRun("error", reason) from None
            attempt.update(outcome="response_received", elapsed_seconds=round(perf_counter() - before, 6))
            raw = response.model_dump(mode="json") if hasattr(response, "model_dump") else response
            usage = raw.get("usage") if isinstance(raw, dict) else None
            if usage and all(type(usage.get(key)) is int and usage[key] >= 0 for key in ["prompt_tokens", "completion_tokens"]):
                prompt, completion = usage["prompt_tokens"], usage["completion_tokens"]
                cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
                cached = cached if type(cached) is int and 0 <= cached <= prompt else 0
                meter.prompt_tokens += prompt
                meter.completion_tokens += completion
                meter.cached_tokens += cached
                meter.token_reserve += prompt + completion - reserved_tokens
                actual_cost = meter.price(prompt, completion)
                if actual_cost is not None:
                    meter.cost_ceiling += actual_cost - reserved_cost
                attempt.update(prompt_tokens=prompt, completion_tokens=completion, cached_prompt_tokens=cached)
            else:
                meter.unknown_usage_calls += 1
                attempt["usage"] = "unavailable"
            # A late result never turns a time-exhausted run into a completed one.
            if meter.remaining() <= 0:
                raise StopRun("budget_exhausted", "claim_time_limit")
            if meter.token_reserve > self.settings.max_total_token_bound:
                raise StopRun("budget_exhausted", "reported_total_token_limit")
            if usage and usage.get("prompt_tokens", 0) > self.settings.max_input_token_bound:
                raise StopRun("budget_exhausted", "reported_input_token_limit")
            if self.settings.max_cost_usd is not None and meter.cost_ceiling > self.settings.max_cost_usd:
                raise StopRun("budget_exhausted", "reported_spending_limit")
            choices = raw.get("choices", []) if isinstance(raw, dict) else []
            if len(choices) != 1 or not isinstance(choices[0].get("message"), dict):
                raise StopRun("error", "invalid_model_response")
            choice = choices[0]
            message = choice["message"]
            safe_payload(message)
            if message.get("refusal") or choice.get("finish_reason") == "content_filter":
                raise StopRun("refused", "provider_refused")
            if choice.get("finish_reason") == "length":
                return {"truncated": True, "tool_calls": [], "content": None}
            return {"truncated": False, "tool_calls": message.get("tool_calls") or [],
                    "content": message.get("content")}
        raise StopRun("error", "model_request_failed")
