"""Original PDF custody stays separate from model projections and finance state."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from eval.tests.test_workflow_pack import fixture_files, pdf_lines, write_pack
from poc.wayfarer_poc.application import Application
from poc.wayfarer_poc.common import AppUser
from poc.wayfarer_workflow.pack import load_pack
from poc.wayfarer_workflow.identity import Principal
from poc.wayfarer_workflow.store import WorkflowError


class OriginalDocumentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.archive = self.root / 'pack.zip'
        self.files = fixture_files(); write_pack(self.archive, self.files)
        self.pack = load_pack(self.archive)
        self.app = Application(self.root / 'app.sqlite')
        self.run = self.app.admit_pack(self.pack)['run_id']
        self.fo = AppUser('fo', 'finance', 'Finance', 'finance')
        self.engineer = AppUser('eng', 'engineer', 'Engineer', 'engineer')

    def claim(self):
        return self.app.claim_view(self.fo, self.run, 'C-1001')

    def doc(self):
        return next(d for d in self.claim()['documents'] if d['kind'] == 'claim')

    def test_original_bytes_and_metadata_without_changing_financial_snapshot(self):
        before = self.claim()
        self.assertTrue(hasattr(self.app, 'attach_originals_from_pack'), 'Original source attachment is missing')
        self.assertEqual(self.app.attach_originals_from_pack(self.archive), 4)
        doc = self.doc()
        raw = self.files[doc['name']]
        self.assertEqual(doc['original'], {'digest': hashlib.sha256(raw).hexdigest(), 'media_type': 'application/pdf', 'size': len(raw)})
        self.assertEqual(self.app.document_file(self.fo, doc['document_id'], doc['digest']), raw)
        after = self.claim()
        for field in ('revision_token', 'state', 'calculation', 'active_batch', 'revisions'):
            self.assertEqual(after[field], before[field])
        self.assertEqual(self.app.attach_originals_from_pack(self.archive), 0)
        with self.app._tx() as db:
            self.assertNotIn('PRIVATE_GUEST_SENTINEL', json.dumps(self.app._source_pack(db, self.run)))

    def test_projection_only_claim_is_explicitly_unavailable(self):
        self.assertTrue(hasattr(self.app, 'document_file'), 'Original document endpoint is missing')
        doc = self.doc()
        self.assertNotIn('original', doc)
        with self.assertRaisesRegex(WorkflowError, '^DOCUMENT_ORIGINAL_UNAVAILABLE$'):
            self.app.document_file(self.fo, doc['document_id'], doc['digest'])

    def test_reads_recheck_role_digest_revision_and_original_integrity(self):
        self.assertTrue(hasattr(self.app, 'attach_originals_from_pack'), 'Original source attachment is missing')
        self.app.attach_originals_from_pack(self.archive)
        doc = self.doc()
        for user, digest, code in ((None, doc['digest'], 'AUTHENTICATION_REQUIRED'), (self.engineer, doc['digest'], 'PERMISSION_DENIED'), (self.fo, 'wrong', 'STALE_DOCUMENT')):
            with self.subTest(code=code), self.assertRaisesRegex(WorkflowError, '^' + code + '$'):
                self.app.document_file(user, doc['document_id'], digest)
        with self.app._tx() as db:
            db.execute('UPDATE app_original_documents SET content=?', (b'%PDF-tampered',))
        with self.assertRaisesRegex(WorkflowError, '^DOCUMENT_INTEGRITY_FAILED$'):
            self.app.document_file(self.fo, doc['document_id'], doc['digest'])

    def test_original_stays_readable_when_extraction_is_unreadable(self):
        self.assertTrue(hasattr(self.app, 'attach_originals_from_pack'), 'Original source attachment is missing')
        self.app.attach_originals_from_pack(self.archive)
        doc = self.doc()
        with self.app._tx() as db:
            db.execute("UPDATE app_documents SET state='Unreadable' WHERE document_id=?", (doc['document_id'],))
        self.assertEqual(self.app.document_file(self.fo, doc['document_id'], doc['digest']), self.files[doc['name']])

    def test_revisions_keep_unchanged_original_and_old_revision_stays_stale(self):
        self.assertTrue(hasattr(self.app, 'attach_originals_from_pack'), 'Original source attachment is missing')
        self.app.attach_originals_from_pack(self.archive)
        old = self.doc(); current = self.claim()
        self.app.harness.correct(self.run, 'C-1001', {'days': 10}, current['revision_token'],
                                 Principal('fo', 'Finance', {'correct'}), 'correct-original-test', 'EVIDENCE_CORRECTION')
        with self.app._tx() as db:
            source = db.execute('SELECT source_json FROM app_sources WHERE run_id=? AND claim_id=? AND revision=?', (self.run, 'C-1001', current['revision'])).fetchone()[0]
            db.execute('INSERT INTO app_sources VALUES(?,?,?,?)', (self.run, 'C-1001', current['revision'] + 1, source))
            self.app._store_documents(db, self.run, 'C-1001', current['revision'] + 1, json.loads(source))
            new = next(d for d in self.app._documents(db, self.run, 'C-1001', current['revision'] + 1) if d['kind'] == 'claim')
        self.assertEqual(new['original'], old['original'])
        self.assertEqual(self.app.document_file(self.fo, new['document_id'], new['digest']), self.files[new['name']])
        with self.assertRaisesRegex(WorkflowError, '^STALE_DOCUMENT$'):
            self.app.document_file(self.fo, old['document_id'], old['digest'])

    def test_different_source_pack_cannot_attach_using_matching_filenames(self):
        self.assertTrue(hasattr(self.app, 'attach_originals_from_pack'), 'Original source attachment is missing')
        changed = deepcopy(self.files)
        changed['claims/C-1001/claim.pdf'] = pdf_lines(['Allowance claim EU-TST-2610-A', 'Total claimed $900.00'])
        other = self.root / 'other.zip'; write_pack(other, changed)
        self.assertEqual(self.app.attach_originals_from_pack(other), 0)
        self.assertNotIn('original', self.doc())
        with self.assertRaisesRegex(WorkflowError, '^DOCUMENT_SOURCE_MISMATCH$'):
            self.app.attach_originals(self.run, 'C-1001', {'claims/C-1001/claim.pdf': changed['claims/C-1001/claim.pdf']})

    def test_pack_with_same_extracted_text_but_different_original_bytes_is_not_attached(self):
        self.assertTrue(hasattr(self.app, 'attach_originals_from_pack'), 'Original source attachment is missing')
        changed = deepcopy(self.files)
        changed['claims/C-1001/rooming.pdf'] = pdf_lines(['GROUP ROOMING LIST', 'EU-TST-2610-A',
            'Guest name', 'DIFFERENT_PRIVATE_GUEST', 'Total 31 guests in 16 rooms'])
        other = self.root / 'different-original.zip'; write_pack(other, changed)
        self.assertEqual(load_pack(other)['claims'], self.pack['claims'])
        self.assertEqual(self.app.attach_originals_from_pack(other), 0)
        self.assertTrue(all('original' not in doc for doc in self.claim()['documents']))

    def test_archive_attachment_never_opens_checked_labels(self):
        self.assertTrue(hasattr(self.app, 'attach_originals_from_pack'), 'Original source attachment is missing')
        from poc.wayfarer_workflow.pack import _Source
        original = _Source.read
        def read(source, name):
            if name.endswith('checked_claims.csv'):
                raise AssertionError('Labels were read')
            return original(source, name)
        with patch.object(_Source, 'read', read):
            self.assertEqual(self.app.attach_originals_from_pack(self.archive), 4)
