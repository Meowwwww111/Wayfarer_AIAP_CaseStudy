"""Pure exact-cent calculations for the fictional Wayfarer policy.

ReviewReady is an amount ready for human review, never an approval. Corrections
are reconciled over the complete ordered batch before any claim is superseded.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from decimal import Decimal, localcontext
import re


_MONEY = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]{1,2})?\Z")
_CLAIM_ID = re.compile(r"C-[A-Za-z0-9][A-Za-z0-9._-]{0,125}\Z")
_SAFE_CODE = re.compile(r"[A-Z][A-Z0-9_]{1,63}\Z")
_FINGERPRINT = re.compile(r"[a-fA-F0-9]{64}\Z")
_DEPARTURE = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]\Z")


def _money(value):
    if type(value) is not str or len(value) > 128 or not _MONEY.fullmatch(value):
        return None
    return Decimal(value)


def _text(value):
    return type(value) is str and 0 < len(value) <= 128 and value.strip() == value and all(ord(char) >= 32 for char in value)


def _valid_claim_id(value):
    return type(value) is str and _CLAIM_ID.fullmatch(value) is not None


def _unique(values):
    return list(dict.fromkeys(values))


def _valid_citation(citation):
    return (isinstance(citation, dict)
            and _text(citation.get("field"))
            and _text(citation.get("document"))
            and ((type(citation.get("page")) is int and citation["page"] > 0)
                 or ("page" in citation and citation["page"] is None
                     and citation["document"].lower().endswith((".csv", ".xlsx", ".md", ".docx"))))
            and type(citation.get("quote")) is str and bool(citation["quote"].strip()))


def _calculate(claim, policy, *, superseded_by=None, reconciled=False):
    claim = claim if isinstance(claim, dict) else {}
    reasons = []
    claimed = _money(claim.get("claimed_amount"))
    claim_id = claim.get("claim_id") if _valid_claim_id(claim.get("claim_id")) else None
    tour_code = claim.get("tour_code") if _text(claim.get("tour_code")) else None
    fingerprint = claim.get("input_fingerprint")
    fingerprint = fingerprint if type(fingerprint) is str and _FINGERPRINT.fullmatch(fingerprint) else None
    source_citations = claim.get("citations")
    citations = [deepcopy({field: citation[field] for field in ("field", "document", "page", "quote")})
                 for citation in source_citations if _valid_citation(citation)] if type(source_citations) is list else []
    result = {
        "claim_id": claim_id, "tour_code": tour_code, "status": "NeedsInformation",
        "claimed_amount": format(claimed, ".2f") if claimed is not None else None,
        "calculated_amount": None, "delta": None, "line_items": [],
        "reasons": reasons, "citations": citations, "input_fingerprint": fingerprint,
    }
    if claim_id is None:
        reasons.append("INVALID_CLAIM_ID")
    if tour_code is None:
        reasons.append("INVALID_TOUR_CODE")
    if claimed is None:
        reasons.append("INVALID_CLAIMED_AMOUNT")
    if fingerprint is None:
        reasons.append("INVALID_INPUT_FINGERPRINT")
    if type(source_citations) is not list or not source_citations or len(citations) != len(source_citations):
        reasons.append("INVALID_EVIDENCE_CITATIONS")

    issues = claim.get("issues", [])
    if type(issues) is not list:
        reasons.append("INVALID_INPUT_ISSUES")
    else:
        reasons.extend(code if type(code) is str and _SAFE_CODE.fullmatch(code) else "INVALID_INPUT_ISSUE" for code in issues)

    # Supersession is a batch reconciliation decision, independent of the old
    # claim's incomplete extraction. It cannot create a payable amount.
    if superseded_by is not None:
        if not _valid_claim_id(superseded_by) or superseded_by == claim_id:
            reasons.append("INVALID_REPLACEMENT")
        elif claim_id is not None and tour_code is not None:
            with localcontext() as context:
                context.prec = max(50, len(str(claimed)) + 4)
                result.update(status="Superseded", calculated_amount="0.00",
                              delta=format(-claimed, ".2f") if claimed is not None else None,
                              superseded_by=superseded_by,
                              line_items=[{"rule": "SUPERSEDED_CLAIM", "description": "Replaced by an explicit later claim", "amount": "0.00"}])
            result["reasons"] = _unique(reasons + ["SUPERSEDED_CLAIM"])
            return result

    if claim.get("replaces_claim_id") is not None and not reconciled:
        reasons.append("REPLACEMENT_RECONCILIATION_REQUIRED")
    if not _text(claim.get("tour_leader_id")):
        reasons.append("INVALID_TOUR_LEADER_ID")
    days = claim.get("days")
    if type(days) is not int or days <= 0:
        reasons.append("INVALID_DAYS")
    region = claim.get("region")
    if type(region) is not str or region not in ("AS", "AU", "EU"):
        reasons.append("INVALID_REGION")
    hr_status = claim.get("hr_status")
    if claim.get("ops_status") is None and (type(hr_status) is not str or hr_status not in ("staff", "freelancer")):
        reasons.append("INVALID_HR_STATUS")
    departure = claim.get("scheduled_departure")
    if type(departure) is not str or not _DEPARTURE.fullmatch(departure):
        reasons.append("INVALID_SCHEDULED_DEPARTURE")
    guests = claim.get("rooming_guests")
    if type(guests) is not int or guests < 0:
        reasons.append("INVALID_ROOMING_GUESTS")

    amended = any(claim.get(name) is not None for name in ("ops_status", "ops_daily_rate", "ops_total"))
    ops_status = claim.get("ops_status")
    if ops_status is not None and (type(ops_status) is not str or ops_status not in ("staff", "freelancer")):
        reasons.append("INVALID_OPS_STATUS")
    ops_rate = _money(claim.get("ops_daily_rate"))
    ops_total = _money(claim.get("ops_total"))
    for field, value in (("ops_daily_rate", ops_rate), ("ops_total", ops_total)):
        if claim.get(field) is not None and value is None:
            reasons.append("INVALID_" + field.upper())

    policy = policy if isinstance(policy, dict) else {}
    if not _text(policy.get("version")):
        reasons.append("MISSING_POLICY_VERSION")
    midnight = _money(policy.get("midnight_amount"))
    large_group = _money(policy.get("large_group_amount"))
    if midnight is None:
        reasons.append("INVALID_POLICY_MIDNIGHT_AMOUNT")
    if large_group is None:
        reasons.append("INVALID_POLICY_LARGE_GROUP_AMOUNT")
    rates = policy.get("daily_rates")
    region_rates = rates.get(region) if isinstance(rates, dict) and type(region) is str else None
    status = ops_status if ops_status is not None else hr_status
    daily_rate = ops_rate
    if daily_rate is None and claim.get("ops_daily_rate") is None:
        daily_rate = _money(region_rates.get(status)) if isinstance(region_rates, dict) and type(status) is str else None
    if daily_rate is None:
        reasons.append("MISSING_DAILY_RATE")
    if reasons:
        result["reasons"] = _unique(reasons + (["OPS_AMENDMENT_REVIEW"] if amended else []))
        return result

    with localcontext() as context:
        context.prec = max(50, len(str(days)) + max(len(str(value)) for value in (daily_rate, midnight, large_group, ops_total, claimed)) + 10)
        base = daily_rate * days
        items = [{"rule": "DAILY_ALLOWANCE", "description": "Assignment days at applicable daily rate", "amount": format(base, ".2f")}]
        total = base
        if departure <= "05:59":
            items.append({"rule": "MIDNIGHT_DEPARTURE", "description": "Scheduled outbound departure from 00:00 through 05:59", "amount": format(midnight, ".2f")})
            total += midnight
        if guests >= 31:
            items.append({"rule": "LARGE_GROUP", "description": "At least 31 hotel guests excluding the tour leader", "amount": format(large_group, ".2f")})
            total += large_group
        if ops_total is not None:
            items.append({"rule": "OPS_TOTAL_OVERRIDE", "description": "Ops amended total replaces the policy calculation", "amount": format(ops_total - total, ".2f")})
            total = ops_total
        delta = total - claimed
        if amended:
            reasons.append("OPS_AMENDMENT_REVIEW")
        if delta != 0:
            reasons.append("CLAIM_AMOUNT_MISMATCH")
        result.update(status="ReviewReady", calculated_amount=format(total, ".2f"),
                      delta=format(delta, ".2f"), line_items=items,
                      policy_version=policy["version"], daily_rate=format(daily_rate, ".2f"))
    return result


def calculate_claim(claim, policy, *, superseded_by=None):
    """Calculate one normalized claim; replacement links require batch custody."""
    return _calculate(claim, policy, superseded_by=superseded_by)


def calculate_batch(claims, policy):
    """Reconcile explicit ordered corrections, blocking ambiguous tour groups.

    A valid tour correction history is one linear chain over all claims for that
    tour. Unknown, forward, cross-tour and cyclic references cannot supersede an
    original. Duplicate identities and unlinked/branched histories block review.
    """
    claims = list(claims)
    identifiers = defaultdict(list)
    tours = defaultdict(list)
    blocked = defaultdict(list)
    edges = {}
    for index, claim in enumerate(claims):
        claim = claim if isinstance(claim, dict) else {}
        if _valid_claim_id(claim.get("claim_id")):
            identifiers[claim["claim_id"]].append(index)
        if _text(claim.get("tour_code")):
            tours[claim["tour_code"]].append(index)
    for positions in identifiers.values():
        if len(positions) > 1:
            for index in positions:
                blocked[index].append("DUPLICATE_CLAIM_ID")
    raw_edges = {}
    for index, claim in enumerate(claims):
        claim = claim if isinstance(claim, dict) else {}
        previous = claim.get("replaces_claim_id")
        if previous is None:
            continue
        matches = identifiers.get(previous, []) if _valid_claim_id(previous) else []
        if len(matches) != 1:
            blocked[index].append("INVALID_REPLACEMENT")
            continue
        parent = matches[0]
        raw_edges[index] = parent
        same_tour = _text(claim.get("tour_code")) and claim.get("tour_code") == claims[parent].get("tour_code")
        if parent >= index or not same_tour or blocked[parent] or blocked[index]:
            blocked[index].append("INVALID_REPLACEMENT")
        else:
            edges[index] = parent
    # Detect cycles separately so an operator sees why a forward link is unsafe.
    for index in raw_edges:
        path = []
        current = index
        while current in raw_edges and current not in path:
            path.append(current)
            current = raw_edges[current]
        if current in path:
            for member in path[path.index(current):]:
                blocked[member].append("REPLACEMENT_CYCLE")
    successors = defaultdict(list)
    for child, parent in edges.items():
        successors[parent].append(child)
    superseded = {}
    for members in tours.values():
        if len(members) == 1:
            continue
        member_edges = [(child, parent) for child, parent in edges.items() if child in members]
        valid_chain = (len(member_edges) == len(members) - 1
                       and all(not blocked[index] for index in members)
                       and all(len(successors[index]) <= 1 for index in members))
        if not valid_chain:
            for index in members:
                blocked[index].append("DUPLICATE_TOUR_CLAIMS")
            continue
        for child, parent in member_edges:
            superseded[parent] = claims[child]["claim_id"]
    results = []
    for index, claim in enumerate(claims):
        result = _calculate(claim, policy, superseded_by=superseded.get(index), reconciled=True)
        if blocked[index]:
            result.update(status="NeedsInformation", calculated_amount=None, delta=None, line_items=[])
            result["reasons"] = _unique(result["reasons"] + blocked[index])
        results.append(result)
    return results
