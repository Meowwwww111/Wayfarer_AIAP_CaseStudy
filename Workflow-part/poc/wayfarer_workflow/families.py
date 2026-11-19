"""Reconcile received claim families using cited correction language, never IDs/order."""
from copy import deepcopy
import re

from .rules import calculate_batch

_RELATION = re.compile(r'\b(?:instead of|replaces?|supersedes?)\b', re.I)
_CLAIM_REFERENCE = re.compile(r'\b(?:claim|submission)\b|\bone I (?:sent|submitted)\b', re.I)
_RESOLVED = {'AMBIGUOUS_CORRECTION', 'AI_UNRESOLVED_REPLACEMENT',
             'INTAKE_REPLACEMENT_REQUIRES_COMPLETE_FAMILY'}


def reconcile_family(inputs, policy):
    """Resolve only a unique original; explicit chains are topologically ordered.

    Callers supply independently validated inputs from every received tour peer.
    A correction heading alone is insufficient evidence to infer a predecessor.
    """
    claims = deepcopy(inputs)
    by_id = {c['claim_id']: c for c in claims}
    def correction(c):
        return bool(c.get('replaces_claim_id') or any(
            x.get('field') == 'replaces_claim_id' and _RELATION.search(x.get('quote', ''))
            and _CLAIM_REFERENCE.search(x.get('quote', ''))
            for x in c.get('citations', [])))
    for claim in claims:
        if not claim.get('replaces_claim_id') and correction(claim):
            candidates = [other for other in claims if other['claim_id'] != claim['claim_id']
                          and other.get('tour_code') == claim.get('tour_code')
                          and claim.get('tour_leader_id')
                          and other.get('tour_leader_id') == claim['tour_leader_id']
                          and not correction(other)]
            if len(candidates) == 1:
                claim['replaces_claim_id'] = candidates[0]['claim_id']
        parent = by_id.get(claim.get('replaces_claim_id'))
        if parent and parent is not claim and parent.get('tour_code') == claim.get('tour_code'):
            if parent.get('tour_leader_id') == claim.get('tour_leader_id') and claim.get('tour_leader_id'):
                claim['issues'] = [x for x in claim.get('issues', []) if x not in _RESOLVED]
            else:
                claim['issues'] = sorted(set(claim.get('issues', []) + ['REPLACEMENT_IDENTITY_MISMATCH']))
                claim['replaces_claim_id'] = None
    # Arrival order and numeric claim IDs are not evidence of correction order.
    ordered, remaining = [], list(claims)
    while remaining:
        ready = [c for c in remaining if c.get('replaces_claim_id') not in {x['claim_id'] for x in remaining}]
        if not ready:  # Keep cycles intact for calculate_batch to reject.
            ordered.extend(remaining)
            break
        for claim in ready:
            ordered.append(claim)
            remaining.remove(claim)
    return {c['claim_id']: c for c in calculate_batch(ordered, policy)}
