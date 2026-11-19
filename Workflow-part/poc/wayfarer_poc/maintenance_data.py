"""Frozen, fictional training evidence for the isolated maintenance demo.

The JSON is a reviewed development artifact. Loading it makes no provider calls,
reads no retained test results and opens no application database. Source-only
material lives under ``source_pack``; expected references are kept separately.
"""
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
from zipfile import BadZipFile

from poc.wayfarer_workflow.pack import DEFAULT_PACK, _source
from poc.wayfarer_workflow.runner import MODEL_FIELDS
from poc.wayfarer_workflow.store import fingerprint


TRAIN_IDS = ('C-0901', 'C-0905', 'C-0906', 'C-0907', 'C-0908', 'C-0909',
             'C-0911', 'C-0912', 'C-0916', 'C-0917', 'C-0918', 'C-0919',
             'C-0920', 'C-0921', 'C-0922', 'C-0924', 'C-0927', 'C-0928',
             'C-0929', 'C-0930')
_BUNDLE_PATH = Path(__file__).with_name('data') / 'maintenance-demo.json'
_BUNDLE_SHA256 = '3357785877fa4791e041a700e8d68e301c1f3df564918840c1c06c021a1dc01c'
# Approved current adapter for presenting the recorded v3 sandbox. This pin
# describes replay compatibility, not the byte identity of historical code.
# Changes to effective instructions/rules require a new review and recording;
# an empty addendum alone never authorizes attaching unrelated old results.
PREPARED_REPLAY_MANIFEST_SHA256 = 'cc73815772fbbb667a4a9777d42c95585f151f991297a967aed705b8e666e501'


def load_demo_bundle():
    """Return a fresh verified training bundle, never shared mutable state.

    The pinned canonical digest covers every source, reference and historical
    prediction. Separate source/reference digests are useful to evaluation
    consumers, but cannot authorize changes to this frozen artifact.

    All six field keys must be present. An explicit null is a reviewed absent
    value; ``unknown_fields`` names any unreviewed values. Missing labels must
    remain missing evidence, rather than becoming a matching null prediction.
    """
    try:
        bundle = json.loads(_BUNDLE_PATH.read_text(encoding='utf-8'))
        artifact_digest = bundle.pop('artifact_digest')
        if artifact_digest != _BUNDLE_SHA256 or fingerprint(bundle) != _BUNDLE_SHA256:
            raise ValueError
        bundle['artifact_digest'] = artifact_digest
        if (bundle['train_ids'] != list(TRAIN_IDS)
                or set(bundle['labels']) != set(TRAIN_IDS)
                or fingerprint(bundle['source_pack']) != bundle['source_digest']
                or fingerprint(bundle['labels']) != bundle['labels_digest']
                or bundle['source_pack']['metadata']['labels_loaded'] is not False):
            raise ValueError
        for rows in (bundle['source_pack']['claims'], bundle['baseline']['inputs'],
                     bundle['baseline']['claims'], bundle['replay']['inputs'], bundle['replay']['claims']):
            if [row['claim_id'] for row in rows] != list(TRAIN_IDS):
                raise ValueError
        for claim_id in TRAIN_IDS:
            reference = bundle['labels'][claim_id]
            if (set(reference['fields']) != set(MODEL_FIELDS)
                    or not isinstance(reference['unknown_fields'], list)
                    or not set(reference['unknown_fields']) <= set(MODEL_FIELDS)):
                raise ValueError
        return bundle
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise ValueError('INVALID_MAINTENANCE_BUNDLE') from None


def original_document(claim_id, document_id):
    """Return the original trusted PDF for an exact admitted training document.

    Document IDs are the full approved relative archive names, not paths to
    resolve on the local filesystem. Membership is checked before opening the
    archive; the returned bytes must also match the frozen document digest.
    """
    bundle = load_demo_bundle()
    if type(claim_id) is not str or type(document_id) is not str:
        raise ValueError('MAINTENANCE_DOCUMENT_NOT_FOUND')
    claim = next((row for row in bundle['source_pack']['claims']
                  if row['claim_id'] == claim_id), None)
    if claim is None or document_id not in {section['document'] for section in claim['sections']}:
        raise ValueError('MAINTENANCE_DOCUMENT_NOT_FOUND')
    try:
        with ExitStack() as stack:
            source = _source(DEFAULT_PACK, stack)
            content = source.read(document_id)
        if (not content.startswith(b'%PDF-')
                or hashlib.sha256(content).hexdigest() != bundle['original_document_digests'][document_id]):
            raise ValueError
        return content
    except (OSError, ValueError, KeyError, BadZipFile):
        raise ValueError('MAINTENANCE_DOCUMENT_NOT_FOUND') from None
