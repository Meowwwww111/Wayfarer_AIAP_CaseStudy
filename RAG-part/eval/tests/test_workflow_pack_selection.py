"""Selected evidence reads stay inside a declared claim partition.

All documents are synthetic C-100x test fixtures. No original claim PDFs or
checked labels are opened by these tests.
"""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from eval.tests.test_workflow_pack import fixture_files, pdf_lines, write_pack
from poc.wayfarer_workflow import pack as pack_module
from poc.wayfarer_workflow.rules import calculate_batch


def two_claim_files(*, corrected=False, explicit=False):
    files = fixture_files()
    for name, value in list(files.items()):
        if name.startswith('claims/C-1001/'):
            files[name.replace('C-1001', 'C-1002')] = value
    if corrected:
        relation = 'This replaces C-1001.' if explicit else 'Please use this claim instead of the earlier claim.'
        files['claims/C-1002/claim.pdf'] = pdf_lines([
            'CORRECTED claim EU-TST-2610-A', relation, 'Total $800.00',
        ])
    return files


class WorkflowPackSelectionTests(unittest.TestCase):
    def with_pack(self, files, *, outer=False):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name) / 'pack.zip'
        write_pack(path, files, outer=outer)
        return path

    def test_excluded_pdfs_are_never_read_or_decoded_and_labels_stay_out(self):
        files = two_claim_files()
        # Excluded malformed bytes make an accidental broad parse fail even
        # without the read guards. Selected evidence remains real PDF parsing.
        files['claims/C-1002/claim.pdf'] = b'EXCLUDED_NOT_A_PDF'
        path = self.with_pack(files, outer=True)
        reads, parses = [], []
        original_read, original_pdf = pack_module._Source.read, pack_module._pdf
        original_zip_read = ZipFile.read

        def guarded_read(source, name):
            self.assertFalse(name.startswith('claims/C-1002/'), 'excluded claim bytes were opened')
            self.assertFalse(name.endswith('checked_claims.csv'), 'labels were opened')
            reads.append(name)
            return original_read(source, name)

        def guarded_pdf(data, document):
            self.assertTrue(document.startswith('claims/C-1001/'), 'excluded PDF reached the parser')
            parses.append(document)
            return original_pdf(data, document)

        def guarded_zip_read(archive, name, *args, **kwargs):
            filename = name.filename if hasattr(name, 'filename') else str(name)
            self.assertFalse(filename.endswith('checked_claims.csv'), 'labels reached archive IO')
            return original_zip_read(archive, name, *args, **kwargs)

        with patch.object(pack_module._Source, 'read', guarded_read), patch.object(pack_module, '_pdf', guarded_pdf), patch.object(ZipFile, 'read', guarded_zip_read):
            result = pack_module.load_pack(path, claim_ids=['C-1001'])
        self.assertEqual([c['claim_id'] for c in result['claims']], ['C-1001'])
        self.assertEqual(set(reads), {
            'allowance_policy.md', 'master_rate_sheet.xlsx',
            'tour_assignments.csv', 'hr_tour_leaders.csv',
            'claims/C-1001/claim.pdf', 'claims/C-1001/manifest.pdf',
            'claims/C-1001/rooming.pdf', 'claims/C-1001/boarding.pdf',
        })
        self.assertEqual(set(parses), {name for name in reads if name.endswith('.pdf')})
        self.assertEqual(result['metadata']['selected_claim_ids'], ['C-1001'])
        self.assertEqual(result['metadata']['corpus_claim_count'], 2)
        self.assertFalse(result['metadata']['labels_loaded'])

    def test_invalid_unknown_duplicate_and_oversized_selection_fail_before_member_reads(self):
        path = self.with_pack(two_claim_files())
        invalid = [[], (), 'C-1001', {'C-1001'}, {'claim_id': 'C-1001'},
                   ['C-1001', 'C-1001'], ['C-9999'], ['C-1001', 'C-9999'],
                   ['c-1001'], [' C-1001'], ['C-1001 '], ['../C-1001'],
                   ['C-١٠٠١'], [True], [None], [['C-1001']],
                   ['C-' + '1' * 128], ['C-' + str(i) for i in range(1001)]]
        for requested in invalid:
            with self.subTest(requested=repr(requested)[:80]), patch.object(pack_module._Source, 'read', side_effect=AssertionError('invalid selection caused evidence IO')):
                with self.assertRaisesRegex(ValueError, '^INVALID_PACK$'):
                    pack_module.load_pack(path, claim_ids=requested)

    def test_complete_family_selection_keeps_corpus_order_and_valid_financial_reconciliation(self):
        path = self.with_pack(two_claim_files(corrected=True))
        selected = pack_module.load_pack(path, claim_ids=('C-1002', 'C-1001'))
        self.assertEqual([c['claim_id'] for c in selected['claims']], ['C-1001', 'C-1002'])
        self.assertEqual(selected['metadata']['selected_claim_ids'], ['C-1001', 'C-1002'])
        self.assertEqual(selected['claims'][1]['replaces_claim_id'], 'C-1001')
        results = calculate_batch(selected['claims'], selected['policy'])
        self.assertEqual([c['status'] for c in results], ['Superseded', 'ReviewReady'])
        self.assertEqual([c['calculated_amount'] for c in results], ['0.00', '820.00'])

    def test_excluded_implicit_predecessor_cannot_be_invented(self):
        path = self.with_pack(two_claim_files(corrected=True))
        selected = pack_module.load_pack(path, claim_ids=['C-1002'])
        claim = selected['claims'][0]
        self.assertIsNone(claim['replaces_claim_id'])
        self.assertIn('AMBIGUOUS_CORRECTION', claim['issues'])
        result = calculate_batch(selected['claims'], selected['policy'])[0]
        self.assertEqual(result['status'], 'NeedsInformation')
        self.assertIsNone(result['calculated_amount'])

    def test_explicit_excluded_predecessor_stays_evidence_bound_and_blocks_payment(self):
        path = self.with_pack(two_claim_files(corrected=True, explicit=True))
        selected = pack_module.load_pack(path, claim_ids=['C-1002'])
        self.assertEqual(selected['claims'][0]['replaces_claim_id'], 'C-1001')
        result = calculate_batch(selected['claims'], selected['policy'])[0]
        self.assertEqual(result['status'], 'NeedsInformation')
        self.assertIn('INVALID_REPLACEMENT', result['reasons'])
        self.assertIsNone(result['calculated_amount'])

    def test_missing_selected_document_remains_an_issue_not_a_dropped_claim(self):
        files = two_claim_files()
        del files['claims/C-1002/rooming.pdf']
        path = self.with_pack(files)
        selected = pack_module.load_pack(path, claim_ids=['C-1002'])
        self.assertEqual(len(selected['claims']), 1)
        self.assertEqual(selected['claims'][0]['claim_id'], 'C-1002')
        self.assertIn('MISSING_ROOMING_LIST', selected['claims'][0]['issues'])
        self.assertIsNone(selected['claims'][0]['rooming_guests'])

    def test_default_full_contract_and_consumed_source_digest_are_preserved(self):
        path = self.with_pack(two_claim_files(corrected=True))
        full = pack_module.load_pack(path)
        explicit_default = pack_module.load_pack(path, claim_ids=None)
        all_selected = pack_module.load_pack(path, claim_ids=['C-1002', 'C-1001'])
        self.assertEqual(explicit_default, full)
        self.assertEqual(set(full['metadata']), {
            'classification', 'claim_count', 'tour_count', 'hr_count', 'labels_loaded',
            'claimed_tour_count', 'source_sha256', 'source_fingerprint_scope', 'projection_version',
        })
        self.assertEqual(full['metadata']['claim_count'], 2)
        self.assertEqual(full['claims'], all_selected['claims'])
        self.assertEqual(full['policy'], all_selected['policy'])
        self.assertEqual(full['metadata']['source_sha256'], all_selected['metadata']['source_sha256'])

    def test_excluded_pdf_mutations_do_not_change_selected_source_fingerprint(self):
        original = two_claim_files()
        changed = dict(original)
        changed['claims/C-1002/rooming.pdf'] = pdf_lines(['EXCLUDED FIXTURE CHANGED'])
        first = pack_module.load_pack(self.with_pack(original), claim_ids=['C-1001'])
        second = pack_module.load_pack(self.with_pack(changed), claim_ids=['C-1001'])
        self.assertEqual(first, second)
        self.assertNotEqual(pack_module.load_pack(self.with_pack(original))['metadata']['source_sha256'],
                            pack_module.load_pack(self.with_pack(changed))['metadata']['source_sha256'])

    def test_directory_selection_applies_same_read_boundary(self):
        files = two_claim_files()
        files['claims/C-1002/manifest.pdf'] = b'EXCLUDED_DIRECTORY_PDF'
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        selected = pack_module.load_pack(root, claim_ids=['C-1001'])
        self.assertEqual([c['claim_id'] for c in selected['claims']], ['C-1001'])
        self.assertEqual(selected['metadata']['corpus_claim_count'], 2)


if __name__ == '__main__':
    unittest.main()
