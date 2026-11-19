"""Actual arrivals plus trusted reference files, never archived claim evidence."""
from contextlib import ExitStack
from copy import deepcopy
import hashlib
from io import BytesIO
from pathlib import PurePosixPath
import re
from zipfile import BadZipFile, ZipFile

from poc.wayfarer_workflow.pack import _source, _policy, _csv, _pdf, _assemble
from poc.wayfarer_workflow.store import canonical, fingerprint

MAX_FILE = 20_000_000
MAX_TOTAL = 60_000_000
REFERENCES = ('allowance_policy.md', 'master_rate_sheet.xlsx',
              'tour_assignments.csv', 'hr_tour_leaders.csv')
CLAIM_ID = re.compile(r'(?<![A-Za-z0-9])C-[0-9]+(?![A-Za-z0-9])', re.I)


class ArrivalError(ValueError):
    pass


class References:
    def __init__(self, path):
        with ExitStack() as stack:
            source = _source(path, stack)
            self.policy = _policy(source)
            self.assignments = _csv(source, 'tour_assignments.csv', 'tour_code')
            self.hr = _csv(source, 'hr_tour_leaders.csv', 'tour_leader_id')
            self.digest = fingerprint(source.digests)


def _name(name, claim_id):
    if (type(name) is not str or len(name) > 250 or '\\' in name or ':' in name
            or '\x00' in name or name.startswith('/')
            or any(p in ('', '.', '..') for p in name.split('/'))):
        raise ArrivalError('UNSAFE_ATTACHMENT_NAME')
    parts = PurePosixPath(name).parts
    if len(parts) > 3 or any(cid.upper() != claim_id for cid in CLAIM_ID.findall(name)):
        raise ArrivalError('CLAIM_PACKAGE_MISMATCH')
    return parts[-1]


def unpack(claim_id, files):
    """One ZIP or a flat PDF set. Never extract an archive onto disk."""
    if type(files) is not dict or not 1 <= len(files) <= 16:
        raise ArrivalError('INVALID_CLAIM_PACKAGE')
    if any(type(v) is not bytes or len(v) > MAX_FILE for v in files.values()) or sum(map(len, files.values())) > MAX_TOTAL:
        raise ArrivalError('ATTACHMENT_TOO_LARGE')
    pdfs = {}

    def add(name, data):
        base = _name(name, claim_id)
        if not base.lower().endswith('.pdf'):
            raise ArrivalError('UNSUPPORTED_FILE_TYPE')
        if base.casefold() in {n.casefold() for n in pdfs}:
            raise ArrivalError('DUPLICATE_ATTACHMENT_NAME')
        if len(data) > MAX_FILE:
            raise ArrivalError('ATTACHMENT_TOO_LARGE')
        pdfs[base] = data

    zipped = [name for name in files if _name(name, claim_id).lower().endswith('.zip')]
    if zipped:
        if len(files) != 1:
            raise ArrivalError('AMBIGUOUS_CLAIM_PACKAGE')
        try:
            with ZipFile(BytesIO(files[zipped[0]])) as archive:
                entries = archive.infolist()
                if len(entries) > 32 or sum(e.file_size for e in entries) > MAX_TOTAL:
                    raise ArrivalError('ATTACHMENT_TOO_LARGE')
                for entry in entries:
                    _name(entry.filename.rstrip('/'), claim_id)
                    if entry.flag_bits & 1 or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                        raise ArrivalError('UNSAFE_ARCHIVE')
                    if entry.is_dir():
                        continue
                    if entry.file_size > MAX_FILE:
                        raise ArrivalError('ATTACHMENT_TOO_LARGE')
                    add(entry.filename, archive.read(entry))
        except (BadZipFile, RuntimeError, NotImplementedError, OSError):
            raise ArrivalError('INVALID_CLAIM_ARCHIVE') from None
    else:
        for name, data in files.items():
            add(name, data)
    if not pdfs or len(pdfs) > 16:
        raise ArrivalError('INVALID_CLAIM_PACKAGE')
    return pdfs


def project(claim_id, files, references, *, expected_ids):
    if claim_id not in expected_ids:
        raise ArrivalError('CLAIM_OUTSIDE_DEMO_SET')
    pdfs = unpack(claim_id, files)
    documents = [_pdf(data, f'claims/{claim_id}/{name}') for name, data in sorted(pdfs.items())]
    if any(cid.upper() != claim_id for d in documents if d['kind'] == 'claim'
           for cid in CLAIM_ID.findall(d['text'])):
        raise ArrivalError('CLAIM_PACKAGE_MISMATCH')
    claim = _assemble(claim_id, documents, references.assignments, references.hr)
    if claim.pop('_corrected', False):
        claim['issues'].append('AMBIGUOUS_CORRECTION')
    # The demo ten have no replacement family. New relations cannot borrow old
    # evidence, reviews or evaluations from the original workspace.
    if claim.get('replaces_claim_id'):
        claim['issues'].append('INTAKE_REPLACEMENT_REQUIRES_COMPLETE_FAMILY')
    claim['issues'] = sorted(set(claim['issues']))
    claim['input_fingerprint'] = fingerprint({'claim': claim, 'policy': references.policy})
    digests = {name: hashlib.sha256(data).hexdigest() for name, data in pdfs.items()}
    digest = fingerprint({'claim_id': claim_id, 'documents': digests, 'references': references.digest})
    return {'metadata': {'classification': 'fictional_benchmark', 'labels_loaded': False,
            'source_sha256': digest, 'claim_count': 1, 'projection_version': 'live-arrival-v1',
            'source_fingerprint_scope': 'actual_arrived_pdfs_and_trusted_references'},
            'policy': deepcopy(references.policy), 'claims': [claim]}
