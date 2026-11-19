"""Independently validate typed synthetic exports and adversarial workbook edits."""
from copy import deepcopy
from io import BytesIO
import unittest
import xml.etree.ElementTree as ET
import zipfile

from poc.wayfarer_workflow.exports import SYNTHETIC_TEMPLATE, build_workbook, validate_workbook
from poc.wayfarer_workflow.store import WorkflowError


NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'


def snapshot():
    return {'batch_id': 'batch-a', 'run_id': 'run-a', 'digest': 'a' * 64,
            'members': [{'claim_id': 'C-A', 'tour_code': 'AS-A', 'revision': 1,
                         'claimed_amount': '150.00', 'calculated_amount': '140.00', 'currency': 'SGD'},
                        {'claim_id': 'C-B', 'tour_code': 'EU-B', 'revision': 2,
                         'claimed_amount': '200.50', 'calculated_amount': '200.50', 'currency': 'SGD'}],
            'totals': {'SGD': '340.50'}, 'context': {'policy_version': 'synthetic-v1', 'hr_version': 'synthetic-hr-v1'}}


def approval():
    return {'actor_id': 'demo-finance', 'display_name': 'Demo Finance officer',
            'approved_at': '2026-11-18T12:00:00+00:00', 'snapshot_digest': 'a' * 64}


def change_sheet(data, number, edit):
    source, output = BytesIO(data), BytesIO()
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(output, 'w') as new:
        for entry in old.infolist():
            content = old.read(entry.filename)
            if entry.filename == f'xl/worksheets/sheet{number}.xml':
                root = ET.fromstring(content)
                edit(root)
                content = ET.tostring(root, encoding='utf-8')
            new.writestr(entry, content)
    return output.getvalue()


