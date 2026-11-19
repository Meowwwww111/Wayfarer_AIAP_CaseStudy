"""Private original PDFs for human review, separate from model evidence.

Only trusted host admission can attach files. Browser reads use opaque document
IDs and recheck the current revision, projection digest, and original checksum.
"""
from contextlib import ExitStack
import hashlib
import json

from poc.wayfarer_workflow.pack import MAX_FILE_BYTES, _source, _policy, _csv, _pdf, load_pack
from poc.wayfarer_workflow.store import WorkflowError, canonical, fingerprint
from .common import require_role


class OriginalsMixin:
    @staticmethod
    def initialize_originals(db):
        db.execute('''CREATE TABLE IF NOT EXISTS app_original_documents(
            run_id TEXT NOT NULL,claim_id TEXT NOT NULL,name TEXT NOT NULL,
            projection_digest TEXT NOT NULL,digest TEXT NOT NULL,size INTEGER NOT NULL,
            content BLOB NOT NULL,PRIMARY KEY(run_id,claim_id,name,projection_digest))''')

    @staticmethod
    def _original_metadata(db, document):
        original = db.execute('''SELECT digest,size FROM app_original_documents
            WHERE run_id=? AND claim_id=? AND name=? AND projection_digest=?''',
            (document['run_id'], document['claim_id'], document['name'], document['digest'])).fetchone()
        return {'digest': original['digest'], 'media_type': 'application/pdf', 'size': original['size']} if original else None

    def attach_originals(self, run_id, claim_id, documents):
        """Trusted host API; originals never enter model/source JSON or audits."""
        with self._admission_lock, self._tx() as db:
            return self._attach_originals(db, run_id, claim_id, documents)

    def _attach_originals(self, db, run_id, claim_id, documents):
        if (type(documents) is not dict or not 1 <= len(documents) <= 16
                or any(type(name) is not str or type(data) is not bytes or not 0 < len(data) <= MAX_FILE_BYTES
                       for name, data in documents.items())
                or sum(map(len, documents.values())) > 60_000_000):
            raise WorkflowError('INVALID_ORIGINAL_DOCUMENTS')
        current = self._claim(db, run_id, claim_id)
        stored = db.execute('SELECT source_json FROM app_sources WHERE run_id=? AND claim_id=? AND revision=?',
                            (run_id, claim_id, current['revision'])).fetchone()
        if stored is None:
            raise WorkflowError('SOURCE_NOT_FOUND')
        source = json.loads(stored['source_json'])
        attached = 0
        for name, content in documents.items():
            row = db.execute('SELECT * FROM app_documents WHERE run_id=? AND claim_id=? AND revision=? AND name=?',
                             (run_id, claim_id, current['revision'], name)).fetchone()
            expected = [s for s in source.get('sections', []) if s['document'] == name]
            if row is None or not expected:
                raise WorkflowError('DOCUMENT_SOURCE_MISMATCH')
            try:
                parsed = _pdf(content, name)
            except ValueError:
                raise WorkflowError('DOCUMENT_SOURCE_MISMATCH') from None
            actual = {key: parsed[key] for key in ('document', 'page', 'kind', 'text')}
            if len(expected) != 1 or canonical(actual) != canonical(expected[0]):
                raise WorkflowError('DOCUMENT_SOURCE_MISMATCH')
            digest = hashlib.sha256(content).hexdigest()
            prior = self._original_metadata(db, row)
            if prior:
                if prior['digest'] != digest or prior['size'] != len(content):
                    raise WorkflowError('ORIGINAL_DOCUMENT_CONFLICT')
                continue
            db.execute('INSERT INTO app_original_documents VALUES(?,?,?,?,?,?,?)',
                       (run_id, claim_id, name, row['digest'], digest, len(content), content))
            attached += 1
        return attached

    def attach_originals_from_pack(self, path):
        """Backfill only exact admitted source packs, without financial changes.

        Both the full consumed-member checksum and each complete source record
        must match custody. Names alone never associate a file with a claim.
        """
        pack = load_pack(path)
        with self._tx() as db:
            runs = [row['run_id'] for row in db.execute('SELECT run_id,payload FROM app_run_provenance')
                    if json.loads(row['payload']).get('source_sha256') == pack['metadata']['source_sha256']]
        if not runs:
            return 0
        originals = {}
        with ExitStack() as stack:
            source = _source(path, stack)
            _policy(source)
            _csv(source, 'tour_assignments.csv', 'tour_code')
            _csv(source, 'hr_tour_leaders.csv', 'tour_leader_id')
            for claim in pack['claims']:
                originals[claim['claim_id']] = {section['document']: source.read(section['document'])
                    for section in claim['sections']}
            if fingerprint(source.digests) != pack['metadata']['source_sha256']:
                raise WorkflowError('DOCUMENT_SOURCE_MISMATCH')
        attached = 0
        with self._admission_lock, self._tx() as db:
            for run in runs:
                for claim in pack['claims']:
                    stored = db.execute('''SELECT s.source_json FROM app_sources s JOIN h_claims c
                        ON s.run_id=c.run_id AND s.claim_id=c.claim_id AND s.revision=c.revision
                        WHERE s.run_id=? AND s.claim_id=?''', (run, claim['claim_id'])).fetchone()
                    if stored is not None and canonical(json.loads(stored['source_json'])) == canonical(claim):
                        attached += self._attach_originals(db, run, claim['claim_id'], originals[claim['claim_id']])
        return attached

    def document_file(self, user, document_id, expected_digest):
        require_role(user, 'finance')
        with self._tx() as db:
            row = db.execute('SELECT * FROM app_documents WHERE document_id=?', (document_id,)).fetchone()
            if row is None:
                raise WorkflowError('DOCUMENT_NOT_FOUND')
            current = self._claim(db, row['run_id'], row['claim_id'])
            if current['revision'] != row['revision'] or expected_digest != row['digest']:
                raise WorkflowError('STALE_DOCUMENT')
            original = db.execute('''SELECT digest,size,content FROM app_original_documents
                WHERE run_id=? AND claim_id=? AND name=? AND projection_digest=?''',
                (row['run_id'], row['claim_id'], row['name'], row['digest'])).fetchone()
            if original is None:
                raise WorkflowError('DOCUMENT_ORIGINAL_UNAVAILABLE')
            content = bytes(original['content'])
            if len(content) != original['size'] or hashlib.sha256(content).hexdigest() != original['digest']:
                raise WorkflowError('DOCUMENT_INTEGRITY_FAILED')
            return content
