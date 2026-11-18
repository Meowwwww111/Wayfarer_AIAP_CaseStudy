"""Course-deployment configuration. Secrets are never part of saved settings."""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import os
from pathlib import Path
from urllib.parse import urlsplit


class SetupError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    endpoint: str = field(repr=False)
    api_key: str = field(repr=False)
    model: str
    reasoning_effort: str = "low"
    max_calls: int = 12
    claim_seconds: float = 120.0
    request_seconds: float = 35.0
    max_output_tokens: int = 2048
    max_input_token_bound: int = 48000
    max_total_token_bound: int = 160000
    input_price: Decimal | None = None
    output_price: Decimal | None = None
    price_source: str | None = None
    max_cost_usd: Decimal | None = None

    def __post_init__(self):
        parts = urlsplit(self.endpoint)
        if not self.api_key or not self.model or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
            raise SetupError("Set the three AZURE_OPENAI deployment variables; use the course base URL.")
        if parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1"}):
            raise SetupError("The model base URL must use HTTPS, except a local test server.")
        if self.reasoning_effort not in {"", "none", "minimal", "low", "medium", "high"}:
            raise SetupError("Unsupported reasoning setting.")
        if not (1 <= self.max_calls <= 50 and 1 <= self.claim_seconds <= 600
                and 1 <= self.request_seconds <= 120 and 128 <= self.max_output_tokens <= 16000
                and 1000 <= self.max_input_token_bound <= 250000 and self.max_total_token_bound >= self.max_input_token_bound):
            raise SetupError("Invalid model-call, time or token limits.")
        priced = self.input_price is not None or self.output_price is not None
        if priced and (self.input_price is None or self.output_price is None or not self.price_source):
            raise SetupError("Set both verified token prices and WAYFARER_PRICE_SOURCE, or leave all prices blank.")
        for price in [self.input_price, self.output_price, self.max_cost_usd]:
            if price is not None and (not price.is_finite() or price < 0):
                raise SetupError("Prices and the spending limit must be finite and non-negative.")
        if self.max_cost_usd is not None and not priced:
            raise SetupError("A dollar spending limit needs the verified input and output prices.")

    def public(self):
        return {"model": self.model, "api": "chat_completions", "reasoning_effort": self.reasoning_effort,
                "max_calls": self.max_calls, "claim_seconds": self.claim_seconds,
                "request_seconds": self.request_seconds, "max_output_tokens": self.max_output_tokens,
                "max_input_token_bound": self.max_input_token_bound,
                "max_total_token_bound": self.max_total_token_bound, "sdk_retries": 0,
                "transient_retry_limit": 1,
                "input_usd_per_million": str(self.input_price) if self.input_price is not None else None,
                "output_usd_per_million": str(self.output_price) if self.output_price is not None else None,
                "price_source": self.price_source,
                "max_cost_usd": str(self.max_cost_usd) if self.max_cost_usd is not None else None}


def load_settings(env_file=None):
    from dotenv import find_dotenv, load_dotenv

    if env_file is not None:
        if not Path(env_file).is_file():
            raise SetupError("The requested environment file does not exist.")
        load_dotenv(env_file, override=False)
    else:
        found = find_dotenv(usecwd=True)
        if found:
            load_dotenv(found, override=False)
    missing = [key for key in ["AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_MODEL"]
               if not os.environ.get(key, "").strip()]
    if missing:
        raise SetupError("Missing settings: " + ", ".join(missing) + ". Copy the three values from your course .env.")

    def val(name, default, cast):
        text = os.environ.get(name, "").strip()
        try:
            return cast(text) if text else default
        except (ValueError, InvalidOperation):
            raise SetupError("Invalid setting: " + name) from None

    return Settings(
        endpoint=os.environ["AZURE_OPENAI_ENDPOINT"].strip(), api_key=os.environ["AZURE_OPENAI_API_KEY"].strip(),
        model=os.environ["AZURE_OPENAI_MODEL"].strip(), reasoning_effort=os.environ.get("WAYFARER_REASONING_EFFORT", "low").strip(),
        max_calls=val("WAYFARER_MAX_MODEL_CALLS", 12, int), claim_seconds=val("WAYFARER_CLAIM_SECONDS", 120.0, float),
        request_seconds=val("WAYFARER_REQUEST_SECONDS", 35.0, float),
        max_output_tokens=val("WAYFARER_MAX_OUTPUT_TOKENS", 2048, int),
        max_input_token_bound=val("WAYFARER_MAX_INPUT_TOKEN_BOUND", 48000, int),
        max_total_token_bound=val("WAYFARER_MAX_TOTAL_TOKEN_BOUND", 160000, int),
        input_price=val("WAYFARER_INPUT_USD_PER_MILLION", None, Decimal),
        output_price=val("WAYFARER_OUTPUT_USD_PER_MILLION", None, Decimal),
        price_source=os.environ.get("WAYFARER_PRICE_SOURCE", "").strip() or None,
        max_cost_usd=val("WAYFARER_MAX_COST_USD", None, Decimal))