class HarnessExportTests(unittest.TestCase):
    def setUp(self):
        self.snapshot, self.approval = snapshot(), approval()

    def build(self):
        return build_workbook(self.snapshot, self.approval, SYNTHETIC_TEMPLATE)

    def validate(self, data):
        return validate_workbook(data, self.snapshot, self.approval, SYNTHETIC_TEMPLATE)

    def test_typed_workbook_preserves_members_cents_and_currency_totals(self):
        data = self.build()
        verified = self.validate(data)
        self.assertEqual(verified['row_count'], 2)
        self.assertEqual(verified['member_ids'], ['C-A', 'C-B'])
        self.assertEqual(verified['totals'], {'SGD': '340.50'})
        self.assertEqual(verified['snapshot_digest'], 'a' * 64)
        self.assertEqual(len(verified['file_digest']), 64)
        with zipfile.ZipFile(BytesIO(data)) as workbook:
            sheet = ET.fromstring(workbook.read('xl/worksheets/sheet1.xml'))
        cells = {cell.attrib['r']: cell for cell in sheet.iter(NS + 'c')}
        self.assertEqual(cells['A2'].attrib['t'], 'inlineStr')
        self.assertEqual(cells['C2'].attrib['t'], 'n')
        self.assertEqual(cells['F2'].find(NS + 'v').text, '140.00')

    def test_identical_export_inputs_produce_identical_bytes(self):
        self.assertEqual(self.build(), self.build())

    def test_changed_template_version_or_columns_fail_closed(self):
        for key, value in [('version', 'actual-accounting-v1'), ('columns', ['Claim ID']), ('currency', 'EUR')]:
            template = deepcopy(SYNTHETIC_TEMPLATE)
            template[key] = value
            with self.subTest(key=key), self.assertRaisesRegex(WorkflowError, 'TEMPLATE_UNSUPPORTED'):
                build_workbook(self.snapshot, self.approval, template)

    def test_duplicate_empty_or_wrong_currency_members_and_wrong_totals_are_rejected(self):
        cases = [dict(members=[]), dict(members=[self.snapshot['members'][0]] * 2),
                 dict(totals={'SGD': '999.00'}), dict(totals={'EUR': '340.50'})]
        for patch in cases:
            value = deepcopy(self.snapshot)
            value.update(patch)
            with self.subTest(patch=patch), self.assertRaises(WorkflowError):
                build_workbook(value, self.approval, SYNTHETIC_TEMPLATE)
        self.snapshot['members'][0]['currency'] = 'EUR'
        with self.assertRaisesRegex(WorkflowError, 'EXPORT_CURRENCY'):
            self.build()

    def test_amounts_are_exact_nonnegative_cent_strings_and_revisions_are_integers(self):
        for field, value in [('calculated_amount', 140.0), ('calculated_amount', '1e2'),
                             ('claimed_amount', '-1.00'), ('claimed_amount', '140.001'),
                             ('claimed_amount', '9999999999999.00'),
                             ('claimed_amount', 'NaN'), ('revision', True), ('revision', 0)]:
            self.snapshot = snapshot()
            self.snapshot['members'][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(WorkflowError):
                self.build()

    def test_approval_must_cover_the_exact_snapshot_and_have_a_safe_identity(self):
        self.approval['snapshot_digest'] = 'b' * 64
        with self.assertRaisesRegex(WorkflowError, 'APPROVAL_STALE'):
            self.build()
        self.approval = approval()
        self.approval['actor_id'] = ''
        with self.assertRaises(WorkflowError):
            self.build()

    def test_formula_prefixes_and_leading_control_whitespace_are_rejected_as_text(self):
        for value in ('=SUM(A1:A2)', '+cmd', '-cmd', '@SUM(A1)', '\tplain', '\n=1+1', ' =1+1'):
            self.snapshot = snapshot()
            self.snapshot['members'][0]['tour_code'] = value
            with self.subTest(value=value), self.assertRaisesRegex(WorkflowError, 'FORMULA_TEXT'):
                self.build()
        self.snapshot = snapshot()
        self.approval['display_name'] = '=Demo'
        with self.assertRaisesRegex(WorkflowError, 'FORMULA_TEXT'):
            self.build()

    def test_changed_amount_or_total_cells_are_rejected_by_independent_parser(self):
        data = self.build()
        for sheet, address, value in [(1, 'F2', '999.00'), (2, 'B2', '999.00')]:
            def edit(root):
                next(c for c in root.iter(NS + 'c') if c.attrib['r'] == address).find(NS + 'v').text = value
            with self.subTest(sheet=sheet), self.assertRaisesRegex(WorkflowError, 'WORKBOOK_MISMATCH'):
                self.validate(change_sheet(data, sheet, edit))

    def test_missing_duplicate_or_extra_member_rows_are_rejected(self):
        data = self.build()
        def missing(root):
            rows = root.find(NS + 'sheetData')
            rows.remove(list(rows)[-1])
        def duplicate(root):
            rows = root.find(NS + 'sheetData')
            rows.append(deepcopy(list(rows)[-1]))
        for edit in (missing, duplicate):
            with self.subTest(edit=edit.__name__), self.assertRaisesRegex(WorkflowError, 'WORKBOOK_MISMATCH'):
                self.validate(change_sheet(data, 1, edit))

    def test_wrong_cell_types_columns_formula_cells_and_identity_metadata_are_rejected(self):
        data = self.build()
        def text_amount(root):
            cell = next(c for c in root.iter(NS + 'c') if c.attrib['r'] == 'F2')
            cell.set('t', 'inlineStr')
        def wrong_column(root):
            next(root.iter(NS + 'c')).set('r', 'Z1')
        def formula(root):
            ET.SubElement(next(root.iter(NS + 'c')), NS + 'f').text = '1+1'
        def identity(root):
            next(t for t in root.iter(NS + 't') if t.text == 'demo-finance').text = 'demo-reviewer'
        for sheet, edit in [(1, text_amount), (1, wrong_column), (1, formula), (3, identity)]:
            with self.subTest(edit=edit.__name__), self.assertRaises(WorkflowError):
                self.validate(change_sheet(data, sheet, edit))

    def test_malformed_non_xlsx_or_extra_archive_parts_are_rejected(self):
        with self.assertRaisesRegex(WorkflowError, 'WORKBOOK_INVALID'):
            self.validate(b'not a spreadsheet')
        output = BytesIO(self.build())
        with zipfile.ZipFile(output, 'a') as workbook:
            workbook.writestr('xl/externalLinks/externalLink1.xml', '<externalLink/>')
        with self.assertRaisesRegex(WorkflowError, 'WORKBOOK_INVALID'):
            self.validate(output.getvalue())
