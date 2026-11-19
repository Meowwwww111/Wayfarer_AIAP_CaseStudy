"""Frozen maintenance evidence checks; no provider or Finance database access."""
from copy import deepcopy
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from poc.wayfarer_workflow.pack import DEFAULT_PACK, load_pack
from poc.wayfarer_workflow.runner import MODEL_FIELDS


TRAIN_IDS = ('C-0901', 'C-0905', 'C-0906', 'C-0907', 'C-0908', 'C-0909',
             'C-0911', 'C-0912', 'C-0916', 'C-0917', 'C-0918', 'C-0919',
             'C-0920', 'C-0921', 'C-0922', 'C-0924', 'C-0927', 'C-0928',
             'C-0929', 'C-0930')
# Transcribed from the admitted fictional PDF sections, before consulting v3
# output. None means a reviewed absence, not an unreviewed/missing field label.
REVIEWED_FIELDS = {
    'C-0901': ('08:45', 18, '350.00', None, None, None),
    'C-0905': ('07:25', 24, '540.00', None, None, None),
    'C-0906': ('23:20', 30, '1140.00', None, None, None),
    'C-0907': ('07:25', 24, '480.00', None, None, None),
    'C-0908': ('09:05', 35, '460.00', None, None, None),
    'C-0909': ('01:30', 23, '860.00', None, None, None),
    'C-0911': ('00:00', 25, '720.00', None, None, None),
    'C-0912': ('08:10', 33, '510.00', None, None, None),
    'C-0916': ('10:05', 18, '600.00', None, '75.00', None),
    'C-0917': ('23:55', 29, '1110.00', 'staff', None, None),
    'C-0918': ('09:20', 22, '595.00', None, None, None),
    'C-0919': ('07:40', 21, '240.00', None, None, None),
    'C-0920': ('02:10', 33, '1015.00', None, None, None),
    'C-0921': ('01:15', 22, '480.00', None, None, None),
    'C-0922': ('23:15', 30, '1240.00', None, None, None),
    'C-0924': ('23:40', 28, '950.00', None, None, None),
    'C-0927': ('02:05', 20, '860.00', None, '100.00', '860.00'),
    'C-0928': ('22:15', 31, '520.00', None, None, None),
    'C-0929': ('23:45', 22, '720.00', None, None, None),
    'C-0930': ('09:50', 19, '350.00', None, None, None),
}


