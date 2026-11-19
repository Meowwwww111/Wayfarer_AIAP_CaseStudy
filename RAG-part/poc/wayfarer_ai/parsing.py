"""Explicit parser for labelled SYNTHETIC sections, never raw OCR.

This fixture grammar is not a PDF extractor or a measured model. Unknown keys
(including document instructions) confer no capabilities and are ignored.
"""
from __future__ import annotations

import json
import re
from pydantic import ValidationError
from .contracts import Fact, FIELD_UNITS

UNITS = FIELD_UNITS


def parse_value(field: str, raw: str):
    """Return an exact schema-permitted candidate, or explicit unknown (None)."""
    if raw.lower() in {'unknown', 'null', '?', ''}:
        return None
    value = raw
    if field == 'passengerCount':
        if not re.fullmatch(r'0|[1-9][0-9]{0,5}', raw):
            return None
        value = int(raw)
    try:
        return Fact(factId='parse-check', claimId='synthetic-check', field=field,
                    value=value, unit=UNITS[field], citations=[]).value
    except (ValidationError, KeyError, ValueError):
        return None


def labelled_values(text: str, allowed_fields):
    for line in text.splitlines():
        key, separator, raw = line.partition(':')
        if separator and key in allowed_fields:
            yield key, parse_value(key, raw.strip())


def value_key(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


def observe(request, passages):
    """Index source values, preserving all distinct facts and exact citations."""
    observations = {field: {} for field in request.allowedFields}
    unreadable = []
    policy_passages = []
    policy_ids = {ref.evidenceId for ref in request.policyRefs}
    for passage in passages:
        if not passage.readable:
            if passage.citation.evidenceId not in policy_ids:
                unreadable.append(passage.citation)
            continue
        if passage.citation.evidenceId in policy_ids:
            if any(field in passage.text for field in request.allowedFields):
                policy_passages.append(passage.citation)
            continue
        for field, value in labelled_values(passage.text, request.allowedFields):
            entry = observations[field].setdefault(value_key(value), {'value': value, 'citations': []})
            if passage.citation not in entry['citations']:
                entry['citations'].append(passage.citation)
    return observations, unreadable, policy_passages
