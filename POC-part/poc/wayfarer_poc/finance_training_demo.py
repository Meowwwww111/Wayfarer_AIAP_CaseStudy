"""Seed an empty Finance queue from the pinned twenty-claim training recording.

Host-only setup: no labels are passed to admission, no provider calls are made,
and approvals, returns, flags and exports are never seeded.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from .maintenance_data import load_demo_bundle, original_document
from poc.wayfarer_workflow.runner import build_batch


def seed_training_claims(app):
    with app._tx() as db:
        if db.execute('SELECT 1 FROM h_claims LIMIT 1').fetchone():
            raise ValueError('EMPTY_CLAIM_QUEUE_REQUIRED')
    bundle = load_demo_bundle()
    pack = bundle['source_pack']
    recorded = bundle['replay']
    batch = build_batch(pack)
    batch.update(run_id='finance-training-' + bundle['source_digest'][:16],
                 inputs=deepcopy(recorded['inputs']), claims=deepcopy(recorded['claims']),
                 extractor=recorded['extractor'], usage={'external_calls': 0},
                 measurement_kind='Frozen training replay; no new provider execution')
    now = datetime.now(timezone.utc)
    metadata = {claim['claim_id']: {'received_at': (now + timedelta(seconds=index)).isoformat(),
                                  'destination': claim['tour_code']}
                for index, claim in enumerate(pack['claims'])}
    result = app.admit_pack(pack, predictions=batch, metadata=metadata)
    for claim in pack['claims']:
        documents = {section['document']: original_document(claim['claim_id'], section['document'])
                     for section in claim['sections']}
        app.attach_originals(result['run_id'], claim['claim_id'], documents)
    return result
