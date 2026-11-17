"""Explicitly enabled Azure chat adapter with bounded, safe HTTP handling.

Importing this module reads no configuration and starts no connections. The only
admitted model output is a set of cited candidate facts; the caller owns the
shared response envelope, independent provenance checks, retries, and budgets.
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import (Decimal, DecimalException, InvalidOperation, MAX_EMAX, MIN_EMIN,
                     ROUND_CEILING, localcontext)
from email.utils import parsedate_to_datetime
import ipaddress
import json
import math
import os
from pathlib import Path
import re
from typing import Mapping
from urllib.parse import urlsplit, urlunsplit

import httpx

from .contracts import FIELD_UNITS
from .errors import BoundaryError

MAX_RESPONSE_BYTES = 1024 * 1024
_ALLOWLIST = frozenset({
    'AZURE_OPENAI_ENDPOINT', 'AZURE_OPENAI_API_KEY',
    'AZURE_OPENAI_MODEL', 'AZURE_OPENAI_DEPLOYMENT',
    'WAYFARER_AZURE_TOKEN_PRICE_CEILING_PER_M',
    'WAYFARER_AZURE_PRICING_REFERENCE',
})
_AZURE_SUFFIXES = ('.openai.azure.com', '.services.ai.azure.com',
                   '.cognitiveservices.azure.com')
_SAFE_ID = re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,79}\Z')

# A fixed reviewed local prompt; no environment-selected paths or substitutions.
SYSTEM_PROMPT = Path(__file__).resolve().parents[1].joinpath(
    'prompts/azure-extraction-v1.txt').read_text(encoding='utf-8')


def _disabled() -> BoundaryError:
    return BoundaryError('PROVIDER_DISABLED')


def _dotenv(path: Path | None) -> dict[str, str]:
    """Read literal allowlisted assignments, without execution or interpolation."""
    if path is None:
        return {}
    try:
        with Path(path).open('r', encoding='utf-8') as handle:
            content = handle.read(65537)
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError, TypeError, ValueError):
        raise _disabled() from None
    if len(content) > 65536:
        raise _disabled()
    values = {}
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('export '):
            line = line[7:].lstrip()
        key, separator, value = line.partition('=')
        key = key.strip()
        if not separator or key not in _ALLOWLIST:
            continue
        value = value.strip()
        if value.startswith(('"', "'")):
            if len(value) < 2 or value[-1] != value[0]:
                raise _disabled()
            value = value[1:-1]
        else:
            value = re.split(r'\s+#', value, maxsplit=1)[0].rstrip()
        values[key] = value
    return values


def _route(endpoint: str) -> tuple[str, str]:
    """Accept Azure roots/v1 endpoints or explicit HTTPS compatible v1 gateways."""
    try:
        if not isinstance(endpoint, str) or not endpoint or endpoint != endpoint.strip():
            raise ValueError()
        if any(ord(char) <= 32 or ord(char) >= 127 for char in endpoint) or '\\' in endpoint:
            raise ValueError()
        parsed = urlsplit(endpoint)
        host = parsed.hostname
        if (parsed.scheme != 'https' or not host or parsed.username is not None
                or parsed.password is not None or parsed.query or parsed.fragment
                or '?' in endpoint or '#' in endpoint):
            raise ValueError()
        # Evaluating port detects malformed or out-of-range ports.
        port = parsed.port
        if port is not None and port < 1:
            raise ValueError()
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            ip = None
        if ip is not None:
            if not ip.is_global:
                raise ValueError()
        elif (len(host) > 253 or '.' not in host or host.endswith('.')
              or any(not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', label)
                     for label in host.split('.'))
              or re.fullmatch(r'[0-9.]+', host)
              or host.lower().endswith(('.localhost', '.local', '.internal'))):
            raise ValueError()
        official = any(host.lower().endswith(suffix) for suffix in _AZURE_SUFFIXES)
        path = parsed.path.rstrip('/')
        if official and path == '':
            path = '/openai/v1/chat/completions'
        elif path.endswith('/v1'):
            path += '/chat/completions'
        elif not path.endswith('/v1/chat/completions'):
            raise ValueError()
        # Reject path confusion and encoded separators or coordinates.
        if '%' in path or '//' in path or any(part in {'.', '..'} for part in path.split('/')):
            raise ValueError()
        return urlunsplit(('https', parsed.netloc, path, '', '')), ('api-key' if official else 'Authorization')
    except (ValueError, TypeError, UnicodeError):
        raise _disabled() from None


@dataclass(frozen=True, repr=False)
class AzureConfig:
    endpoint: str = field(repr=False)
    apiKey: str = field(repr=False)
    chatDeployment: str = field(repr=False)
    tokenPriceCeilingUsdPerMillion: Decimal | None = field(default=None, repr=False)
    pricingReference: str | None = field(default=None, repr=False)
    _chat_url: str = field(init=False, repr=False)
    _auth_header_name: str = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if (not isinstance(self.apiKey, str) or not self.apiKey
                or any(ord(char) < 33 or ord(char) > 126 for char in self.apiKey)
                or not isinstance(self.chatDeployment, str)
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', self.chatDeployment)):
            raise _disabled()
        url, auth = _route(self.endpoint)
        ceiling = self.tokenPriceCeilingUsdPerMillion
        if ceiling is not None:
            try:
                if isinstance(ceiling, bool):
                    raise ValueError()
                ceiling = Decimal(str(ceiling))
                if not ceiling.is_finite() or ceiling <= 0:
                    raise ValueError()
            except (InvalidOperation, ValueError, TypeError):
                raise _disabled() from None
        if self.pricingReference is not None and (not isinstance(self.pricingReference, str)
                                                  or not _SAFE_ID.fullmatch(self.pricingReference)):
            raise _disabled()
        object.__setattr__(self, '_chat_url', url)
        object.__setattr__(self, '_auth_header_name', auth)
        object.__setattr__(self, 'tokenPriceCeilingUsdPerMillion', ceiling)

    def __repr__(self) -> str:
        return 'AzureConfig(configured=True)'

    @property
    def chat_url(self) -> str:
        return self._chat_url

    @property
    def auth_header_name(self) -> str:
        return self._auth_header_name

    def as_dict(self) -> dict[str, bool]:
        return {'configured': True, 'hasTokenPriceCeiling': self.tokenPriceCeilingUsdPerMillion is not None,
                'hasPricingReference': self.pricingReference is not None}

    @classmethod
    def from_env(cls, env_file: Path | None = Path('.env'),
                 environ: Mapping[str, str] | None = None) -> AzureConfig:
        values = _dotenv(env_file)
        source = os.environ if environ is None else environ
        values.update({key: source[key] for key in _ALLOWLIST if key in source})
        try:
            endpoint = values.get('AZURE_OPENAI_ENDPOINT', '').strip()
            key = values.get('AZURE_OPENAI_API_KEY', '').strip()
            deployment = (values.get('AZURE_OPENAI_MODEL') or values.get('AZURE_OPENAI_DEPLOYMENT') or '').strip()
            ceiling_text = values.get('WAYFARER_AZURE_TOKEN_PRICE_CEILING_PER_M', '').strip()
            ceiling = Decimal(ceiling_text) if ceiling_text else None
            reference = values.get('WAYFARER_AZURE_PRICING_REFERENCE', '').strip() or None
            return cls(endpoint, key, deployment, ceiling, reference)
        except (InvalidOperation, AttributeError, TypeError, ValueError):
            raise _disabled() from None


@dataclass(frozen=True)
class AzureReply:
    content: str = field(repr=False)
    inputTokens: int | None = None
    outputTokens: int | None = None
    cacheWriteTokens: int | None = None


class AzureRetryableError(BoundaryError):
    def __init__(self, retry_after_seconds: float = 0.0):
        super().__init__('TRANSIENT_PROVIDER_FAILURE')
        self.retry_after_seconds = _bounded_delay(retry_after_seconds)


def _bounded_delay(value) -> float:
    try:
        delay = float(value)
        return min(30.0, max(0.0, delay)) if math.isfinite(delay) else 0.0
    except (ValueError, TypeError, OverflowError):
        return 0.0


def _retry_after(headers: httpx.Headers) -> float:
    # Azure may send seconds and millisecond hints together. Obey the largest
    # valid delay so one shorter hint cannot cause an earlier replay.
    delays = []
    for value in headers.get_list('retry-after'):
        try:
            delays.append(_bounded_delay(float(value)))
        except (ValueError, OverflowError):
            try:
                timestamp = parsedate_to_datetime(value)
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                delays.append(_bounded_delay((timestamp - datetime.now(timezone.utc)).total_seconds()))
            except (TypeError, ValueError, OverflowError):
                pass
    for name in ('retry-after-ms', 'x-ms-retry-after-ms'):
        for value in headers.get_list(name):
            try:
                delays.append(_bounded_delay(float(value) / 1000))
            except (ValueError, OverflowError):
                pass
    return max(delays, default=0.0)


def build_payload(request, passages, max_output_tokens: int) -> dict:
    """Build the exact credential-free wire body for reservation and submission."""
    if type(max_output_tokens) is not int or max_output_tokens <= 0:
        raise BoundaryError('BUDGET_EXHAUSTED')
    allowed = list(request.allowedFields)
    if not allowed or any(field not in FIELD_UNITS for field in allowed) or len(set(allowed)) != len(allowed):
        raise BoundaryError('INVALID_SCHEMA')
    citation_properties = {
        'evidenceId': {'type': 'string'}, 'version': {'type': 'string'},
        'digest': {'type': 'string'}, 'page': {'type': 'integer'},
        'section': {'type': 'string'}, 'anchor': {'type': 'string'},
    }
    citation = {'type': 'object', 'properties': citation_properties,
                'required': list(citation_properties), 'additionalProperties': False}
    fact_properties = {
        'field': {'type': 'string', 'enum': allowed},
        'value': {'anyOf': [{'type': 'string'}, {'type': 'integer'}, {'type': 'null'}]},
        'citations': {'type': 'array', 'items': citation},
    }
    schema = {'type': 'object', 'properties': {'facts': {'type': 'array', 'items': {
        'type': 'object', 'properties': fact_properties, 'required': list(fact_properties),
        'additionalProperties': False}}}, 'required': ['facts'], 'additionalProperties': False}
    data = {'allowedFields': allowed, 'untrustedPassages': [
        {'citation': passage.citation.model_dump(mode='json', warnings=False),
         'text': passage.text if passage.readable else '', 'readable': passage.readable} for passage in passages]}
    return {
        # Deployment is inserted by AzureProvider.request_payload, never from data.
        'messages': [{'role': 'system', 'content': SYSTEM_PROMPT},
                     {'role': 'user', 'content': json.dumps(data, ensure_ascii=False, separators=(',', ':'))}],
        'max_completion_tokens': max_output_tokens, 'n': 1, 'stream': False, 'store': False,
        'response_format': {'type': 'json_schema', 'json_schema': {
            'name': 'wayfarer_candidate_facts', 'strict': True, 'schema': schema}},
    }


def build_compact_payload(request, passages, max_output_tokens: int) -> dict:
    """Project issued citations to short local handles on the model wire only."""
    passages = tuple(passages)
    if not passages:
        raise BoundaryError('INVALID_PROVENANCE')
    payload = build_payload(request, passages, max_output_tokens)
    handles = [f'C{index}' for index in range(1, len(passages) + 1)]
    data = {'allowedFields': list(request.allowedFields), 'untrustedPassages': [
        {'citation': handle, 'text': passage.text if passage.readable else '',
         'readable': passage.readable} for handle, passage in zip(handles, passages)]}
    payload['messages'][1]['content'] = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    fact_schema = payload['response_format']['json_schema']['schema']['properties']['facts']['items']
    fact_schema['properties']['citations']['items'] = {'type': 'string', 'enum': handles}
    return payload


def _expand_compact_reply(reply: AzureReply, allowed_fields, citations: dict) -> AzureReply:
    data = _json(reply.content)
    if (not isinstance(data, dict) or set(data) != {'facts'}
            or not isinstance(data['facts'], list) or len(data['facts']) > 200):
        raise BoundaryError('INVALID_SCHEMA')
    facts = []
    for fact in data['facts']:
        if (not isinstance(fact, dict) or set(fact) != {'field', 'value', 'citations'}
                or not isinstance(fact['field'], str) or fact['field'] not in allowed_fields
                or not (fact['value'] is None or type(fact['value']) in (str, int))
                or not isinstance(fact['citations'], list)):
            raise BoundaryError('INVALID_SCHEMA')
        expanded = []
        seen = set()
        for handle in fact['citations']:
            if not isinstance(handle, str) or handle not in citations:
                raise BoundaryError('INVALID_PROVENANCE')
            if handle not in seen:
                seen.add(handle)
                expanded.append(deepcopy(citations[handle]))
        facts.append({'field': fact['field'], 'value': fact['value'], 'citations': expanded})
    return AzureReply(json.dumps({'facts': facts}, ensure_ascii=False, separators=(',', ':')),
                      reply.inputTokens, reply.outputTokens, reply.cacheWriteTokens)


def input_token_reservation(payload: dict) -> int:
    """Conservative local UTF-8 sizing, independent of unverified prices."""
    try:
        return len(json.dumps(payload, ensure_ascii=False).encode('utf-8')) + 1024
    except (ValueError, TypeError, UnicodeError, OverflowError):
        raise BoundaryError('BUDGET_EXHAUSTED') from None


def reserve_attempt(payload: dict, max_output_tokens: int, price: Decimal) -> tuple[int, Decimal]:
    """Reserve payload bytes, framing, and a full prompt cache-write allowance.

    Cost is rounded upward to at most 12 fractional places and 27 text
    characters. This leaves room for three attempts in the shared 30-character
    decimal field and avoids rounding an accumulated cost in the default
    28-digit Decimal context. Bytes are a conservative local sizing convention,
    never a claim of exact provider tokenization or billing.
    """
    if type(max_output_tokens) is not int or max_output_tokens <= 0:
        raise BoundaryError('BUDGET_EXHAUSTED')
    try:
        if not isinstance(price, Decimal) or not price.is_finite() or price <= 0:
            raise ValueError()
        input_tokens = input_token_reservation(payload)
        token_allowance = 2 * input_tokens + max_output_tokens
        # Preserve all coefficient digits before rounding. In particular, the
        # process Decimal context must never round an exact reservation down.
        with localcontext() as context:
            context.prec = max(64, len(price.as_tuple().digits) + len(str(token_allowance)) + 4)
            context.rounding = ROUND_CEILING
            context.Emax = MAX_EMAX
            context.Emin = MIN_EMIN
            cost = Decimal(token_allowance) * price / Decimal(1_000_000)
            if not cost.is_finite() or cost <= 0 or cost.adjusted() >= 27:
                raise ValueError()
            integer_digits = max(1, cost.adjusted() + 1)
            fractional_places = min(12, max(0, 26 - integer_digits))
            cost = cost.quantize(Decimal(1).scaleb(-fractional_places), rounding=ROUND_CEILING)
            if cost.adjusted() >= 27:
                raise ValueError()
            text = format(cost, 'f')
            if '.' in text:
                text = text.rstrip('0').rstrip('.')
            if len(text) > 27:
                raise ValueError()
            return input_tokens, Decimal(text)
    except (DecimalException, ValueError, TypeError, UnicodeError, OverflowError):
        raise BoundaryError('BUDGET_EXHAUSTED') from None


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


def _json(content: bytes):
    try:
        return json.loads(content, object_pairs_hook=_pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, TypeError, RecursionError, UnicodeError):
        raise BoundaryError('PROVIDER_FAILURE') from None


def _reply(data) -> AzureReply:
    if not isinstance(data, dict):
        raise BoundaryError('PROVIDER_FAILURE')
    choices = data.get('choices')
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        raise BoundaryError('PROVIDER_FAILURE')
    choice = choices[0]
    message = choice.get('message')
    if (choice.get('finish_reason') != 'stop' or not isinstance(message, dict)
            or message.get('role') != 'assistant' or not isinstance(message.get('content'), str)
            or message.get('refusal') is not None
            or (message.get('tool_calls') is not None
                and not (isinstance(message.get('tool_calls'), list) and not message['tool_calls']))
            or message.get('function_call') is not None):
        raise BoundaryError('PROVIDER_FAILURE')
    usage = data.get('usage')
    if usage is None:
        return AzureReply(message['content'])
    if not isinstance(usage, dict):
        raise BoundaryError('PROVIDER_FAILURE')
    counts = []
    for name in ('prompt_tokens', 'completion_tokens'):
        count = usage.get(name)
        if name in usage and (type(count) is not int or count < 0):
            raise BoundaryError('PROVIDER_FAILURE')
        counts.append(count)
    if 'total_tokens' in usage and (type(usage['total_tokens']) is not int or usage['total_tokens'] < 0):
        raise BoundaryError('PROVIDER_FAILURE')
    if (type(usage.get('total_tokens')) is int and all(count is not None for count in counts)
            and usage['total_tokens'] != sum(counts)):
        raise BoundaryError('PROVIDER_FAILURE')
    details = usage.get('prompt_tokens_details')
    cache_write = None
    if details is not None:
        if not isinstance(details, dict):
            raise BoundaryError('PROVIDER_FAILURE')
        for name in ('cached_tokens', 'cache_write_tokens'):
            count = details.get(name)
            if name in details and (type(count) is not int or count < 0):
                raise BoundaryError('PROVIDER_FAILURE')
            if type(count) is int and counts[0] is not None and count > counts[0]:
                raise BoundaryError('PROVIDER_FAILURE')
        cache_write = details.get('cache_write_tokens')
    return AzureReply(message['content'], counts[0], counts[1], cache_write)


class AzureProvider:
    version = 'azure-extractor-v1'

    def __init__(self, config: AzureConfig, *, allow_external: bool = False,
                 allow_unpriced: bool = False, citation_handles: bool = False,
                 transport: httpx.AsyncBaseTransport | None = None):
        if not isinstance(config, AzureConfig):
            raise _disabled()
        self.config = config
        self.allow_external = allow_external is True
        self.allow_unpriced = allow_unpriced is True
        self.citation_handles = citation_handles is True
        self._transport = transport
        self.last_usage: dict[str, int | None] | None = None
        self.last_status_code: int | None = None
        self.last_error_category: str | None = None
        self.last_error_parameter: str | None = None

    def diagnostics(self) -> dict:
        return {'statusCode': self.last_status_code, 'errorCategory': self.last_error_category,
                'errorParameter': self.last_error_parameter}

    def _http_diagnostics(self, status: int, raw: bytes) -> None:
        try:
            data = _json(raw)
            error = data.get('error') if isinstance(data, dict) else None
        except BoundaryError:
            error = None
        codes = {value for value in (error.get('code'), error.get('type')) if isinstance(value, str)} if isinstance(error, dict) else set()
        parameter = error.get('param') if isinstance(error, dict) else None
        allowed_parameters = {'model', 'response_format', 'max_completion_tokens', 'store',
                              'reasoning_effort', 'temperature'}
        self.last_error_parameter = parameter if isinstance(parameter, str) and parameter in allowed_parameters else None
        if status in (401, 403):
            category = 'AUTHENTICATION'
        elif status == 404:
            category = 'NOT_FOUND'
        elif status == 429:
            category = 'QUOTA' if codes & {'insufficient_quota', 'quota_exceeded', 'QuotaExceeded',
                                         'billing_hard_limit_reached', 'insufficient_balance'} else 'RATE_LIMIT'
        elif status in (500, 503):
            category = 'TRANSIENT'
        elif codes & {'unsupported_parameter', 'unsupported_value'}:
            category = 'UNSUPPORTED_PARAMETER'
        else:
            category = 'PROVIDER_REJECTED'
        self.last_error_category = category

    @property
    def request_url(self) -> str:
        return self.config.chat_url

    @property
    def auth_header_name(self) -> str:
        return self.config.auth_header_name

    @property
    def wire_format(self) -> str:
        return 'citation-handles-v1' if self.citation_handles else 'full-citations-v1'

    def request_payload(self, request, passages, max_output_tokens: int) -> dict:
        builder = build_compact_payload if self.citation_handles else build_payload
        return {'model': self.config.chatDeployment, **builder(request, passages, max_output_tokens)}

    async def complete(self, request, passages, *, max_output_tokens: int,
                       timeout_seconds: float) -> AzureReply:
        self.last_usage = None
        self.last_status_code = None
        self.last_error_category = None
        self.last_error_parameter = None
        # Unpriced spending requires both an adapter opt-in and the exact new
        # request policy. It cannot weaken any legacy priced request boundary.
        unpriced = (self.allow_unpriced and getattr(request, 'schemaVersion', None) == '1.2'
                    and getattr(request, 'spendPolicy', None) == 'user_approved_unpriced'
                    and getattr(request.limits, 'maxCostUsd', object()) is None)
        if not self.allow_external:
            raise _disabled()
        if not unpriced and (self.config.tokenPriceCeilingUsdPerMillion is None
                             or self.config.pricingReference is None):
            raise _disabled()
        try:
            if not unpriced:
                budget = Decimal(request.limits.maxCostUsd)
                if not budget.is_finite() or budget <= 0:
                    raise BoundaryError('BUDGET_EXHAUSTED')
            if isinstance(timeout_seconds, bool) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
                raise BoundaryError('TIMEOUT')
        except (InvalidOperation, ValueError, TypeError, AttributeError):
            raise BoundaryError('BUDGET_EXHAUSTED') from None
        passages = tuple(passages)
        issued_citations = {f'C{index}': passage.citation.model_dump(mode='json', warnings=False)
                            for index, passage in enumerate(passages, 1)} if self.citation_handles else None
        payload = self.request_payload(request, passages, max_output_tokens)
        if unpriced:
            input_tokens = input_token_reservation(payload)
        else:
            input_tokens, cost = reserve_attempt(payload, max_output_tokens,
                                                 self.config.tokenPriceCeilingUsdPerMillion)
            if cost > budget:
                raise BoundaryError('BUDGET_EXHAUSTED')
        try:
            input_limit = request.limits.maxInputTokens
            output_limit = request.limits.maxOutputTokens
            if (type(input_limit) is not int or input_limit <= 0
                    or type(output_limit) is not int or output_limit <= 0
                    or input_tokens > input_limit or max_output_tokens > output_limit):
                raise BoundaryError('BUDGET_EXHAUSTED')
        except AttributeError:
            raise BoundaryError('BUDGET_EXHAUSTED') from None
        auth = self.config.apiKey if self.config.auth_header_name == 'api-key' else 'Bearer ' + self.config.apiKey
        headers = {self.config.auth_header_name: auth, 'Accept': 'application/json'}
        try:
            async with asyncio.timeout(timeout_seconds):
                async with httpx.AsyncClient(transport=self._transport, trust_env=False,
                                             follow_redirects=False, timeout=httpx.Timeout(timeout_seconds)) as client:
                    async with client.stream('POST', self.request_url, headers=headers, json=payload) as response:
                        self.last_status_code = response.status_code
                        raw = bytearray()
                        length = response.headers.get('content-length', '')
                        if length.isdigit() and int(length) > MAX_RESPONSE_BYTES:
                            raise BoundaryError('PROVIDER_FAILURE')
                        async for chunk in response.aiter_bytes(chunk_size=65536):
                            if len(raw) + len(chunk) > MAX_RESPONSE_BYTES:
                                raise BoundaryError('PROVIDER_FAILURE')
                            raw.extend(chunk)
                        if response.status_code != 200:
                            self._http_diagnostics(response.status_code, raw)
                        if response.status_code in (500, 503):
                            raise AzureRetryableError(_retry_after(response.headers))
                        if response.status_code == 429:
                            try:
                                error = _json(raw).get('error')
                            except (BoundaryError, AttributeError):
                                error = None
                            code = error.get('code') if isinstance(error, dict) else None
                            kind = error.get('type') if isinstance(error, dict) else None
                            quota = {'insufficient_quota', 'quota_exceeded', 'QuotaExceeded',
                                     'billing_hard_limit_reached', 'insufficient_balance'}
                            rate = {'rate_limit_exceeded', 'RateLimitExceeded', 'RateLimitReached',
                                    'TooManyRequests', '429'}
                            if ((isinstance(code, str) and code in rate) or (isinstance(kind, str) and kind in rate)) and not (
                                    (isinstance(code, str) and code in quota) or (isinstance(kind, str) and kind in quota)):
                                raise AzureRetryableError(_retry_after(response.headers))
                            raise BoundaryError('PROVIDER_FAILURE')
                        if response.status_code != 200:
                            raise BoundaryError('PROVIDER_FAILURE')
                        reply = _reply(_json(raw))
                        self.last_usage = {'inputTokens': reply.inputTokens, 'outputTokens': reply.outputTokens,
                                           'cacheWriteTokens': reply.cacheWriteTokens}
                        if self.citation_handles:
                            return _expand_compact_reply(reply, tuple(request.allowedFields), issued_citations)
                        return reply
        except BoundaryError:
            raise
        except (TimeoutError, httpx.TimeoutException):
            raise BoundaryError('TIMEOUT') from None
        except (httpx.HTTPError, OSError, ValueError, TypeError, RecursionError):
            raise BoundaryError('PROVIDER_FAILURE') from None