class MaintenanceDataTests(unittest.TestCase):
    def setUp(self):
        try:
            self.data = importlib.import_module('poc.wayfarer_poc.maintenance_data')
        except ModuleNotFoundError:
            self.fail('The public maintenance evidence loader has not been implemented')
        self.bundle = self.data.load_demo_bundle()

    def test_bundle_contains_only_frozen_training_sources_and_predictions(self):
        self.assertEqual(self.bundle['train_ids'], list(TRAIN_IDS))
        self.assertEqual(set(self.bundle['labels']), set(TRAIN_IDS))
        self.assertEqual(self.bundle['source_pack'], load_pack(DEFAULT_PACK, claim_ids=list(TRAIN_IDS)))
        self.assertFalse(self.bundle['source_pack']['metadata']['labels_loaded'])
        for version in ('baseline', 'replay'):
            for key in ('inputs', 'claims'):
                self.assertEqual([row['claim_id'] for row in self.bundle[version][key]], list(TRAIN_IDS))
        for row in self.bundle['source_pack']['claims']:
            self.assertNotIn('expected_amount', row)
            self.assertNotIn('labels', row)

    def test_recorded_amounts_retain_actual_seventeen_and_twenty_correct_results(self):
        labels = self.bundle['labels']
        baseline = self.bundle['baseline']
        replay = self.bundle['replay']
        baseline_wrong = [row['claim_id'] for row in baseline['claims']
                          if row['calculated_amount'] != labels[row['claim_id']]['amount']]
        self.assertEqual(baseline_wrong, ['C-0911', 'C-0916', 'C-0927'])
        self.assertEqual(sum(row['calculated_amount'] == labels[row['claim_id']]['amount']
                             for row in replay['claims']), 20)
        self.assertIn('recorded', baseline['label'].lower())
        self.assertIn('recorded', replay['label'].lower())
        self.assertIsNone(baseline['usage'])
        self.assertIsNone(baseline['elapsed_ms'])
        self.assertIsNone(baseline['recorded_at'])
        self.assertEqual(replay['usage']['external_calls'], 20)
        self.assertEqual(replay['usage']['model_input_tokens'], 16906)
        self.assertEqual(replay['usage']['model_output_tokens'], 4115)
        self.assertEqual(replay['elapsed_ms'], 65684.406)
        self.assertEqual(replay['recorded_at'], '2026-11-19T02:01:03.206234+00:00')

    def test_reference_fields_use_reviewed_source_values_and_resolvable_quotes(self):
        source = {row['claim_id']: row for row in self.bundle['source_pack']['claims']}
        for cid, values in REVIEWED_FIELDS.items():
            with self.subTest(claim_id=cid):
                label = self.bundle['labels'][cid]
                self.assertEqual(tuple(label['fields']), MODEL_FIELDS)
                self.assertEqual(tuple(label['fields'][field] for field in MODEL_FIELDS), values)
                self.assertEqual(label['unknown_fields'], [])
                self.assertIn('Developer-reviewed fictional source reference', label['provenance'])
                self.assertIn('not independently client-validated', label['provenance'])
                for field, value in label['fields'].items():
                    if value is not None:
                        self.assertTrue(any(c['field'] == field for c in label['citations']))
                for citation in label['citations']:
                    self.assertIn(citation['field'], MODEL_FIELDS)
                    self.assertTrue(any(section['document'] == citation['document']
                                        and section['page'] == citation['page']
                                        and citation['quote'] in section['text']
                                        for section in source[cid]['sections']))

    def test_loader_returns_fresh_copies_after_consumer_changes(self):
        self.bundle['labels']['C-0916']['fields']['ops_daily_rate'] = '999.00'
        self.bundle['source_pack']['claims'].clear()
        self.bundle['baseline']['claims'].clear()
        next_bundle = self.data.load_demo_bundle()
        self.assertEqual(next_bundle['labels']['C-0916']['fields']['ops_daily_rate'], '75.00')
        self.assertEqual(len(next_bundle['source_pack']['claims']), 20)
        self.assertEqual(len(next_bundle['baseline']['claims']), 20)

    def test_loader_rejects_modified_references_sources_and_recorded_results(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'maintenance-demo.json'
            edits = [lambda b: b['labels']['C-0916']['fields'].pop('ops_daily_rate'),
                     lambda b: b['source_pack']['claims'][0]['sections'][0].update(text='changed'),
                     lambda b: b['baseline']['claims'][0].update(calculated_amount='999.00')]
            for edit in edits:
                value = deepcopy(self.bundle)
                edit(value)
                path.write_text(json.dumps(value), encoding='utf-8')
                with patch.object(self.data, '_BUNDLE_PATH', path):
                    with self.assertRaisesRegex(ValueError, 'INVALID_MAINTENANCE_BUNDLE'):
                        self.data.load_demo_bundle()

    def test_original_document_returns_only_exact_admitted_pdf_for_training_claim(self):
        document = 'claims/C-0916/LOW EH - claim AS-CHN-2609-A.pdf'
        content = self.data.original_document('C-0916', document)
        self.assertTrue(content.startswith(b'%PDF-'))
        self.assertGreater(len(content), 100)
        for cid, name in [('C-0902', 'claims/C-0902/claim.pdf'),
                          ('C-0911', document), ('C-0916', '../allowance_policy.md'),
                          ('C-0916', '/etc/passwd'), ('C-0916', 'checked_claims.csv'),
                          ('C-0916', document.replace('/', '\\')),
                          ('C-0916', document + '\x00'), ('C-0916', document.upper())]:
            with self.subTest(claim_id=cid, document=name):
                with self.assertRaisesRegex(ValueError, 'MAINTENANCE_DOCUMENT_NOT_FOUND'):
                    self.data.original_document(cid, name)

    def test_original_document_rejects_changed_or_unreadable_archive(self):
        document = 'claims/C-0916/LOW EH - claim AS-CHN-2609-A.pdf'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'source.zip'
            with ZipFile(path, 'w') as archive:
                archive.writestr('tour_assignments.csv', 'tour_code\n')
                archive.writestr(document, b'%PDF-changed fictional original')
            with patch.object(self.data, 'DEFAULT_PACK', path):
                with self.assertRaisesRegex(ValueError, 'MAINTENANCE_DOCUMENT_NOT_FOUND'):
                    self.data.original_document('C-0916', document)
            path.write_bytes(b'unreadable container')
            with patch.object(self.data, 'DEFAULT_PACK', path):
                with self.assertRaisesRegex(ValueError, 'MAINTENANCE_DOCUMENT_NOT_FOUND'):
                    self.data.original_document('C-0916', document)

    def test_seed_reports_are_explicit_demo_flags_scoped_to_training(self):
        flags = self.bundle['seed_flags']
        self.assertEqual([flag['claim_id'] for flag in flags], ['C-0911', 'C-0916', 'C-0927'])
        for flag in flags:
            self.assertEqual(flag['flag_id'], 'demo-' + flag['claim_id'])
            self.assertEqual(flag['root_cause'], 'extraction')
            self.assertEqual(flag['state'], 'New')
            self.assertTrue(flag['seeded'])


if __name__ == '__main__':
    unittest.main()
